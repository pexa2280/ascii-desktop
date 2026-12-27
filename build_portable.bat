@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" tests\bake_shaders.py
if errorlevel 1 exit /b 1
"%PY%" -m PyInstaller --clean --noconfirm --onefile --windowed --name ASCII-Desktop ^
  --specpath build --icon "%~dp0app_icon.ico" --exclude-module numpy --exclude-module tkinter --exclude-module _tkinter ^
  --add-data "%~dp0build\shaders.zip:." --add-data "%~dp0app_icon.ico:." ^
  --add-data "%~dp0assets\iris.png:assets" --add-data "%~dp0assets\scene_previews.png:assets" "%~dp0desktop_wallpaper.py"
if errorlevel 1 exit /b 1
echo Built dist\ASCII-Desktop.exe
