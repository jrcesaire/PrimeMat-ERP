@echo off
chcp 65001 >nul
title ERP - Demarrage complet (ERP + console d'administration)
cd /d "%~dp0"

echo ============================================
echo   ERP Materiaux de Construction - Demarrage complet
echo ============================================
echo.
echo   API      : http://localhost:8001/api/v1
echo   ERP      : http://localhost:3000
echo   Console  : http://localhost:3100  (reservee aux comptes admin:view)
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERREUR] Python introuvable dans le PATH.
    pause
    exit /b 1
)

where node >nul 2>nul
if errorlevel 1 (
    echo [ERREUR] Node.js introuvable dans le PATH ^(requis pour les deux frontends^).
    pause
    exit /b 1
)

echo [1/5] Arret des anciens serveurs (ERP et console)...
python backend\scripts\stop_servers.py
echo.

echo [2/5] Demarrage des backends (ports 8001 et 8002)...
python backend\scripts\restart_servers.py
echo.

echo [3/5] Demarrage du frontend ERP (port 3000)...
python backend\scripts\start_frontend.py
echo.

echo [4/5] Demarrage de la console d'administration (port 3100)...
python backend\scripts\start_admin_console.py
if errorlevel 1 (
    echo.
    echo [AVERTISSEMENT] La console n'a pas demarre. L'ERP reste utilisable.
    echo Voir backend\logs\next_3100.err.log
)
echo.

echo [5/5] Verification
python backend\scripts\health_check.py
echo.

echo ============================================
echo   Adresses
echo ============================================
echo   ERP     : http://localhost:3000
echo   Console : http://localhost:3100
echo.
echo Les quatre lignes ci-dessus doivent afficher "HTTP 200"
echo ^(le backend 2 peut repondre 404 sur / : seule l'API compte^).
echo.
echo Comptes : admin@abc.com  (mot de passe dans backend\.env)
echo.
echo Vous pouvez fermer cette fenetre, les serveurs continuent
echo de tourner en arriere-plan.
echo.
echo Pour tout arreter :  Arreter-Tout.bat
echo.
pause
