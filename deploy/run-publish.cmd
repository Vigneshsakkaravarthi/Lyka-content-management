@echo off
rem Keeps the permanent workers.dev address pointing at the current tunnel. Log: data\logs\publish.log
cd /d "%~dp0.."
set PYTHONUNBUFFERED=1
:loop
python deploy\publish_url.py >> data\logs\publish.log 2>&1
rem timeout needs a console; ping works in a hidden window
ping -n 31 127.0.0.1 >nul
goto loop
