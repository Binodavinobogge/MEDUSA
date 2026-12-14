@echo off
setlocal
title MEDUSA Remote
cd /d "%~dp0"
echo MEDUSA Remote - sola lettura, per vedere PC e rete dal telefono.
echo Leggi la sezione "Dal telefono" del README prima di aprirlo fuori casa.
echo.
if not exist ".venv\Scripts\python.exe" (
  echo Prima avvia AVVIA_MEDUSA.bat una volta, per creare l'ambiente.
  pause
  exit /b 1
)
rem Per il telefono su Tailscale: aggiungi --host <indirizzo Tailscale del PC> (vedi README)
".venv\Scripts\python.exe" -m core.remote %*
pause
