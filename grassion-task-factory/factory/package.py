"""Writes a Harbor 0.25 task package for one validated task."""
from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

from .util import write_json

DOCKERFILE = """FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git clone {url} repo && cd repo && git checkout {commit}
WORKDIR /app/repo
RUN pip install --no-cache-dir -e . pytest
"""

SOLVE = """#!/bin/bash
# Oracle: apply the reference implementation to the repository.
set -euo pipefail
HERE="$(cd "$(dirname "${{BASH_SOURCE[0]}}")" && pwd)"
cd /app/repo
git apply --whitespace=nowarn "$HERE/solution.patch"
"""

TEST_SH = """#!/bin/bash
# Verifier: add the feature tests, run feature + regression tests, write the reward.
HERE="$(cd "$(dirname "${{BASH_SOURCE[0]}}")" && pwd)"
mkdir -p /logs/verifier
cd /app/repo
mkdir -p "$(dirname {test_path})"
cp "$HERE/{test_name}" "{test_path}"
python -m pytest -q -p no:cacheprovider --continue-on-collection-errors --junitxml=/logs/verifier/junit.xml > /logs/verifier/pytest.log 2>&1
python "$HERE/score.py" /logs/verifier/junit.xml "$HERE/fail_to_pass.json" "$HERE/pass_to_pass.json" > /logs/verifier/reward.txt
cat /logs/verifier/reward.txt
"""

SCORE_PY = '''"""Reward rule from the brief:
any regression (pass_to_pass) failure -> 0.0; otherwise the share of feature
(fail_to_pass) tests that pass, so all passing -> 1.0."""
import json, sys
import xml.etree.ElementTree as ET

junit, f2p_path, p2p_path = sys.argv[1:4]
try:
    root = ET.parse(junit).getroot()
except Exception:
    print("0.0"); sys.exit(0)
res = {}
for tc in root.iter("testcase"):
    cls = tc.get("classname", "")
    node = (cls.replace(".", "/") + ".py" if cls else "") + "::" + tc.get("name", "")
    bad = any(c.tag in ("failure", "error") for c in tc)
    skipped = any(c.tag == "skipped" for c in tc)
    res[node] = "failed" if bad else ("skipped" if skipped else "passed")
f2p = json.load(open(f2p_path)); p2p = json.load(open(p2p_path))
if any(res.get(t) == "failed" for t in p2p):
    print("0.0"); sys.exit(0)
passed = sum(1 for t in f2p if res.get(t) == "passed")
print("1.0" if passed == len(f2p) and f2p else ("0.0" if passed == 0 else f"{passed / len(f2p):.4f}"))
'''

TASK_TOML = """version = "1.0"

[metadata]
author_name = "Grassion"
category = "software-engineering"
tags = ["python", "click", "feature-development"]
difficulty = "medium"
task_id = "{task_id}"
title = "{title}"
repository = "{url}"
base_commit = "{commit}"
license = "BSD-3-Clause"
generated_by = "grassion-task-factory"

[verifier]
timeout_sec = 900

[agent]
timeout_sec = 1800

[environment]
build_timeout_sec = 1200
"""


def _exec(p: Path) -> None:
    p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def write_task(out_dir: Path, task_id: str, spec: dict, gen: dict, patch: str, f2p: list[str], p2p: list[str],
               url: str, commit: str) -> Path:
    d = out_dir / task_id
    if d.exists():
        shutil.rmtree(d)
    (d / "environment").mkdir(parents=True)
    (d / "solution").mkdir()
    (d / "tests").mkdir()
    (d / "instruction.md").write_text(gen["instruction_md"].strip() + "\n", encoding="utf-8")
    title = spec.get("title", task_id).replace('"', "'")
    (d / "task.toml").write_text(TASK_TOML.format(task_id=task_id, title=title, url=url, commit=commit), encoding="utf-8")
    (d / "environment" / "Dockerfile").write_text(DOCKERFILE.format(url=url, commit=commit), encoding="utf-8")
    (d / "solution" / "solution.patch").write_text(patch, encoding="utf-8")
    solve = d / "solution" / "solve.sh"
    solve.write_text(SOLVE.format(), encoding="utf-8", newline="\n")
    _exec(solve)
    test_path = gen["test_file"]["path"].replace("\\", "/")
    test_name = os.path.basename(test_path)
    (d / "tests" / test_name).write_text(gen["test_file"]["content"], encoding="utf-8")
    test_sh = d / "tests" / "test.sh"
    test_sh.write_text(TEST_SH.format(test_path=test_path, test_name=test_name), encoding="utf-8", newline="\n")
    _exec(test_sh)
    (d / "tests" / "score.py").write_text(SCORE_PY, encoding="utf-8")
    write_json(d / "tests" / "fail_to_pass.json", f2p)
    write_json(d / "tests" / "pass_to_pass.json", p2p)
    write_json(d / "spec.json", spec)
    return d
