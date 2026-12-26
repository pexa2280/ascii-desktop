@echo off
setlocal
cd /d "%~dp0"
set "PY=pythonw.exe"
if exist ".venv\Scripts\pythonw.exe" set "PY=.venv\Scripts\pythonw.exe"
start "" "%PY%" "%~dp0desktop_wallpaper.py" %*
