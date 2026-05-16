@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if %ERRORLEVEL%==0 (
  set PY=python
  goto :run
)

where py >nul 2>nul
if %ERRORLEVEL%==0 (
  set PY=py
  goto :run
)

echo.
echo   Python не установлен.
echo   Скачайте с https://www.python.org/downloads/windows/
echo   ВАЖНО: при установке поставьте галочку "Add Python to PATH".
echo   После установки запустите этот файл ещё раз.
echo.
pause
exit /b 1

:run
%PY% "%~dp0run.py" %*
pause
