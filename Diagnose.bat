@echo off
rem Runs FlowDict diagnostics: hotkey test, mic test, device scan.
cd /d "%~dp0"
".venv\Scripts\python.exe" diagnose.py %*
pause
