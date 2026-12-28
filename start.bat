@echo off
REM A qick start option for demo, double click this file to start
REM It starts the server and makes the demo database if required
REM The web app directly opens in the browser
cd /d %~dp0
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 main.py
) else (
  python main.py
)
pause
