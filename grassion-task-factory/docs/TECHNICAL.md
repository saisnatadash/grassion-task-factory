# Technical explanation

## Goal

Produce realistic **feature-development** tasks (not bug fixes) from a real commit of pallets/click, in Harbor 0.25 format, automatically and repeatably, with evidence that every task is valid.

## Pipeline

1. **Clone and pin** (`factory/repo.py`). Clone pallets/click, check out the chosen tag, resolve the full 40-character hash, create a local virtualenv with `pip install -e . pytest`, and confirm the existing test suite passes.
2. **Analyze** (`factory/analyze.py`), the Grassion change-history engine. From `git log` (~1,500 commits): churn per source file and pairs of files that change together. From the Python AST: public functions, classes, methods and parameters per module. From the tests folder: which test files cover which module. Saved as `repo_map.json`.
3. **Propose** (`factory/propose.py`). The model receives the repo map and proposes candidate features with precise behaviour rules and acceptance checks. Any candidate whose new public names already exist in the source (`git grep`) is dropped, so features do not exist upstream.
4. **Pick distinct** (`factory/variation.py`). Candidates are compared on behaviour and acceptance wording (token overlap), feature kind and touched API. A candidate too similar to an accepted one is rejected.
5. **Generate** (`factory/generate.py`). For each feature the model writes `instruction.md`, the full new content of the source files it changes, and a new pytest file. The pipeline computes `solution.patch` with `git diff`, so the patch always applies to the base commit.
6. **Validate locally** (`factory/validate_local.py`). In two clean git worktrees: base + new tests must fail every feature test and keep existing tests passing; patched + new tests must pass everything. This produces SWE-bench-style `fail_to_pass.json` and `pass_to_pass.json`.
7. **Mutation test** (`factory/mutate.py`). Small breaks are injected only into lines the feature added (flipped comparisons, negated conditions, changed constants, `return None`). The feature tests must catch at least 60% of them, or the task goes back for stronger tests.
8. **Package** (`factory/package.py`). Writes the Harbor task directory. `test.sh` copies the feature test file into the repo, runs the full suite with JUnit output and `score.py` writes the reward to `/logs/verifier/reward.txt`.
9. **Harbor checks** (`factory/harbor_check.py`). Runs the official `nop` (expect 0.0) and `oracle` (expect 1.0) commands and stores the logs.
10. **Report** (`factory/report.py`). `report.json`, `report.md`, `report.html`.

Any failure in steps 5 to 9 is sent back to the model as feedback, up to 3 attempts per feature. Extra candidates (default 4) absorb rejections so the run still ends with 5 tasks.

## Design decisions

- **Full file content, not model-written diffs.** Models often produce diffs that do not apply. Writing whole files and diffing with git makes the patch exact.
- **Local pre-validation before Harbor.** Running pytest locally takes seconds; Docker builds take minutes. Only tasks that already pass locally reach Harbor.
- **Mutation testing in-house.** A small AST-checked mutator focused on the feature's added lines is faster and more relevant than mutating the whole library.
- **Reward computed from JUnit XML** so partial credit follows the brief exactly (any regression fails the task; otherwise the share of passing feature tests).
- **History-guided proposals.** Areas with high churn and co-change are where maintainers actually add features, which makes tasks realistic.

## Assumptions

- Harbor copies `tests/` and `solution/` into the container and runs `tests/test.sh` and `solution/solve.sh`; scripts locate their own files with `dirname` so the mount path does not matter.
- The repository is cloned at the base commit inside the Docker image at `/app/repo`.
- Feature tests live in a new file under `tests/`, so they never edit existing tests.

## Reused components

- The change-history analysis is adapted from Grassion's GitHub App, which maps how a codebase evolves to flag risky changes.
- pytest's JUnit XML output for scoring; git worktrees for clean, parallel-safe copies.

## Model choice

OpenAI (default gpt-4.1) or Anthropic Claude through their official Python SDKs, chosen by which API key is set (model set by `FACTORY_MODEL`). Two prompts: a planner (feature proposals from the repo map) and a writer (requirement, implementation, tests), both returning JSON.

## Tools and models declared

- Pipeline models: OpenAI gpt-4.1 by default (or Anthropic Claude), via the official Python SDKs; the model actually used is recorded in report.json.
- Coding assistants used to build the pipeline: Claude and Claude Code.
- Task runtime: Harbor 0.25.x, Docker, pytest. No other services.

## Variation strategy

Variation is enforced, not hoped for: the planner is told that renaming or rewording is not variation, proposals span different kinds (new option, new parameter, new type, behaviour change, new helper) and modules, and the similarity check rejects near-duplicates before any code is generated.

## Known limits

- Model output is non-deterministic; the report records every attempt and rejection so runs are inspectable.
- Mutation testing uses simple operators; it shows tests are not trivially weak, not that they are complete.
