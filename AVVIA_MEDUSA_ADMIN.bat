@echo off
setlocal
net session >nul 2>&1
if %errorlevel%==0 goto elevated
echo Richiesta dei privilegi di amministratore...
powershell -NoProfile -Command "Start-Process -FilePath '%~dp0AVVIA_MEDUSA.bat' -Verb RunAs"
exit /b
:elevated
call "%~dp0AVVIA_MEDUSA.bat"
