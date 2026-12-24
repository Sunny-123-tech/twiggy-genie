@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
title Twiggy Genie
rem Discover existing interpreters only. Never ask the launcher to install Python.
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYLAUNCHER_ALWAYS_INSTALL="
set "PYLAUNCHER_DRYRUN="
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYTHONHOME="
set "PYTHONPATH="
set "PYTHONUTF8=1"
set "TG_VERIFY="
if /i "%~1"=="--check" set "TG_VERIFY=--check"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -I -X utf8 scripts\windows_setup.py --probe >nul 2>&1
    if not errorlevel 1 (
        ".venv\Scripts\python.exe" -I -X utf8 scripts\windows_setup.py %TG_VERIFY%
        goto done
    )
)
rem Ask the Windows Python Launcher for each supported version before using PATH.
for %%V in (3.11 3.12 3.13) do (
    py -%%V -I -X utf8 scripts\windows_setup.py --probe >nul 2>&1
    if not errorlevel 1 (
        py -%%V -I -X utf8 scripts\windows_setup.py %TG_VERIFY%
        goto done
    )
)
rem Check activated conda, common Anaconda installs and versioned PATH commands.
if not defined CONDA_PREFIX set "CONDA_PREFIX=%USERPROFILE%\anaconda3"
for %%P in ("%CONDA_PREFIX%\python.exe" "%USERPROFILE%\anaconda3\python.exe" "%ProgramData%\anaconda3\python.exe" "%LOCALAPPDATA%\anaconda3\python.exe" "%USERPROFILE%\miniconda3\python.exe" "python3.11.exe" "python3.12.exe" "python3.13.exe" "python.exe" "python3.exe") do (
    "%%~P" -I -X utf8 scripts\windows_setup.py --probe >nul 2>&1
    if not errorlevel 1 (
        "%%~P" -I -X utf8 scripts\windows_setup.py %TG_VERIFY%
        goto done
    )
)
echo No compatible interpreter was found. Run py -0p to see installed versions.
echo Or open Anaconda Prompt with Python 3.11 to 3.13 and run START_WINDOWS.bat.
goto fail
:done
if not errorlevel 1 exit /b 0
echo Twiggy Genie could not start. Review the message above.
:fail
if not defined TG_VERIFY pause
exit /b 1
