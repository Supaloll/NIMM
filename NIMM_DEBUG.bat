@echo off
cd /d "%~dp0"
echo [NIMM_DEBUG] Demarrage du serveur en mode debug...
echo [NIMM_DEBUG] Les logs s'affichent ci-dessous.
echo [NIMM_DEBUG] Ferme cette fenetre pour arreter le serveur.
echo ================================================
:: Libere le port 8080 si un ancien processus tourne encore
:: Seul l'ancien NIMM de CE dossier est arrete (numero note dans data\nimm.pid).
powershell -NoProfile -Command "$c = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1; if (-not $c) { exit 0 }; $mien = Get-Content 'data\nimm.pid' -ErrorAction SilentlyContinue; $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $c.OwningProcess); $f = Get-Item 'data\nimm.pid' -ErrorAction SilentlyContinue; if ($mien -and [int]$mien -eq $c.OwningProcess -and $p.CommandLine -like '*uvicorn*main:app*' -and $p.CreationDate -le $f.LastWriteTime) { Stop-Process -Id $c.OwningProcess -Force; Start-Sleep -Seconds 1; exit 0 }; exit 1"
if errorlevel 1 (
    echo [NIMM] Le port 8080 est occupe par un autre programme, ou par un ancien NIMM.
    echo [NIMM] Ferme-le, ou redemarre l'ordinateur, puis relance NIMM.
    pause
    exit /b 1
)
:: Journaux en UTF-8
set "PYTHONUTF8=1"
:: Le Python qui a les dependances de NIMM
set "PY=py"
py -c "import uvicorn" >nul 2>&1 || set "PY=python"
start /min cmd /c "timeout /t 4 /nobreak > nul && start http://localhost:8080"
%PY% -m uvicorn main:app --host 127.0.0.1 --port 8080
