@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1

echo ====================================================================
echo   ENGLISH B2-C1 MOCK STUDIO (CEFR B2-C1)
echo   AI Neural Bilingual Voice Pack Setup (edge-tts / EN 10 + JA 7)
echo ====================================================================
echo.
echo This optional script installs "edge-tts" so you can enjoy ultra-natural
echo native-like multi-speaker English listening audio and bilingual explanations:
echo   - English (10): Ava, Andrew, Brian (Multilingual US), Jenny, Guy, Aria,
echo                   Sonia (UK), Ryan (UK), Natasha (AU), William (AU)
echo   - Japanese (7): Nanami, Keita, Aoi, Daichi, Mayu, Naoki, Shiori
echo.

call :FIND_PYTHON
if defined PY_CMD goto :DO_INSTALL

echo [ERROR] Python 3.10+ with pip was not found on this PC.
echo Please install Python 3 from https://www.python.org/downloads/
echo IMPORTANT: Check "Add python.exe to PATH" during installation.
echo.
pause
exit /b 1

:DO_INSTALL
echo Using Python: %PY_CMD%
echo.
echo [Step 1/2] Installing / upgrading edge-tts...
%PY_CMD% -m pip install --upgrade edge-tts
if errorlevel 1 (
  echo.
  echo [ERROR] Failed to install edge-tts.
  echo Please check your internet connection or try running with system Python.
  pause
  exit /b 1
)

echo.
echo [Step 2/2] Verifying edge-tts installation...
%PY_CMD% -c "import edge_tts; print('[OK] edge-tts is ready!')"
if errorlevel 1 (
  echo [ERROR] Verification failed.
  pause
  exit /b 1
)

echo.
echo ====================================================================
echo   [DONE] AI Neural Bilingual Voices (EN 10 + JA 7) are enabled!
echo   Launch start_windows.bat (port 8795) to enjoy multi-speaker
echo   native listening MP3s and click-to-read explanations.
echo ====================================================================
echo.
pause
exit /b 0

:FIND_PYTHON
set "PY_CMD="
py -3 -c "import sys, pip; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if not errorlevel 1 (
  set "PY_CMD=py -3"
  goto :EOF
)
python -c "import sys, pip; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
if not errorlevel 1 (
  set "PY_CMD=python"
  goto :EOF
)
python3 -c "import sys, pip; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>nul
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
