#!/bin/bash
# One-shot run for judges (Linux/macOS). Needs Docker running and OPENAI_API_KEY (or ANTHROPIC_API_KEY) set.
set -euo pipefail
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install "harbor==0.25.*"
python -m factory run --commit 8.5.1 --tasks 5
python -m factory export
