@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Preparing OrderPilot for first use...
 python -m venv .venv || goto fail
)
".venv\Scripts\python.exe" -c "from langgraph.graph import StateGraph" 2>nul
if errorlevel 1 (
 echo Installing OrderPilot dependencies...
 ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto fail
)
".venv\Scripts\python.exe" demo.py --open || goto fail
exit /b 0
:fail
echo Check that Python 3.12 or 3.13 is installed and the demo is not already open.
pause
exit /b 1
