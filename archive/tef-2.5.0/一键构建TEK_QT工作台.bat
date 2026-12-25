@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Build TEK Next Qt Workbench

rem ============================================================
rem  One-click build for TEK Next Qt Workbench (experimental).
rem  Plain ASCII output on purpose: do NOT add chcp 65001 or
rem  non-ASCII text, cmd.exe keeps this file codepage-safe.
rem  Usage: double-click, or run with -nopause to skip the pause.
rem ============================================================

set "ROOT=%~dp0"
cd /d "%ROOT%" 2>nul
if errorlevel 1 (
  echo [ERROR] Cannot enter script directory: %~dp0
  goto :fail_hard
)

echo.
echo ================================================================
echo   TEK Next Qt Workbench - one-click build
echo ================================================================

where pwsh >nul 2>&1
if errorlevel 1 (
  echo [ERROR] pwsh.exe not found in PATH. Install PowerShell 7.
  goto :fail_soft
)

set "PY=%ROOT%build\tek-next-qt-venv\Scripts\python.exe"
if not exist "%PY%" (
  echo [ERROR] Qt venv not found: %PY%
  goto :fail_soft
)

set "BUILDPS=%ROOT%experiments\tef-next-mvp\build-tek-next-qt-workbench.ps1"
if not exist "%BUILDPS%" (
  echo [ERROR] Build script not found: %BUILDPS%
  goto :fail_soft
)

for /f "usebackq delims=" %%T in (`pwsh -NoLogo -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"`) do set "STAMP=%%T"
if not defined STAMP (
  echo [ERROR] Could not generate a build timestamp.
  goto :fail_soft
)

rem Fixed output path so the desktop shortcut stays valid across rebuilds.
set "OUTPUT=%ROOT%dist\tef-qt"
set "ISOTMP=%ROOT%.buildtmp-qt\%STAMP%\temp"
set "ISOAPP=%ROOT%.buildtmp-qt\%STAMP%\localappdata"
if not exist "%ISOTMP%" mkdir "%ISOTMP%" >nul 2>&1
if not exist "%ISOAPP%" mkdir "%ISOAPP%" >nul 2>&1

rem Isolate temp dirs so the build never touches the real work ledger.
set "TMP=%ISOTMP%"
set "TEMP=%ISOTMP%"
set "TMPDIR=%ISOTMP%"
set "LOCALAPPDATA=%ISOAPP%"

echo [INFO] Root     : %ROOT%
echo [INFO] Output   : %OUTPUT%
echo [INFO] TMP      : %ISOTMP%
echo [INFO] AppData  : %ISOAPP%
echo [INFO] Building... (Qt regression + PyInstaller + build info + smoke test)
echo.

pwsh -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%BUILDPS%" -OutputDirectory "%OUTPUT%"
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo [OK] Build succeeded.
  echo [OK] EXE: %OUTPUT%\TEK-Next-Qt-Workbench\TEK-Next-Qt-Workbench.exe
) else (
  echo [FAIL] Build failed. Exit code: %RC%
  echo [FAIL] See the error output above.
)

if /i "%~1"=="-nopause" exit /b %RC%
pause
exit /b %RC%

:fail_soft
echo.
echo [ERROR] Build aborted before starting.
if /i "%~1"=="-nopause" exit /b 1
pause
exit /b 1

:fail_hard
echo.
pause
exit /b 1
