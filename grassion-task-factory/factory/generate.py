"""Task writer: turns a feature spec into a requirement, reference implementation and tests."""
from __future__ import annotations

from pathlib import Path

from .llm import ask_json

SYSTEM = """You are a senior maintainer of the click library writing a self-contained task.
You produce: a requirement document for an engineer who cannot see your solution, a reference
implementation, and pytest tests. Tests must fail on the current code and pass with your
implementation, must not use the network, real credentials, randomness or timing, and must check behaviour
precisely enough that a wrong implementation fails. Do not modify existing tests. Never write code that
creates or exploits a vulnerability. Return only JSON."""

PROMPT = """Feature spec:
{spec}

Current source of the files you may change:
{sources}

An existing test file for style reference ({test_ref}):
{test_example}

{feedback}
Return JSON:
{{"instruction_md": "Markdown requirement: context, exact behaviour, API names and signatures, error messages, edge cases. No hints about the implementation.",
  "source_files": [{{"path": "src/click/<file>.py", "content": "FULL new file content"}}],
  "test_file": {{"path": "tests/test_feature_<id>.py", "content": "pytest file"}}}}"""


def _sources(repo: Path, module: str, repo_map: dict) -> str:
    files = {module}
    for c in repo_map.get("co_change", []):
        if f"src/click/{module}" in c["files"]:
            files.update(Path(f).name for f in c["files"])
            break
    parts = []
    for f in sorted(files)[:2]:
        p = repo / "src" / "click" / f
        if p.exists():
            parts.append(f"### src/click/{f}\n```python\n{p.read_text(encoding='utf-8')}\n```")
    return "\n\n".join(parts)


def generate(repo: Path, spec: dict, repo_map: dict, feedback: str = "") -> dict:
    tests = repo_map.get("test_map", {}).get(spec.get("module", ""), []) or ["tests/test_basic.py"]
    ref = repo / tests[0]
    example = ref.read_text(encoding="utf-8")[:4000] if ref.exists() else ""
    fb = f"Your previous attempt failed validation. Fix this:\n{feedback}\n" if feedback else ""
    import json as _j
    return ask_json(SYSTEM, PROMPT.format(spec=_j.dumps(spec, indent=2), sources=_sources(repo, spec.get("module", "core.py"), repo_map),
                                          test_ref=tests[0], test_example=example, feedback=fb), max_tokens=32000)
