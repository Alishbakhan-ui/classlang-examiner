@echo off
rem run.bat - opens the ClassLang dashboard in its own window.
rem Double-click it. To stop, close the small "ClassLang server" window.

title ClassLang Examiner
cd /d "%~dp0"
set URL=http://localhost:8501

rem Is the dashboard already running? Then only open the window.
curl -s -f -o nul %URL%/_stcore/health && goto open

echo Starting the ClassLang dashboard, please wait...
start "ClassLang server" /min python -m streamlit run dashboard/app.py --server.headless true

rem Ask once a second if it is ready, for at most 60 seconds.
set TRIES=0
:wait
curl -s -f -o nul %URL%/_stcore/health && goto open
set /a TRIES+=1
if %TRIES% geq 60 goto failed
ping -n 2 127.0.0.1 >nul
goto wait

:open
rem --app opens Edge without an address bar. Without Edge: the default browser.
reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe" >nul 2>&1
if %errorlevel%==0 (
    start "" msedge --app=%URL%
) else (
    start "" %URL%
)
exit /b 0

:failed
echo.
echo The dashboard did not start. Try this command to see the reason:
echo     python -m streamlit run dashboard/app.py
pause
exit /b 1
