@echo off
chcp 65001 >nul
title NIMM - planche du mannequin
cd /d "%~dp0"

echo ============================================
echo   NIMM - la planche du mannequin
echo ============================================
echo.
echo Cette page montre le mannequin du coach en trois vues :
echo   - nouveau, de profil
echo   - nouveau, de face
echo   - ancien, de profil (pour comparer les proportions)
echo.
echo Tout est statique : il n'y a rien a lancer d'autre.
echo.

python outils\coach\planche.py
if errorlevel 1 (
    echo.
    echo ECHEC de la generation. Le message ci-dessus dit pourquoi.
    pause
    exit /b 1
)

echo.
start "" "frontend\coach_anim\planche_mannequin.html"
echo La page s'est ouverte dans ton navigateur.
echo.
pause
