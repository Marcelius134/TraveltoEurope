@echo off
rem EuropeTravel AI service (FastAPI) on its own. start_all.bat starts it for you.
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

echo.
echo EuropeTravel AI service is starting at http://127.0.0.1:8000  (API docs: /docs)
echo Keep this window open. Press Ctrl+C here to stop it.
echo.
"venv\Scripts\python.exe" -m uvicorn ai_service.main:app --port 8000
goto end

:no_python
echo Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/
goto end

:no_venv
echo Could not create the "venv" folder. Check that you can write to this folder.
goto end

:no_packages
echo Could not install the packages. Check your internet connection and run this file again.

:end
pause
