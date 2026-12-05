@echo off
chcp 65001 >nul
title ERP - Arret complet (ERP + console)
cd /d "%~dp0"

echo ============================================
echo   Arret des serveurs de developpement
echo ============================================
echo   - ERP      : http://localhost:3000
echo   - Console  : http://localhost:3100
echo   - API      : http://localhost:8001 et 8002
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERREUR] Python introuvable dans le PATH.
    pause
    exit /b 1
)

python backend\scripts\stop_servers.py

echo.
echo Tous les serveurs sont arretes ^(ERP et console^).
pause
