@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if %ERRORLEVEL%==0 (
  python "%~dp0run.py" --watch
  goto :end
)

where py >nul 2>nul
if %ERRORLEVEL%==0 (
  py "%~dp0run.py" --watch
  goto :end
)

echo Python не установлен. См. README.
pause
exit /b 1

:end
pause
