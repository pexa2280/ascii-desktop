@echo off
setlocal
cd /d "%~dp0"
set "PY=python.exe"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if exist "dist\ASCII-Desktop.exe" (
  start "" /wait "dist\ASCII-Desktop.exe" --autostart off
) else (
  "%PY%" "desktop_wallpaper.py" --autostart off
)
if errorlevel 1 exit /b 1
rem Retire only the legacy shortcut created by the original launcher.
set "LINK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\ASCII_GPU_Wallpaper.lnk"
if exist "%LINK%" del /q "%LINK%"
echo ASCII Desktop autostart off
