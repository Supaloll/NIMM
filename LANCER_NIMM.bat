@echo off
cd /d "%~dp0"
set "NIMM_DIR=%~dp0"
if "%NIMM_DIR:~-1%"=="\" set "NIMM_DIR=%NIMM_DIR:~0,-1%"

:: Mise a jour desactivee -- utiliser le bouton Mise a jour dans les reglages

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

echo [NIMM] Demarrage...
tailscale serve --bg http://localhost:8080 >nul 2>&1
:: La sortie technique partait dans une fenetre cachee : perdue, donc
:: indiagnosticable -- et de toute facon illisible au lecteur d'ecran.
:: Elle est desormais ecrite dans nimm.log, que les Reglages savent afficher.
if exist "%NIMM_DIR%\nimm.log" move /Y "%NIMM_DIR%\nimm.log" "%NIMM_DIR%\nimm.log.1" >nul 2>&1
:: Ecoute sur 127.0.0.1 UNIQUEMENT (audit du 18/10/2026) : en 0.0.0.0, tout appareil
:: du reseau local pouvait piloter l'API sans authentification. L'acces mobile
:: passe par `tailscale serve`, qui vise localhost : il n'est pas touche.
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process '%PY%' -ArgumentList @('-m','uvicorn','main:app','--host','127.0.0.1','--port','8080') -WorkingDirectory '%NIMM_DIR%' -WindowStyle Hidden -RedirectStandardOutput '%NIMM_DIR%\nimm.log' -RedirectStandardError '%NIMM_DIR%\nimm.err.log'"

timeout /t 4 /nobreak >nul
start http://localhost:8080
