@echo off
cd /d "%~dp0"
echo [NIMM_DEBUG] Demarrage du serveur en mode debug...
echo [NIMM_DEBUG] Les logs s'affichent ci-dessous.
echo [NIMM_DEBUG] Ferme cette fenetre pour arreter le serveur.
echo ================================================
:: Libere le port 8080 si un ancien processus tourne encore
:: Seul un ancien NIMM est arrete, jamais un autre programme.
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $_.OwningProcess); if ($p.CommandLine -like '*uvicorn*main:app*') { Stop-Process -Id $p.ProcessId -Force } }" >nul 2>&1
:: Le Python qui a les dependances de NIMM
set "PY=py"
py -c "import uvicorn" >nul 2>&1 || set "PY=python"
start /min cmd /c "timeout /t 4 /nobreak > nul && start http://localhost:8080"
%PY% -m uvicorn main:app --host 127.0.0.1 --port 8080
