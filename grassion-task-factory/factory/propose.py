"""Feature planner: proposes new, upstream-absent features that fit the codebase."""
from __future__ import annotations

from pathlib import Path

from .analyze import summary_for_prompt
from .llm import ask_json
from .util import log, run, write_json

SYSTEM = """You design realistic feature-development tasks for a Python library.
Rules:
- Each task is a NEW feature or a change to existing behaviour. Never a bug fix.
- The feature must NOT already exist in the code (you will be shown the API).
- Small enough to implement in under ~150 lines and test with pytest.
- Features must differ in behaviour, rules or interactions. Renaming or rewording is not variation.
- No security exploits, no network access, no credentials.
- Prefer modules that change often or change together; that is where real work happens.
Return only JSON."""

PROMPT = """Repository map (from git history and the AST):

{repo_summary}

Propose {n} candidate features. Return a JSON list; each item:
{{"id": "short-kebab-id", "title": "...", "module": "core.py", "kind": "new-option|new-parameter|new-type|behaviour-change|new-helper",
  "user_story": "one sentence", "behaviour": ["precise rule 1", "rule 2", ...],
  "acceptance": ["observable check 1", "check 2", "edge case", ...],
  "public_names": ["names the feature adds or changes"],
  "why_here": "how the history/co-change data supports this area"}}"""


def already_upstream(repo: Path, names: list[str]) -> list[str]:
    hits = []
    for n in names:
        n = n.strip()
        if len(n) < 4:
            continue
        res = run(["git", "grep", "-n", "-w", n, "--", "src"], cwd=repo, check=False)
        if res.returncode == 0 and res.stdout.strip():
            hits.append(n)
    return hits


def propose(repo: Path, repo_map: dict, n: int, out: Path) -> list[dict]:
    log(f"Asking the planner for {n} candidate features")
    specs = ask_json(SYSTEM, PROMPT.format(repo_summary=summary_for_prompt(repo_map), n=n))
    kept = []
    for s in specs:
        clash = already_upstream(repo, s.get("public_names", []))
        if clash:
            log(f"  drop {s.get('id')}: already exists upstream ({', '.join(clash)})")
            continue
        kept.append(s)
    write_json(out / "proposals.json", {"raw": specs, "kept": kept})
    log(f"Planner kept {len(kept)} of {len(specs)} proposals")
    return kept
