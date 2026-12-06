# One-shot run on Windows PowerShell. Needs Docker Desktop running and $env:OPENAI_API_KEY (or ANTHROPIC_API_KEY) set.
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install "harbor==0.25.*"
python -m factory run --commit 8.5.1 --tasks 5
python -m factory export
