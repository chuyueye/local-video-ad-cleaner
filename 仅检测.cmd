@echo off
setlocal DisableDelayedExpansion
if "%~1"=="" (
  python -B "%~dp0app.py"
) else (
  python -B -u "%~dp0clean.py" --scan -- %*
  pause
)
if errorlevel 1 pause
