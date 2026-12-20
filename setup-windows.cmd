@echo off
rem One-command setup for Windows: double-click this file, or run it in a terminal.
rem It checks for Python, Git, adb and GitHub's gh tool and asks before installing any.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup_windows.ps1" %*
set RESULT=%ERRORLEVEL%
echo.
pause
exit /b %RESULT%
