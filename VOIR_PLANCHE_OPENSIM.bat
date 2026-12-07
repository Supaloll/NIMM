@echo off
chcp 65001 >nul
title NIMM - planche OpenSim (valeurs definitives)
cd /d "%~dp0"

echo ============================================
echo   NIMM - la planche OpenSim (valeurs definitives)
echo ============================================
echo.
echo Cette page montre le mannequin construit a partir des valeurs
echo lues directement dans le modele OpenSim : profil et face,
echo avec un tableau des valeurs (mm et px).
echo.
echo Tout est statique : il n'y a rien a lancer d'autre.
echo.

python outils\coach\planche_opensim.py
if errorlevel 1 (
    echo.
    echo ECHEC de la generation. Le message ci-dessus dit pourquoi.
    pause
    exit /b 1
)

echo.
start "" "frontend\coach_anim\planche_opensim.html"
echo La page s'est ouverte dans ton navigateur.
echo.
pause
