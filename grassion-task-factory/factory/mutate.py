"""Mutation testing for generated tasks.

We deliberately break the reference implementation in small ways (flip a comparison,
negate a condition, change a constant, drop a return value) inside the lines the
feature added, then run the feature tests. A good task's tests should catch most
mutants. Tasks whose tests catch too few are rejected.
"""
from __future__ import annotations

import ast
import random
import re
from pathlib import Path

from .util import run
from .validate_local import pytest_results

SWAPS = [("==", "!="), ("!=", "=="), (" < ", " >= "), (" > ", " <= "), (" <= ", " > "), (" >= ", " < "),
         (" and ", " or "), (" or ", " and "), ("True", "False"), ("False", "True"), (" is None", " is not None"),
         (" is not None", " is None"), (" not ", " ")]


def added_lines(tree: Path, path: str) -> list[int]:
    diff = run(["git", "diff", "-U0", "--", path], cwd=tree).stdout
    lines = []
    for m in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", diff, re.M):
        start, count = int(m.group(1)), int(m.group(2) or 1)
        lines.extend(range(start, start + count))
    return lines


def mutants_for(source: str, lines: list[int], limit: int, seed: int = 7) -> list[tuple[int, str]]:
    src_lines = source.splitlines(keepends=True)
    cands = []
    for ln in lines:
        if ln - 1 >= len(src_lines):
            continue
        text = src_lines[ln - 1]
        if text.strip().startswith(("#", '"""', "'''")) or not text.strip():
            continue
        for a, b in SWAPS:
            if a in text:
                cands.append((ln, text.replace(a, b, 1)))
        m = re.search(r"(?<![\w.])(\d+)(?![\w.])", text)
        if m:
            cands.append((ln, text[:m.start()] + str(int(m.group(1)) + 1) + text[m.end():]))
        if re.match(r"\s*return\s+\S", text):
            indent = text[: len(text) - len(text.lstrip())]
            cands.append((ln, f"{indent}return None\n"))
    random.Random(seed).shuffle(cands)
    out = []
    for ln, new in cands:
        trial = src_lines[:]
        trial[ln - 1] = new
        try:
            ast.parse("".join(trial))
        except SyntaxError:
            continue
        out.append((ln, new))
        if len(out) >= limit:
            break
    return out


def mutation_score(py: Path, patched_tree: Path, source_paths: list[str], test_path: str, f2p: list[str], limit: int = 10) -> dict:
    killed, total, details = 0, 0, []
    for path in source_paths:
        file = patched_tree / path
        original = file.read_text(encoding="utf-8")
        for ln, new in mutants_for(original, added_lines(patched_tree, path), limit):
            lines = original.splitlines(keepends=True)
            lines[ln - 1] = new
            file.write_text("".join(lines), encoding="utf-8")
            try:
                res = pytest_results(py, patched_tree, [test_path])
            finally:
                file.write_text(original, encoding="utf-8")
            caught = any(v != "passed" for k, v in res.items() if k in f2p) or not res
            killed += int(caught)
            total += 1
            details.append({"file": path, "line": ln, "mutant": new.strip()[:120], "killed": caught})
    score = round(killed / total, 2) if total else None
    return {"killed": killed, "total": total, "score": score, "details": details}
