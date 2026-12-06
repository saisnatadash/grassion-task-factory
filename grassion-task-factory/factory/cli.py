"""Grassion task factory: one command from a pinned repo to validated Harbor tasks.

    python -m factory run --commit 8.5.1 --tasks 5
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import analyze, generate, harbor_check, mutate, package, propose, report, repo, validate_local, variation
from .llm import model_name
from .util import ROOT, log, run, slug, write_json


def apply_generation(tree: Path, gen: dict) -> list[str]:
    paths = []
    for f in gen.get("source_files", []):
        p = f["path"].replace("\\", "/")
        if not p.startswith("src/") or "tests/" in p:
            raise ValueError(f"Refusing to write outside src/: {p}")
        (tree / p).parent.mkdir(parents=True, exist_ok=True)
        (tree / p).write_text(f["content"], encoding="utf-8")
        paths.append(p)
    return paths


def add_test(tree: Path, gen: dict) -> str:
    tp = gen["test_file"]["path"].replace("\\", "/")
    if not tp.startswith("tests/"):
        tp = "tests/" + Path(tp).name
        gen["test_file"]["path"] = tp
    (tree / tp).write_text(gen["test_file"]["content"], encoding="utf-8")
    return tp


def build_one(spec, idx, ctx) -> dict | None:
    task_id = f"task-{idx:02d}-{slug(spec.get('id') or spec.get('title', 'feature'), 32)}"
    feedback, last_problems = "", []
    for attempt in range(1, ctx["retries"] + 1):
        log(f"[{task_id}] attempt {attempt}: generating requirement, reference patch and tests")
        try:
            gen = ctx["generator"](ctx["repo"], spec, ctx["repo_map"], feedback)
        except Exception as e:
            feedback = f"Generation error: {e}"
            last_problems = [feedback]
            continue
        base = repo.worktree(ctx["repo"], ctx["work"] / "trees" / f"{task_id}-base", ctx["commit"])
        patched = repo.worktree(ctx["repo"], ctx["work"] / "trees" / f"{task_id}-patched", ctx["commit"])
        try:
            src_paths = apply_generation(patched, gen)
            patch = run(["git", "diff", "--", "src"], cwd=patched).stdout
            if not patch.strip():
                raise ValueError("The reference implementation does not change any source file")
            test_path = add_test(base, gen)
            add_test(patched, gen)
            v = validate_local.validate(ctx["py"], base, patched, test_path)
            if not v["ok"]:
                last_problems = v["problems"]
                feedback = "\n".join(v["problems"])
                log(f"[{task_id}] local validation failed: {feedback[:300]}")
                continue
            mut = mutate.mutation_score(ctx["py"], patched, src_paths, test_path, v["fail_to_pass"], ctx["mutants"])
            if mut["score"] is not None and mut["score"] < ctx["min_mutation"]:
                survived = [d for d in mut["details"] if not d["killed"]][:5]
                feedback = (f"Tests only caught {mut['killed']}/{mut['total']} deliberately broken versions. "
                            f"Strengthen assertions so these mutants fail: {json.dumps(survived)}")
                last_problems = [feedback]
                log(f"[{task_id}] mutation score too low ({mut['killed']}/{mut['total']})")
                continue
            task_dir = package.write_task(ctx["tasks_dir"], task_id, spec, gen, patch, v["fail_to_pass"], v["pass_to_pass"],
                                          ctx["url"], ctx["commit"])
            h = harbor_check.check(task_dir, ctx["harbor_out"]) if ctx["harbor"] else {"skipped": True, "ok": True}
            if not h.get("ok"):
                feedback = f"Harbor check failed: nop={h['nop'].get('reward')} oracle={h['oracle'].get('reward')}. See {h['oracle'].get('log')}"
                last_problems = [feedback]
                log(f"[{task_id}] {feedback}")
                continue
            log(f"[{task_id}] KEPT  feature tests={v['counts']['feature_tests']}  mutants caught={mut['killed']}/{mut['total']}"
                + ("" if not ctx["harbor"] else f"  nop={h['nop']['reward']} oracle={h['oracle']['reward']}"))
            return {"task_id": task_id, "title": spec.get("title"), "module": spec.get("module"), "kind": spec.get("kind"),
                    "attempts": attempt, "counts": v["counts"], "mutation": {k: mut[k] for k in ("killed", "total", "score")},
                    "harbor": h, "path": str(task_dir)}
        except Exception as e:
            feedback = f"Pipeline error: {e}"
            last_problems = [feedback]
            log(f"[{task_id}] error: {str(e)[:300]}")
        finally:
            repo.remove_worktree(ctx["repo"], base)
            repo.remove_worktree(ctx["repo"], patched)
    ctx["rejected"].append({"id": spec.get("id"), "reason": "; ".join(last_problems)[:500]})
    return None


def cmd_run(a) -> None:
    out = Path(a.out).resolve()
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    r = repo.clone_pinned(work, a.commit, a.repo_url)
    commit = run(["git", "rev-parse", "HEAD"], cwd=r).stdout.strip()
    py = repo.ensure_venv(work, r)
    if not a.skip_baseline and not repo.baseline_ok(py, r):
        raise SystemExit("Existing tests fail at this commit. Pick another commit (a release tag).")
    repo_map = analyze.analyze(r, out)
    specs = propose.propose(r, repo_map, a.tasks + a.extra, out)
    distinct, similar = variation.pick_distinct(specs, a.tasks)
    ctx = {"repo": r, "commit": commit, "work": work, "py": py, "repo_map": repo_map, "url": a.repo_url,
           "tasks_dir": out / "tasks", "harbor_out": out / "harbor-runs", "harbor": not a.no_harbor,
           "retries": a.retries, "mutants": a.mutants, "min_mutation": a.min_mutation, "rejected": [],
           "generator": generate.generate}
    ctx["rejected"] += [{"id": s["id"], "reason": f"too similar to an accepted task ({s['max_similarity']})"} for s in similar]
    kept = []
    for i, spec in enumerate(distinct, 1):
        if len(kept) >= a.tasks:
            break
        res = build_one(spec, len(kept) + 1, ctx)
        if res:
            kept.append(res)
    meta = {"repo": a.repo_url, "commit": commit, "model": model_name(), "requested": a.tasks, "kept": len(kept)}
    report.write(out, meta, kept, ctx["rejected"])
    log(f"Done: {len(kept)}/{a.tasks} tasks kept. Report: {out / 'report.html'}")


def cmd_check(a) -> None:
    out = Path(a.out).resolve()
    results = {}
    for d in sorted(Path(a.tasks_dir).iterdir()):
        if (d / "task.toml").exists():
            results[d.name] = harbor_check.check(d, out / "harbor-runs")
            log(f"{d.name}: nop={results[d.name]['nop'].get('reward')} oracle={results[d.name]['oracle'].get('reward')}")
    write_json(out / "harbor_check.json", results)


def cmd_export(a) -> None:
    """Copy the generated tasks and evidence into sample_outputs/ so they can be committed."""
    import shutil
    out = Path(a.out).resolve()
    rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
    commit = rep["meta"]["commit"]
    dest = ROOT / "sample_outputs" / f"click-{a.label}-{commit[:12]}"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(out / "tasks", dest / "tasks")
    for f in ("report.json", "report.md", "report.html", "repo_map.json", "proposals.json"):
        if (out / f).exists():
            shutil.copy2(out / f, dest / f)
    logs = dest / "harbor_logs"
    for log_file in (out / "harbor-runs").rglob("harbor_stdout.log") if (out / "harbor-runs").exists() else []:
        logs.mkdir(parents=True, exist_ok=True)
        shutil.copy2(log_file, logs / f"{log_file.parent.name}.log")
    log(f"Exported to {dest}. Commit it with git add sample_outputs && git commit && git push")


def main() -> None:
    p = argparse.ArgumentParser(prog="factory", description="Grassion task factory for Harbor")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="generate and validate tasks end to end")
    r.add_argument("--commit", default="8.5.1", help="tag or commit to start from (resolved to the full hash)")
    r.add_argument("--repo-url", default="https://github.com/pallets/click.git")
    r.add_argument("--tasks", type=int, default=5)
    r.add_argument("--extra", type=int, default=4, help="extra candidates to absorb rejections")
    r.add_argument("--retries", type=int, default=3)
    r.add_argument("--mutants", type=int, default=10)
    r.add_argument("--min-mutation", type=float, default=0.6)
    r.add_argument("--out", default=str(ROOT / "out"))
    r.add_argument("--no-harbor", action="store_true", help="skip Harbor runs (local validation only)")
    r.add_argument("--skip-baseline", action="store_true")
    r.set_defaults(func=cmd_run)
    c = sub.add_parser("check", help="run Harbor nop/oracle on existing task packages")
    c.add_argument("--tasks-dir", default=str(ROOT / "out" / "tasks"))
    c.add_argument("--out", default=str(ROOT / "out"))
    c.set_defaults(func=cmd_check)
    e = sub.add_parser("export", help="copy tasks + evidence into sample_outputs/ for committing")
    e.add_argument("--out", default=str(ROOT / "out"))
    e.add_argument("--label", default="8.5.1")
    e.set_defaults(func=cmd_export)
    a = p.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
