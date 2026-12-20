@echo off
rem Start the FTC Control Hub Sync helper: double-click this file.
rem Leave the window open while you work. Close it to stop the helper.
title FTC Control Hub Sync helper (leave this window open)
cd /d "%~dp0"
where py >nul 2>nul && (py -3 scripts\local_helper.py %* & goto done)
where python >nul 2>nul && (python scripts\local_helper.py %* & goto done)
echo Python 3.10 or newer was not found. Run setup-windows.cmd first.
:done
echo.
echo The helper stopped. Read any message above, then press a key to close this window.
pause >nul
