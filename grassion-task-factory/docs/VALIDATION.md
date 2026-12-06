# Validation evidence

## Automated checks per task

| Check | How | Pass condition |
|---|---|---|
| Baseline suite | full pytest run at the base commit | all existing tests pass |
| Local nop | base worktree + new tests | every feature test fails, no existing test breaks |
| Local oracle | patched worktree + new tests | every test passes |
| Mutation | small breaks injected into the feature's added lines | at least 60% of mutants caught |
| Harbor nop | `harbor run -p <task> -a nop -k 1 -o <out> --no-delete -y` | reward 0.0 |
| Harbor oracle | `harbor run -p <task> -a oracle -k 1 -o <out> --no-delete -y` | reward 1.0 |

Results for every task are in `sample_outputs/<run>/report.html` and the raw logs in `harbor_logs/`.

## Failure cases

Every rejected candidate and failed attempt is listed in `report.json` (`rejected`) with the reason, for example: feature already exists upstream, too similar to an accepted task, feature tests already passing on the base code, regressions, low mutation score, or a failed Harbor check.

## Manual fixes

| Date | Task | What was changed by hand | Why |
|---|---|---|---|
| | | none so far | |

Rule: outputs are not edited by hand. If a fix is needed, the pipeline is changed and rerun, and the change is recorded here.
