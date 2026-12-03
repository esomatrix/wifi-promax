@echo off
rem Double-click this file on Windows to open the Wi-Fi dashboard in your browser.
rem Close this window to stop the dashboard.
title Wifi ProMax
cd /d "%~dp0"
call :find
if defined PY goto run
where winget >nul 2>nul
if errorlevel 1 goto manual
echo Wifi ProMax needs Python, a free program. It is not on this computer yet.
choice /c YN /m "Install Python now"
if errorlevel 2 goto manual
winget install --id Python.Python.3.12 --exact --source winget --scope user
call :find
if defined PY goto run
:manual
echo.
echo Install Python from https://www.python.org/downloads/ and then open this file again.
pause
exit /b 1

:run
%PY% dashboard\server.py --open
if errorlevel 1 pause
exit /b

:find
rem Windows has a fake "python" that only opens the Store, so check that each one really runs.
set "PY="
py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if defined PY exit /b
python -c "import sys; sys.exit(sys.version_info[0] != 3)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY exit /b
for %%P in ("%LocalAppData%\Programs\Python\Python312\python.exe") do if exist %%P set PY=%%P
exit /b
