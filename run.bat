@echo off
rem Start the dashboard. Works without activating the virtual environment,
rem so PowerShell's script policy does not matter.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Setting up for the first time...
  python -m venv .venv || goto :error
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :error
)
".venv\Scripts\python.exe" -m streamlit run app.py --server.address localhost
goto :eof
:error
echo Setup failed. Check that Python 3.12 or newer is installed.
pause
