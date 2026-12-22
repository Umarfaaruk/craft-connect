@echo off
REM Start the Craft Connect backend for local development.
cd /d "%~dp0"
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
pause
