@echo off
rem Start the cockpit at http://localhost:8501 . Close this window to stop it.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating the virtual environment and installing libraries...
  python -m venv .venv || goto :error
  ".venv\Scripts\python" -m pip install -r requirements.txt || goto :error
)
".venv\Scripts\python" -m streamlit run app.py --server.address localhost
goto :eof
:error
echo Setup failed. See the README for manual steps.
pause
