@echo off
chcp 65001 >nul
title NIMM - postures elementaires (squelette 2c)
cd /d "%~dp0"

echo ============================================
echo   NIMM - postures elementaires du squelette 2c
echo ============================================
echo.
echo Cette page montre le NOUVEAU squelette : la posture neutre,
echo puis chaque articulation isolee (hanche, genou, cheville, orteils,
echo epaule, coude, poignet) avec une verification du SENS de rotation.
echo.
echo Vert = coherent avec OpenSim. Rouge = a corriger.
echo Tout est statique : rien d'autre a lancer.
echo.

python outils\coach\squelette_v2.py
if errorlevel 1 (
    echo.
    echo ATTENTION : au moins une posture est ERR (voir ci-dessus).
)

echo.
start "" "frontend\coach_anim\postures_v2.html"
echo La page s'est ouverte dans ton navigateur.
echo.
pause
