"""Variation check: keep tasks that differ in behaviour, not just wording."""
from __future__ import annotations

import re

STOP = set("a an the to of and or in on for with is are be by it that this when if then must should can new option value".split())


def _tokens(spec: dict) -> set[str]:
    text = " ".join(spec.get("behaviour", []) + spec.get("acceptance", []))
    return {w for w in re.findall(r"[a-z_]{3,}", text.lower()) if w not in STOP}


def similarity(a: dict, b: dict) -> float:
    ta, tb = _tokens(a), _tokens(b)
    jac = len(ta & tb) / max(1, len(ta | tb))
    same_kind = 1.0 if a.get("kind") == b.get("kind") else 0.0
    same_names = 1.0 if set(a.get("public_names", [])) & set(b.get("public_names", [])) else 0.0
    return round(0.6 * jac + 0.2 * same_kind + 0.2 * same_names, 3)


def pick_distinct(specs: list[dict], n: int, threshold: float = 0.45) -> tuple[list[dict], list[dict]]:
    chosen, rejected = [], []
    for s in specs:
        worst = max((similarity(s, c) for c in chosen), default=0.0)
        if worst >= threshold:
            rejected.append({"id": s.get("id"), "max_similarity": worst})
            continue
        chosen.append(s)
    return chosen, rejected
