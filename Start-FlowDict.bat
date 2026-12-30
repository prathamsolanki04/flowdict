@echo off
rem Starts FlowDict in the system tray (no console window).
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" main.py
