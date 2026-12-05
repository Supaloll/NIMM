@echo off
chcp 65001 >nul
cd /d "%~dp0"
title NIMM - Photos des exercices du coach

echo.
echo   NIMM - Telecharger les photos des exercices
echo   ------------------------------------------
echo.
echo   Ce script va chercher les photos des 40 exercices du coach et les
echo   ranger dans data\coach_img.
echo.
echo   Rien de personnel n'est envoye : ce sont des images publiques
echo   (domaine public) qui descendent. Aucune conversation ni aucun
echo   souvenir n'est lu.
echo.
echo   A relancer sans risque : ce qui est deja la n'est pas
echo   retelecharge.
echo.

python --version >nul 2>&1
if errorlevel 1 (
    py outils\telecharger_images_coach.py
) else (
    python outils\telecharger_images_coach.py
)

echo.
if errorlevel 1 (
    echo   Il manque des images : lis les lignes ERR ci-dessus.
    echo   Le plus souvent, c'est une coupure reseau : relance simplement
    echo   ce fichier, il reprendra ou il s'est arrete.
) else (
    echo   Termine. La planche de controle s'ouvre dans ton navigateur :
    echo   tu y verras les 40 exercices et leurs deux positions.
    start "" "data\coach_img\planche.html"
)
echo.
pause
