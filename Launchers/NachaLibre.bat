@echo off
setlocal EnableExtensions EnableDelayedExpansion

rem Launcher for NachaLibre on Windows.
rem Checks for Python 3.10+, offers to open python.org if missing/outdated,
rem and otherwise runs `python -m nachalibre` with all passed arguments.

set "PYTHON_DOWNLOAD_URL=https://www.python.org/downloads/"
set "LAUNCHER_DIR=%~dp0"
if "%LAUNCHER_DIR:~-1%"=="\" set "LAUNCHER_DIR=%LAUNCHER_DIR:~0,-1%"
for %%I in ("%LAUNCHER_DIR%\..") do set "PROJECT_ROOT=%%~fI"

set "PYTHON_BIN="
set "PYTHON_ARGS="
set "FALLBACK_PYTHON_BIN="
set "FALLBACK_PYTHON_ARGS="
set "FOUND_OLD_VERSION="

rem 1. Check the Windows Python Launcher (`py -3`) first, avoiding WindowsApps stubs.
rem Prefer a Python 3.10+ interpreter that includes tkinter, falling back to any 3.10+.
for /f "delims=" %%P in ('where py 2^>nul') do (
    echo "%%P" | findstr /i "\\Microsoft\\WindowsApps\\" >nul
    if errorlevel 1 (
        "%%P" -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
        if not errorlevel 1 (
            "%%P" -3 -c "import tkinter" >nul 2>nul
            if not errorlevel 1 (
                set "PYTHON_BIN=%%P"
                set "PYTHON_ARGS=-3"
                goto :run_nachalibre
            )
            if not defined FALLBACK_PYTHON_BIN (
                set "FALLBACK_PYTHON_BIN=%%P"
                set "FALLBACK_PYTHON_ARGS=-3"
            )
        ) else (
            for /f "delims=" %%V in ('"%%P" -3 -c "import sys; print('%%s.%%s' %% sys.version_info[:2])" 2^>nul') do (
                if not defined FOUND_OLD_VERSION set "FOUND_OLD_VERSION=%%V"
            )
        )
    )
)

rem 2. Check `python` and `python3` on PATH, skipping Microsoft Store App Execution Aliases.
for %%N in (python python3) do (
    for /f "delims=" %%P in ('where %%N 2^>nul') do (
        echo "%%P" | findstr /i "\\Microsoft\\WindowsApps\\" >nul
        if errorlevel 1 (
            "%%P" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
            if not errorlevel 1 (
                "%%P" -c "import tkinter" >nul 2>nul
                if not errorlevel 1 (
                    set "PYTHON_BIN=%%P"
                    set "PYTHON_ARGS="
                    goto :run_nachalibre
                )
                if not defined FALLBACK_PYTHON_BIN (
                    set "FALLBACK_PYTHON_BIN=%%P"
                    set "FALLBACK_PYTHON_ARGS="
                )
            ) else (
                for /f "delims=" %%V in ('"%%P" -c "import sys; print('%%s.%%s' %% sys.version_info[:2])" 2^>nul') do (
                    if not defined FOUND_OLD_VERSION set "FOUND_OLD_VERSION=%%V"
                )
            )
        )
    )
)

if defined FALLBACK_PYTHON_BIN (
    set "PYTHON_BIN=%FALLBACK_PYTHON_BIN%"
    set "PYTHON_ARGS=%FALLBACK_PYTHON_ARGS%"
    goto :run_nachalibre
)

rem Python 3.10+ was not found.
echo. >&2
if defined FOUND_OLD_VERSION (
    echo NachaLibre requires Python 3.10 or newer ^(found Python !FOUND_OLD_VERSION!^). >&2
) else (
    echo Python 3.10 or newer is required to run NachaLibre, but Python was not found. >&2
)
echo Download Python from: %PYTHON_DOWNLOAD_URL% >&2
echo ^(Windows tip: Check "Add python.exe to PATH" during installation.^) >&2
echo. >&2

choice /c YN /n /m "Open the Python download page in your browser now? [Y/N] "
if errorlevel 2 goto :done_missing
if errorlevel 1 (
    start "" "%PYTHON_DOWNLOAD_URL%"
    echo Opened %PYTHON_DOWNLOAD_URL% >&2
)

:done_missing
set "_CMD_LINE=!cmdcmdline!"
if not "!_CMD_LINE:/c=!"=="!_CMD_LINE!" pause
exit /b 1

:run_nachalibre
if defined PYTHONPATH (
    set "PYTHONPATH=%PROJECT_ROOT%;%PYTHONPATH%"
) else (
    set "PYTHONPATH=%PROJECT_ROOT%"
)
if /i "%CD%"=="%LAUNCHER_DIR%" (
    cd /d "%PROJECT_ROOT%"
) else if "%~1"=="" if not exist "ScriptFiles\" (
    cd /d "%PROJECT_ROOT%"
)
"%PYTHON_BIN%" %PYTHON_ARGS% -m nachalibre %*
set "EXIT_CODE=%errorlevel%"
exit /b %EXIT_CODE%
