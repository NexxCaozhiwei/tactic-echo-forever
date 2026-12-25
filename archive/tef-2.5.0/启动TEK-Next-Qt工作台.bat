@echo off
setlocal EnableExtensions DisableDelayedExpansion
title Launch TEK Next Qt Workbench (source)

rem ============================================================
rem  Stable launcher: runs the Qt workbench directly from source
rem  using the local venv. No build, no _internal, no PyInstaller.
rem  Code changes take effect on the next launch.
rem  Plain ASCII output on purpose: do NOT add chcp 65001.
rem  Usage: double-click, or run with -nopause to skip the pause.
rem ============================================================

set "ROOT=%~dp0"
cd /d "%ROOT%" 2>nul
if errorlevel 1 (
  echo [ERROR] Cannot enter script directory: %~dp0
  goto :fail
)

set "LAUNCHPS=%ROOT%experiments\tef-next-mvp\run-qt-source.ps1"
if not exist "%LAUNCHPS%" (
  echo [ERROR] Launcher script not found: %LAUNCHPS%
  goto :fail
)

where pwsh >nul 2>&1
if not errorlevel 1 (
  set "PSCMD=pwsh -NoLogo -NoProfile -ExecutionPolicy Bypass -File"
) else (
  where powershell >nul 2>&1
  if not errorlevel 1 (
    set "PSCMD=powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File"
  ) else (
    echo [ERROR] No PowerShell found. Install PowerShell 7 or use Windows PowerShell.
    goto :fail
  )
)

echo [INFO] Starting TEK Next Qt Workbench from source...
echo [INFO] Launcher: %LAUNCHPS%
echo.

%PSCMD% "%LAUNCHPS%"
set "RC=%ERRORLEVEL%"

echo.
if "%RC%"=="0" (
  echo [OK] Workbench exited normally.
) else (
  echo [FAIL] Workbench exited with code: %RC%
)

if /i "%~1"=="-nopause" exit /b %RC%
pause
exit /b %RC%

:fail
echo.
echo [ERROR] Launch aborted before starting.
if /i "%~1"=="-nopause" exit /b 1
pause
exit /b 1
