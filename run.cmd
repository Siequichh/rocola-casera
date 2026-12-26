@echo off
cd /d "%~dp0"
if not exist .venv\ready (
  echo Setting things up for the first time. This takes a couple of minutes...
  python -m venv .venv && .venv\Scripts\python.exe -m pip install -q -r requirements.txt && echo ok>.venv\ready
)
if not exist .venv\ready (
  echo Setup failed. Check your internet connection and that you have Python 3.12 or newer: https://www.python.org/downloads/
  pause
  exit /b 1
)
.venv\Scripts\python.exe server.py %*
pause
