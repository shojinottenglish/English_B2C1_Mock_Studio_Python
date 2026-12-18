@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1

echo ====================================================================
echo   ENGLISH B2-C1 MOCK STUDIO - Protected Mode Test (--protected)
echo   Port 8795 / EB21 License Lock, Watermark, Anti-Copy, Export Lock
echo ====================================================================

if not exist "app.py" goto :ERR_NO_APP

call :FIND_PYTHON
if not defined PY_CMD goto :ERR_NO_PY

echo Using Python: %PY_CMD%
chcp 65001 >nul 2>nul
%PY_CMD% "app.py" --protected %*
if errorlevel 1 (
  echo.
  echo [ERROR] App exited with an error. Check the message above.
)
echo.
pause
exit /b 0

:ERR_NO_APP
echo [ERROR] app.py was not found in this folder!
echo Please RIGHT-CLICK the ZIP file and select "Extract All" first.
echo.
pause
exit /b 1

:ERR_NO_PY
echo.
echo [ERROR] Python 3.10+ was not found on this PC.
echo Please run start_windows.bat first or install Python 3 from:
echo   https://www.python.org/downloads/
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
