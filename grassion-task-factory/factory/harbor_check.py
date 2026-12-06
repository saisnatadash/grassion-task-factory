"""Runs the two official Harbor checks on a task package.

  nop    -> repository untouched, expected reward 0.0
  oracle -> reference implementation applied, expected reward 1.0
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from .util import log, run


def _find_reward(out_dir: Path) -> float | None:
    for f in sorted(out_dir.rglob("reward.txt"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            return float(f.read_text().strip().splitlines()[-1])
        except (ValueError, IndexError):
            continue
    return None


def harbor_run(task_dir: Path, agent: str, out_root: Path) -> dict:
    if not shutil.which("harbor"):
        return {"agent": agent, "reward": None, "error": "harbor CLI not found on PATH (pip install 'harbor==0.25.*')"}
    out = out_root / f"{task_dir.name}-{agent}"
    if out.exists():
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    cmd = ["harbor", "run", "-p", str(task_dir), "-a", agent, "-k", "1", "-o", str(out), "--no-delete", "-y"]
    log(f"  harbor {agent}: {' '.join(cmd)}")
    res = run(cmd, check=False, timeout=3600)
    (out / "harbor_stdout.log").write_text(res.stdout + "\n" + res.stderr, encoding="utf-8")
    reward = _find_reward(out)
    if reward is None:
        m = re.findall(r"reward[^0-9\-]*([01](?:\.\d+)?)", res.stdout, re.I)
        reward = float(m[-1]) if m else None
    return {"agent": agent, "reward": reward, "exit_code": res.returncode, "log": str(out / "harbor_stdout.log")}


def check(task_dir: Path, out_root: Path) -> dict:
    nop = harbor_run(task_dir, "nop", out_root)
    oracle = harbor_run(task_dir, "oracle", out_root)
    ok = nop.get("reward") == 0.0 and oracle.get("reward") == 1.0
    return {"nop": nop, "oracle": oracle, "ok": ok}
