"""Fast local pre-validation before spending a Harbor run.

For a candidate task in a clean worktree:
  1. base + new tests      -> every new feature test FAILS, every existing test passes
  2. patched + new tests   -> everything passes
It also computes the SWE-bench-style fail_to_pass / pass_to_pass lists.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from .util import run


def pytest_results(py: Path, cwd: Path, targets: list[str] | None = None, junit: Path | None = None) -> dict[str, str]:
    junit = junit or (cwd / ".factory-junit.xml")
    cmd = [str(py), "-m", "pytest", "-q", "-p", "no:cacheprovider", "--continue-on-collection-errors", f"--junitxml={junit}"] + (targets or [])
    src = cwd / "src"
    run(cmd, cwd=cwd, check=False, timeout=1800, env={"PYTHONPATH": str(src)} if src.exists() else None)
    results = {}
    if not junit.exists():
        return results
    for tc in ET.parse(junit).getroot().iter("testcase"):
        cls = tc.get("classname", "")
        name = tc.get("name", "")
        file = cls.replace(".", "/") + ".py" if cls else ""
        node = f"{file}::{name}"
        outcome = "passed"
        for child in tc:
            if child.tag in ("failure", "error"):
                outcome = "failed"
            elif child.tag == "skipped":
                outcome = "skipped"
        results[node] = outcome
    junit.unlink(missing_ok=True)
    return results


def split_new(results: dict[str, str], test_path: str) -> tuple[dict, dict]:
    stem = test_path.replace("\\", "/")[:-3]
    new = {k: v for k, v in results.items() if k.startswith(stem)}
    old = {k: v for k, v in results.items() if not k.startswith(stem)}
    return new, old


def validate(py: Path, base_tree: Path, patched_tree: Path, test_path: str) -> dict:
    base = pytest_results(py, base_tree)
    patched = pytest_results(py, patched_tree)
    b_new, b_old = split_new(base, test_path)
    p_new, p_old = split_new(patched, test_path)
    f2p = sorted(k for k, v in p_new.items() if v == "passed" and b_new.get(k) != "passed")
    p2p = sorted(k for k, v in p_old.items() if v == "passed" and b_old.get(k) == "passed")
    problems = []
    if not p_new:
        problems.append("No feature tests were collected (check the test file imports and names).")
    if any(v == "passed" for v in b_new.values()):
        problems.append("Some feature tests already pass on the unmodified code: " + ", ".join(k for k, v in b_new.items() if v == "passed")[:600])
    if any(v == "failed" for v in p_new.values()):
        problems.append("Feature tests fail with the reference implementation: " + ", ".join(k for k, v in p_new.items() if v == "failed")[:600])
    broken = [k for k, v in p_old.items() if v == "failed" and b_old.get(k) == "passed"]
    if broken:
        problems.append("The implementation breaks existing tests: " + ", ".join(broken)[:600])
    return {"ok": not problems and bool(f2p), "problems": problems, "fail_to_pass": f2p, "pass_to_pass": p2p,
            "counts": {"feature_tests": len(p_new), "regression_tests": len(p2p)}}
