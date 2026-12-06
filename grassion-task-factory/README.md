# Grassion Task Factory

An automated pipeline that turns **pallets/click** into realistic, verified feature-development tasks in the [Harbor](https://www.harborframework.com/) 0.25 format. Built for the Innodata AI Hackathon, Track 1 (Coding Task Factory).

One command goes from a pinned commit to 5 validated task packages:

```
python -m factory run --commit 8.5.1 --tasks 5
```

## What makes it different

- **Grounded in real history.** Before proposing anything, the factory reads ~1,500 commits of click's history (the Grassion change-history engine): which files change most, which change together, the public API from the AST, and which tests cover which module. Features are proposed where real work happens, not at random.
- **Every task is proven, not assumed.** A task is only kept if:
  1. the new feature tests fail on the untouched repo and every existing test passes (Harbor `nop` = 0.0),
  2. everything passes with the reference implementation (Harbor `oracle` = 1.0),
  3. the tests catch deliberately broken versions of the implementation (mutation testing, at least 60% of mutants caught by default).
- **Self-repairing.** When a check fails, the exact failure goes back to the model and the task is regenerated (up to 3 tries), otherwise it is dropped and recorded.
- **Real variation.** A similarity check on behaviour rules, feature kind and touched API rejects tasks that only reword or rename an earlier one.
- **Everything is logged.** `out/report.html` and `out/report.json` show every task, its checks, mutation score, attempts, and every rejected candidate with the reason.

## Requirements

- Python 3.11+
- Git
- Docker (running) — Harbor builds and runs every task in a container
- Harbor 0.25.x: `pip install "harbor==0.25.*"`
- A model API key: `OPENAI_API_KEY` (OpenAI, default model gpt-4.1) or `ANTHROPIC_API_KEY` (Claude). Optional `FACTORY_MODEL` picks another model.

## Setup

```
git clone https://github.com/<your-user>/grassion-task-factory
cd grassion-task-factory
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install "harbor==0.25.*"
```

Set your key (Windows PowerShell: `$env:OPENAI_API_KEY="..."`, macOS/Linux: `export OPENAI_API_KEY=...`). An `ANTHROPIC_API_KEY` works too.

## Run

```
# full pipeline with Harbor checks
python -m factory run --commit 8.5.1 --tasks 5

# local validation only (no Docker needed), useful for a quick look
python -m factory run --commit 8.5.1 --tasks 5 --no-harbor

# re-run the Harbor checks on existing packages
python -m factory check --tasks-dir out/tasks
```

Each Harbor check is the official command:

```
harbor run -p <task_dir> -a nop    -k 1 -o <out_dir> --no-delete -y   # expect 0.0
harbor run -p <task_dir> -a oracle -k 1 -o <out_dir> --no-delete -y   # expect 1.0
```

## Save the results into the repo

```
python -m factory export
git add sample_outputs
git commit -m "Sample outputs"
git push
```

Or run everything in one go: `./run.sh` (Linux/macOS) or `.\run.ps1` (Windows).

## Pipeline self-test (no API key needed)

```
python selftest/run_selftest.py
```

Uses one fixed fake generation to exercise clone, analysis, local validation, mutation testing and packaging. It is a test of the pipeline, not one of the submitted tasks.

## Output

```
out/
  repo_map.json          # history + API map from the Grassion engine
  proposals.json         # every proposed feature, kept and dropped
  tasks/
    task-01-<id>/
      instruction.md     # the only file the coding agent sees
      task.toml          # repository, full 40-char base_commit, license
      environment/Dockerfile
      solution/solve.sh, solution.patch
      tests/test.sh, score.py, test_feature_<id>.py, fail_to_pass.json, pass_to_pass.json
  harbor-runs/           # nop and oracle logs per task
  report.html, report.md, report.json
```

## Starting commit

Default: click release **8.5.1**, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`. The full test suite passes at this commit (2434 passed). The pipeline checks this again before generating.

## Reward rule (tests/score.py)

Any regression test (`pass_to_pass`) fails → 0.0. Otherwise the share of feature tests (`fail_to_pass`) that pass; all pass → 1.0.

See [docs/TECHNICAL.md](docs/TECHNICAL.md) for design decisions, assumptions, tools and the variation strategy, and [docs/VALIDATION.md](docs/VALIDATION.md) for the validation evidence and manual-fix log.

Built by Grassion (grassion.com).
