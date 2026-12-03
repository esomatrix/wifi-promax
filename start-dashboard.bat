@echo off
rem Double-click this file on Windows to open the Wi-Fi dashboard in your browser.
rem Close this window to stop the dashboard.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 dashboard\server.py --open
  goto :eof
)
where python >nul 2>nul
if %errorlevel%==0 (
  python dashboard\server.py --open
  goto :eof
)
echo Python 3 is needed. Install it with:  winget install Python.Python.3.12
pause
