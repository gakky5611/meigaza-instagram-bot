@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
  start "" ".venv\Scripts\pythonw.exe" "studio.py"
) else (
  echo Set up the Python environment first. See README.md.
  pause
)
