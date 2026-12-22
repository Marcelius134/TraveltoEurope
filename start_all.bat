@echo off
rem EuropeTravel: start the website AND the AI service with one double-click.
rem Two windows open: this one (the website) and one for the AI service. Keep both open.
setlocal
cd /d "%~dp0"

set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% --version >nul 2>nul
if errorlevel 1 goto no_python

if exist "venv\Scripts\python.exe" goto install
echo Setting up for the first time. This takes a minute...
%PY% -m venv venv
if errorlevel 1 goto no_venv

:install
"venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto no_packages

if not exist ".env" echo NOTE: no .env file found. The AI will use simple keyword matching. See .env.example.
start "EuropeTravel AI service" cmd /k ""venv\Scripts\python.exe" -m uvicorn ai_service.main:app --port 8000"

echo.
echo EuropeTravel is starting at http://127.0.0.1:5000
echo Keep this window and the AI service window open. Press Ctrl+C here to stop the website.
echo.
start "" /b "venv\Scripts\python.exe" -c "import time, webbrowser; time.sleep(3); webbrowser.open('http://127.0.0.1:5000')"
"venv\Scripts\python.exe" -m flask run
goto end

:no_python
echo Python was not found.
echo Install Python 3.10 or newer from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" during the install. Then run this file again.
goto end

:no_venv
echo Could not create the "venv" folder. Check that you can write to this folder.
goto end

:no_packages
echo Could not install the packages. Check your internet connection and run this file again.

:end
pause
