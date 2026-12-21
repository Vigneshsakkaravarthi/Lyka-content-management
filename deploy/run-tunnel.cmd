@echo off
rem Keeps the Cloudflare tunnel up: restarts it 10 s after any exit. Log: data\logs\tunnel.log
rem Uses the named tunnel in %USERPROFILE%\.cloudflared\config.yml when it exists (permanent address),
rem otherwise a quick tunnel whose random trycloudflare.com address is written to the log.
cd /d "%~dp0.."
set CF=%LOCALAPPDATA%\cloudflared\cloudflared.exe
:loop
echo [%date% %time%] starting tunnel>> data\logs\tunnel.log
if exist "%USERPROFILE%\.cloudflared\config.yml" (
  "%CF%" tunnel --no-autoupdate run >> data\logs\tunnel.log 2>&1
) else (
  "%CF%" tunnel --no-autoupdate --url http://localhost:8765 >> data\logs\tunnel.log 2>&1
)
rem timeout needs a console; ping works in a hidden window
ping -n 11 127.0.0.1 >nul
goto loop
