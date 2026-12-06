# Sample outputs

Each folder holds one full run, named `click-<release>-<first 12 characters of the base commit>`:

- `tasks/` the Harbor task packages (each `task.toml` records the full 40-character `base_commit`)
- `report.html`, `report.md`, `report.json` validation results per task: feature test count, nop and oracle rewards, mutation score, attempts
- `harbor_logs/` the raw `harbor run` output for every nop and oracle check
- `proposals.json` every feature the planner proposed, including the ones that were dropped and why
- `repo_map.json` the history and API map the proposals were based on

Created with `python -m factory run` followed by `python -m factory export`.
