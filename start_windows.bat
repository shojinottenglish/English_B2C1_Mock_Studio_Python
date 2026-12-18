@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1

echo ====================================================================
echo   ENGLISH B2-C1 MOCK STUDIO - Port 8795
echo   Starting Python Local Server (30 Mock Exams / Voice / A3 DOCX)
echo ====================================================================

if not exist "app.py" goto :ERR_NO_APP

call :FIND_PYTHON
if defined PY_CMD goto :RUN_APP

echo [INFO] Python 3.10+ was not found on this PC.
echo.
echo Choose how to install Python 3:
echo   [1] Install official Python 3.12 via Windows winget
echo   [2] Cancel and install manually from https://www.python.org/downloads/
echo.
set "SETUP_CHOICE="
set /p SETUP_CHOICE="Enter 1 or 2 [default 1]: "
if "%SETUP_CHOICE%"=="" set "SETUP_CHOICE=1"

if "%SETUP_CHOICE%"=="1" goto :DO_WINGET
goto :ERR_NO_PY

:DO_WINGET
echo Installing Python 3.12 via winget...
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
echo.
echo [INFO] Installation finished. Please double-click start_windows.bat again!
pause
exit /b 0

:RUN_APP
echo Using Python: %PY_CMD%
chcp 65001 >nul 2>nul
%PY_CMD% "app.py" %*
if errorlevel 1 (
  echo.
  echo [ERROR] App exited with an error. Check the message above.
)
echo.
pause
exit /b 0

:ERR_NO_APP
echo [ERROR] app.py was not found in this folder!
echo Please RIGHT-CLICK the ZIP file and select "Extract All" first,
echo then run start_windows.bat inside the extracted folder.
echo.
pause
exit /b 1

:ERR_NO_PY
echo.
echo [ERROR] Python 3.10+ is not available.
echo Please download Python 3 from https://www.python.org/downloads/
echo IMPORTANT: Check "Add python.exe to PATH" during installation.
echo.
pause
exit /b 1

:FIND_PYTHON
set "PY_CMD="
if exist "%~dp0python_runtime\python.exe" (
  set PY_CMD="%~dp0python_runtime\python.exe"
  goto :EOF
)
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if not errorlevel 1 (
  set "PY_CMD=py -3"
  goto :EOF
)
python -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if not errorlevel 1 (
  set "PY_CMD=python"
  goto :EOF
)
python3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if not errorlevel 1 (
  set "PY_CMD=python3"
  goto :EOF
)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python31*" "C:\Python31*" "C:\Program Files\Python31*") do (
  if exist "%%~D\python.exe" (
    set PY_CMD="%%~D\python.exe"
    goto :EOF
  )
)
for %%P in ("%USERPROFILE%\anaconda3\python.exe" "%USERPROFILE%\miniconda3\python.exe" "%LOCALAPPDATA%\anaconda3\python.exe" "%LOCALAPPDATA%\miniconda3\python.exe") do (
  if exist %%P (
    set PY_CMD=%%P
    goto :EOF
  )
)
goto :EOF
