@echo off
setlocal EnableExtensions

rem Build a standalone Windows GUI executable from the NachaLibre source tree.
rem The build environment and output stay under the current user's Local AppData.

set "PYTHON_DOWNLOAD_URL=https://www.python.org/downloads/"
set "LAUNCHER_DIR=%~dp0"
if "%LAUNCHER_DIR:~-1%"=="\" set "LAUNCHER_DIR=%LAUNCHER_DIR:~0,-1%"
for %%I in ("%LAUNCHER_DIR%\..") do set "PROJECT_ROOT=%%~fI"

if not defined LOCALAPPDATA (
	echo Could not find the Windows Local AppData folder. >&2
	goto :build_error
)

rem Find Python 3.10+ with tkinter; both are needed to build the GUI application.
set "PYTHON_BIN="
set "PYTHON_ARGS="
for /f "delims=" %%P in ('where py 2^>nul') do (
	echo "%%P" | findstr /i "\\Microsoft\\WindowsApps\\" >nul
	if errorlevel 1 (
		"%%P" -3 -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
		if not errorlevel 1 (
			set "PYTHON_BIN=%%P"
			set "PYTHON_ARGS=-3"
			goto :python_found
		)
	)
)

rem The Python Launcher may not be installed; also search regular PATH entries.
for %%N in (python python3) do (
	for /f "delims=" %%P in ('where %%N 2^>nul') do (
		echo "%%P" | findstr /i "\\Microsoft\\WindowsApps\\" >nul
		if errorlevel 1 (
			"%%P" -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
			if not errorlevel 1 (
				set "PYTHON_BIN=%%P"
				set "PYTHON_ARGS="
				goto :python_found
			)
		)
	)
)

echo Python 3.10 or newer with tkinter is required to build NachaLibre. >&2
echo Download Python from: %PYTHON_DOWNLOAD_URL% >&2
choice /c YN /n /m "Open the Python download page now? [Y/N] "
if errorlevel 2 goto :build_error
if errorlevel 1 start "" "%PYTHON_DOWNLOAD_URL%"
goto :build_error

:python_found
rem Use a per-version virtual environment so PyInstaller does not modify user Python.
for /f "delims=" %%V in ('"%PYTHON_BIN%" %PYTHON_ARGS% -c "import sys; print('%%s.%%s' %% sys.version_info[:2])" 2^>nul') do set "PYTHON_VERSION=%%V"
if not defined PYTHON_VERSION (
	echo Could not determine the selected Python version. >&2
	goto :build_error
)

set "BUILD_ROOT=%LOCALAPPDATA%\NachaLibre\Compile"
set "BUILD_ENV=%BUILD_ROOT%\venv-py%PYTHON_VERSION%"
set "BUILD_PYTHON=%BUILD_ENV%\Scripts\python.exe"
set "OUTPUT_DIR=%LOCALAPPDATA%\NachaLibre\Compiled"

if not exist "%BUILD_PYTHON%" (
	echo Creating isolated build environment for Python %PYTHON_VERSION%...
	"%PYTHON_BIN%" %PYTHON_ARGS% -m venv "%BUILD_ENV%"
	if errorlevel 1 (
		echo Could not create the isolated Python build environment. >&2
		goto :build_error
	)
)

rem Confirm the existing or newly created environment still has Python and Tk available.
"%BUILD_PYTHON%" -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 (
	echo The saved build environment is unavailable or does not include tkinter. >&2
	echo Remove this folder and run Compile.bat again: "%BUILD_ENV%" >&2
	goto :build_error
)

rem Upgrade pip and install PyInstaller only inside the isolated build environment.
echo Installing or updating PyInstaller...
"%BUILD_PYTHON%" -m pip install --upgrade pip pyinstaller
if errorlevel 1 (
	echo Could not install PyInstaller. Check your internet connection and try again. >&2
	goto :build_error
)

if not exist "%OUTPUT_DIR%" mkdir "%OUTPUT_DIR%"
if errorlevel 1 (
	echo Could not create the executable output folder: %OUTPUT_DIR% >&2
	goto :build_error
)

rem The wrapper starts the GUI from the executable's folder; icons are bundled as read-only data.
rem Do not bundle ScriptFiles: it may contain private payroll or bank settings.
echo Building NachaLibre.exe...
"%BUILD_PYTHON%" -m PyInstaller ^
	--noconfirm ^
	--clean ^
	--onefile ^
	--windowed ^
	--name NachaLibre ^
	--icon "%PROJECT_ROOT%\ScriptIcons\ScriptIconBlack.ico" ^
	--add-data "%PROJECT_ROOT%\ScriptIcons;ScriptIcons" ^
	--paths "%PROJECT_ROOT%" ^
	--distpath "%OUTPUT_DIR%" ^
	--workpath "%BUILD_ROOT%\work" ^
	--specpath "%BUILD_ROOT%\spec" ^
	"%LAUNCHER_DIR%\NachaLibreEntry.py"
if errorlevel 1 (
	echo Build failed. Review the error output above. >&2
	goto :build_error
)
if not exist "%OUTPUT_DIR%\NachaLibre.exe" (
	echo Build completed without creating the expected executable. >&2
	goto :build_error
)

echo.
echo Build complete: "%OUTPUT_DIR%\NachaLibre.exe"
start "" "%OUTPUT_DIR%"
echo Press any key to close this window.
pause >nul
exit /b 0

:build_error
echo.
echo Press any key to close this window.
pause >nul
exit /b 1
