@echo off
setlocal
cd /d "%~dp0"
title Twiggy Genie
if exist ".venv\Scripts\python.exe" goto deps
py -3.12 --version >nul 2>&1
if errorlevel 1 goto other
py -3.12 -m venv .venv
if errorlevel 1 goto fail
goto deps
:other
python -c "import sys; assert (3,11) <= sys.version_info[:2] <= (3,13)" >nul 2>&1
if errorlevel 1 goto needpython
python -m venv .venv
if errorlevel 1 goto fail
:deps
if exist ".venv\installed.ok" goto launch
echo Installing Python packages in this project. The first run requires internet.
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
echo yes > ".venv\installed.ok"
:launch
echo Starting Twiggy Genie on http://127.0.0.1:8000
".venv\Scripts\python.exe" -m scripts.launch
if errorlevel 1 goto fail
exit /b 0
:needpython
echo Install Python 3.12 from https://www.python.org/downloads/windows/ with Add Python to PATH selected.
echo Then reopen START_WINDOWS.bat.
pause
exit /b 1
:fail
echo Start failed. Check the error above. Use Python 3.12 and a free port 8000.
pause
exit /b 1
