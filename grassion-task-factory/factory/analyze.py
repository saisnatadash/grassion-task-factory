"""The Grassion change-history engine, adapted for task generation.

Builds a map of the repository that the feature planner uses so proposals fit how the
code actually grows:
  - churn: how often each source file changed in recent history
  - co-change: which files tend to change together in the same commit
  - public API: classes, functions and their parameters, from the Python AST
  - test map: which test files exercise which module
"""
from __future__ import annotations

import ast
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from .util import log, run, write_json


def git_history(repo: Path, max_commits: int = 1500) -> list[list[str]]:
    out = run(["git", "log", f"-n{max_commits}", "--no-merges", "--name-only", "--format=@@%H"], cwd=repo).stdout
    commits, cur = [], []
    for line in out.splitlines():
        if line.startswith("@@"):
            if cur:
                commits.append(cur)
            cur = []
        elif line.strip():
            cur.append(line.strip())
    if cur:
        commits.append(cur)
    return commits


def public_api(src_dir: Path) -> dict:
    api = {}
    for f in sorted(src_dir.glob("*.py")):
        if f.name.startswith("_"):
            continue
        try:
            tree = ast.parse(f.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        items = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and not node.name.startswith("_"):
                if isinstance(node, ast.FunctionDef):
                    args = [a.arg for a in node.args.args + node.args.kwonlyargs]
                    items.append({"kind": "function", "name": node.name, "params": args, "line": node.lineno})
                else:
                    methods = [n.name for n in node.body if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")]
                    items.append({"kind": "class", "name": node.name, "methods": methods[:25], "line": node.lineno})
        api[f.name] = items
    return api


def test_map(tests_dir: Path, modules: list[str]) -> dict:
    mapping = defaultdict(list)
    for t in sorted(tests_dir.rglob("test_*.py")):
        text = t.read_text(encoding="utf-8", errors="ignore")
        rel = str(t.relative_to(tests_dir.parent)).replace("\\", "/")
        for m in modules:
            stem = m[:-3]
            if stem in t.stem or f"click.{stem}" in text or f"from click.{stem}" in text:
                mapping[m].append(rel)
    return dict(mapping)


def analyze(repo: Path, out: Path, pkg: str = "click") -> dict:
    log("Analyzing repository history and API (Grassion engine)")
    src = repo / "src" / pkg
    commits = git_history(repo)
    churn = Counter()
    pairs = Counter()
    for files in commits:
        srcs = sorted({f for f in files if f.startswith(f"src/{pkg}/") and f.endswith(".py")})
        churn.update(srcs)
        for a, b in combinations(srcs, 2):
            pairs[(a, b)] += 1
    api = public_api(src)
    repo_map = {
        "package": pkg,
        "commits_analyzed": len(commits),
        "churn": dict(churn.most_common(15)),
        "co_change": [{"files": list(k), "count": v} for k, v in pairs.most_common(15)],
        "public_api": api,
        "test_map": test_map(repo / "tests", list(api.keys())),
    }
    write_json(out / "repo_map.json", repo_map)
    log(f"Analyzed {len(commits)} commits, {sum(len(v) for v in api.values())} public symbols")
    return repo_map


def summary_for_prompt(repo_map: dict) -> str:
    lines = [f"Package: {repo_map['package']} ({repo_map['commits_analyzed']} commits analyzed)", "", "Most-changed source files (churn):"]
    lines += [f"- {k}: {v} commits" for k, v in repo_map["churn"].items()]
    lines += ["", "Files that change together:"]
    lines += [f"- {c['files'][0]} + {c['files'][1]}: {c['count']} commits" for c in repo_map["co_change"][:10]]
    lines += ["", "Public API by module:"]
    for mod, items in repo_map["public_api"].items():
        names = ", ".join(i["name"] for i in items[:30])
        lines.append(f"- {mod}: {names}")
    lines += ["", "Test files per module:"]
    for mod, tests in repo_map["test_map"].items():
        lines.append(f"- {mod}: {', '.join(tests[:6])}")
    return "\n".join(lines)
