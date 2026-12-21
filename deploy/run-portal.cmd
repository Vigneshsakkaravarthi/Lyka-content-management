@echo off
rem Keeps the portal running: restarts it 10 s after any exit. Log: data\logs\portal.log
cd /d "%~dp0.."
set PYTHONUNBUFFERED=1
if "%LYKA_SYNC_MINUTES%"=="" set LYKA_SYNC_MINUTES=30
:loop
echo [%date% %time%] starting portal>> data\logs\portal.log
python run.py >> data\logs\portal.log 2>&1
rem timeout needs a console; ping works in a hidden window
ping -n 11 127.0.0.1 >nul
goto loop
