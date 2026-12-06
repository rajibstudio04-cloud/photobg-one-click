@echo off
setlocal
cd /d "%~dp0"
python -m ledger --port 48120
if errorlevel 1 (
  echo.
  echo Failed to start Smart Customer Ledger. Ensure Python 3.10+ is installed.
  pause
)
