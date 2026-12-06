@echo off
rem Starts My AI Assistant without a terminal window. Then press Alt+A.
rem (Normally you don't need this: use the desktop / Start menu shortcut; it also starts with Windows.)
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0main.py"
