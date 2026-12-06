"""Clone and pin the starting repository, and manage a local test environment."""
from __future__ import annotations

import shutil
from pathlib import Path

from .util import PY, log, run, venv_python

CLICK_URL = "https://github.com/pallets/click.git"


def clone_pinned(work: Path, commit: str, url: str = CLICK_URL) -> Path:
    """Clone the repo into work/repo and check out the exact commit (detached)."""
    repo = work / "repo"
    if not (repo / ".git").exists():
        log(f"Cloning {url}")
        run(["git", "clone", "--quiet", url, str(repo)])
    run(["git", "fetch", "--quiet", "--tags", "origin"], cwd=repo, check=False)
    run(["git", "checkout", "--quiet", "--force", commit], cwd=repo)
    run(["git", "clean", "-fdxq"], cwd=repo)
    full = run(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()
    if len(full) != 40:
        raise RuntimeError("Could not resolve a full 40-character commit hash")
    log(f"Pinned {url} at {full}")
    return repo


def ensure_venv(work: Path, repo: Path) -> Path:
    """Create a local virtualenv with the repo installed in editable mode plus pytest."""
    venv = work / "venv"
    if not venv_python(venv).exists():
        log("Creating local test environment (pip install -e . pytest)")
        run([PY, "-m", "venv", str(venv)])
        py = venv_python(venv)
        run([str(py), "-m", "pip", "install", "--quiet", "--upgrade", "pip"])
        run([str(py), "-m", "pip", "install", "--quiet", "-e", str(repo), "pytest"])
    return venv_python(venv)


def worktree(repo: Path, dest: Path, commit: str) -> Path:
    """Fresh, clean copy of the repo at the base commit for one task."""
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    run(["git", "worktree", "prune"], cwd=repo, check=False)
    run(["git", "worktree", "add", "--force", "--detach", str(dest), commit], cwd=repo)
    return dest


def remove_worktree(repo: Path, dest: Path) -> None:
    run(["git", "worktree", "remove", "--force", str(dest)], cwd=repo, check=False)
    shutil.rmtree(dest, ignore_errors=True)


def baseline_ok(py: Path, repo: Path) -> bool:
    """The brief requires every task to start from a commit where all tests pass."""
    res = run([str(py), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"], cwd=repo, check=False, timeout=900)
    ok = res.returncode == 0
    log(("Baseline test suite passes" if ok else "Baseline test suite FAILS") + f": {res.stdout.strip().splitlines()[-1] if res.stdout.strip() else ''}")
    return ok
