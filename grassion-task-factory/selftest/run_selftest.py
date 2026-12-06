"""Pipeline self-test without a model: uses one fixed fake generation to exercise
clone -> analyze -> local validation -> mutation testing -> Harbor packaging."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from factory import analyze, cli, repo
from factory.util import run

OUT = Path(__file__).resolve().parent.parent / "out-selftest"
work = OUT / "work"; work.mkdir(parents=True, exist_ok=True)
r = repo.clone_pinned(work, "8.5.1")
commit = run(["git", "rev-parse", "HEAD"], cwd=r).stdout.strip()
py = repo.ensure_venv(work, r)
repo_map = analyze.analyze(r, OUT)

def fake_generator(repo_path, spec, repo_map, feedback=""):
    src = (repo_path / "src/click/utils.py").read_text()
    src += '''

def format_filesize(num: int, binary: bool = False) -> str:
    """Format a byte count as a short human readable string."""
    if num < 0:
        raise ValueError("num must be >= 0")
    base = 1024 if binary else 1000
    units = ["KiB", "MiB", "GiB"] if binary else ["kB", "MB", "GB"]
    if num < base:
        return f"{num} B"
    value = float(num)
    for unit in units:
        value /= base
        if value < base or unit == units[-1]:
            return f"{value:.1f} {unit}"
    return f"{num} B"
'''
    test = '''import pytest
from click.utils import format_filesize

def test_bytes():
    assert format_filesize(0) == "0 B"
    assert format_filesize(999) == "999 B"

def test_decimal():
    assert format_filesize(1000) == "1.0 kB"
    assert format_filesize(1500000) == "1.5 MB"

def test_binary():
    assert format_filesize(1024, binary=True) == "1.0 KiB"
    assert format_filesize(1023, binary=True) == "1023 B"

def test_largest_unit():
    assert format_filesize(5 * 10**12) == "5000.0 GB"

def test_negative():
    with pytest.raises(ValueError):
        format_filesize(-1)
'''
    return {"instruction_md": "# Add format_filesize\\n\\nAdd click.utils.format_filesize(num, binary=False) ...",
            "source_files": [{"path": "src/click/utils.py", "content": src}],
            "test_file": {"path": "tests/test_feature_filesize.py", "content": test}}

ctx = {"repo": r, "commit": commit, "work": work, "py": py, "repo_map": repo_map,
       "url": "https://github.com/pallets/click.git", "tasks_dir": OUT / "tasks", "harbor_out": OUT / "harbor-runs",
       "harbor": False, "retries": 1, "mutants": 10, "min_mutation": 0.6, "rejected": [], "generator": fake_generator}
res = cli.build_one({"id": "format-filesize", "title": "Human readable file sizes", "module": "utils.py"}, 1, ctx)
print("RESULT:", res); print("REJECTED:", ctx["rejected"])
