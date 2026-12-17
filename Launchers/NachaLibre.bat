@echo off
rem Keep launcher variables local to this batch run and enable newer cmd features.
setlocal EnableExtensions EnableDelayedExpansion

rem Launcher for NachaLibre on Windows.
rem Checks for Python 3.10+, offers to open python.org if missing/outdated,
rem and otherwise runs `python -m nachalibre` with all passed arguments.

set "PYTHON_DOWNLOAD_URL=https://www.python.org/downloads/"
rem Resolve paths from this file's location so the launcher works from any start folder.
set "LAUNCHER_DIR=%~dp0"
if "%LAUNCHER_DIR:~-1%"=="\" set "LAUNCHER_DIR=%LAUNCHER_DIR:~0,-1%"
for %%I in ("%LAUNCHER_DIR%\..") do set "PROJECT_ROOT=%%~fI"

rem Offer the desktop shortcut once per Windows user before starting Python discovery.
call :offer_desktop_shortcut

rem Keep the selected interpreter and its optional `-3` argument separate.
set "PYTHON_BIN="
set "PYTHON_ARGS="
rem If no Tk-enabled interpreter is found, remember the first valid CLI-capable one.
set "FALLBACK_PYTHON_BIN="
set "FALLBACK_PYTHON_ARGS="
rem Save the first old Python version so the final error can be specific.
set "FOUND_OLD_VERSION="

rem 1. Check the Windows Python Launcher (`py -3`) first; ignore Microsoft Store aliases.
rem Prefer Python 3.10+ with tkinter for the GUI, but keep a valid CLI-only fallback.
for /f "delims=" %%P in ('where py 2^>nul') do (
    echo "%%P" | findstr /i "\\Microsoft\\WindowsApps\\" >nul
    if errorlevel 1 (
        rem Check the required Python version without printing test output to the user.
        "%%P" -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
        if not errorlevel 1 (
            rem Prefer an interpreter that can open the GUI.
            "%%P" -3 -c "import tkinter" >nul 2>nul
            if not errorlevel 1 (
                set "PYTHON_BIN=%%P"
                set "PYTHON_ARGS=-3"
                goto :run_nachalibre
            )
            rem Retain this interpreter in case no Tk-enabled one is found.
            if not defined FALLBACK_PYTHON_BIN (
                set "FALLBACK_PYTHON_BIN=%%P"
                set "FALLBACK_PYTHON_ARGS=-3"
            )
        ) else (
            rem Record an older version for the helpful message shown if discovery fails.
            for /f "delims=" %%V in ('"%%P" -3 -c "import sys; print('%%s.%%s' %% sys.version_info[:2])" 2^>nul') do (
                if not defined FOUND_OLD_VERSION set "FOUND_OLD_VERSION=%%V"
            )
        )
    )
)

rem 2. Also search PATH for `python` and `python3`, skipping Store execution aliases.
rem This catches installations not registered with the Python Launcher.
for %%N in (python python3) do (
    for /f "delims=" %%P in ('where %%N 2^>nul') do (
        echo "%%P" | findstr /i "\\Microsoft\\WindowsApps\\" >nul
        if errorlevel 1 (
            rem Apply the same version and GUI preference checks to each PATH candidate.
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

rem Use a valid interpreter without Tk only when no GUI-capable option was found.
if defined FALLBACK_PYTHON_BIN (
    set "PYTHON_BIN=%FALLBACK_PYTHON_BIN%"
    set "PYTHON_ARGS=%FALLBACK_PYTHON_ARGS%"
    goto :run_nachalibre
)

rem Python 3.10+ was not found.
rem Explain whether Python was missing entirely or only found at an unsupported version.
echo. >&2
if defined FOUND_OLD_VERSION (
    echo NachaLibre requires Python 3.10 or newer ^(found Python !FOUND_OLD_VERSION!^). >&2
) else (
    echo Python 3.10 or newer is required to run NachaLibre, but Python was not found. >&2
)
echo Download Python from: %PYTHON_DOWNLOAD_URL% >&2
echo ^(Windows tip: Check "Add python.exe to PATH" during installation.^) >&2
echo. >&2

rem Let the user open the official download page; N continues without opening a browser.
choice /c YN /n /m "Open the Python download page in your browser now? [Y/N] "
if errorlevel 2 goto :done_missing
if errorlevel 1 (
    start "" "%PYTHON_DOWNLOAD_URL%"
    echo Opened %PYTHON_DOWNLOAD_URL% >&2
)

:done_missing
rem A batch file started with `cmd /c` may close immediately, so pause before returning.
set "_CMD_LINE=!cmdcmdline!"
if not "!_CMD_LINE:/c=!"=="!_CMD_LINE!" pause
exit /b 1

:run_nachalibre
rem Make the project importable without requiring the user to install the package.
if defined PYTHONPATH (
    set "PYTHONPATH=%PROJECT_ROOT%;%PYTHONPATH%"
) else (
    set "PYTHONPATH=%PROJECT_ROOT%"
)
rem Change folders only when the launcher was started in its own folder or no-argument
rem launch is outside a NachaLibre workspace; preserve caller-selected folders otherwise.
if /i "%CD%"=="%LAUNCHER_DIR%" (
    cd /d "%PROJECT_ROOT%"
) else if "%~1"=="" if not exist "ScriptFiles\" (
    cd /d "%PROJECT_ROOT%"
)
"%PYTHON_BIN%" %PYTHON_ARGS% -m nachalibre %*
set "EXIT_CODE=%errorlevel%"
exit /b %EXIT_CODE%

:offer_desktop_shortcut
rem Store the user's answer under Local AppData so it is not asked on every launch.
if not defined LOCALAPPDATA set "LOCALAPPDATA=%USERPROFILE%\AppData\Local"
set "SHORTCUT_STATE_DIR=%LOCALAPPDATA%\NachaLibre"
set "SHORTCUT_PROMPTED=%SHORTCUT_STATE_DIR%\desktop-shortcut-prompted"
if exist "%SHORTCUT_PROMPTED%" exit /b 0

rem Remember both yes and no answers; only create a shortcut when the user accepts.
echo.
choice /c YN /n /m "Create a NachaLibre desktop shortcut? [Y/N] "
if errorlevel 2 (
    call :remember_shortcut_choice
    exit /b 0
)

rem The PowerShell helper reads the Windows theme and creates or updates the .lnk file.
where powershell.exe >nul 2>nul
if errorlevel 1 (
    echo Could not create the desktop shortcut: PowerShell is unavailable. >&2
    exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%LAUNCHER_DIR%\CreateDesktopShortcut.ps1" -LauncherPath "%~f0"
if errorlevel 1 exit /b 1

call :remember_shortcut_choice
exit /b 0

:remember_shortcut_choice
rem Create the state folder if needed, then save a small marker for future launches.
if not exist "%SHORTCUT_STATE_DIR%" mkdir "%SHORTCUT_STATE_DIR%" >nul 2>nul
if exist "%SHORTCUT_STATE_DIR%" >"%SHORTCUT_PROMPTED%" echo Shortcut prompt answered.
exit /b 0
