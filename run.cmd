@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Creating a local Python environment...
    python -m venv .venv
    if errorlevel 1 goto failed
)
"%PY%" -m pip install --disable-pip-version-check -r requirements-analysis.txt
if errorlevel 1 goto failed
"%PY%" -u -m steam_analysis
if errorlevel 1 goto failed
echo Open dashboard\index.html to see the results.
pause
exit /b 0

:failed
echo Run failed. Check the message above.
pause
exit /b 1
