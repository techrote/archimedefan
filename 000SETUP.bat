@echo off
setlocal
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r requirements-lock.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install --no-deps -e .
if errorlevel 1 goto fail
echo Environment ready. Run 000LAB.bat to open the research laboratory.
pause
exit /b 0
:fail
echo Setup failed. Python 3.11 or newer and internet access for packages are required.
pause
exit /b 1
