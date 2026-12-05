@echo off
REM ===========================================================================
REM  Lance la console d'administration SEULE (frontend separe, port 3100)
REM ===========================================================================
REM  Utilisez Lancer-Tout.bat pour demarrer l'API + l'ERP + la console d'un coup.
REM  Ce fichier ne sert que si l'API tourne deja.
REM
REM  Prerequis :
REM    - API en ecoute (Lancer-Tout.bat, Lancer-ERP.bat ou `python run_dev.py`)
REM    - admin-frontend\.env.local : NEXT_PUBLIC_API_URL doit pointer vers CETTE
REM      API (8001 avec la pile de developpement, 8000 avec run_dev.py)
REM    - l'origine http://localhost:3100 doit figurer dans CORS_ORIGINS
REM      (les valeurs par defaut de developpement la contiennent)
REM ===========================================================================
setlocal
cd /d "%~dp0admin-frontend"

if not exist .env.local (
  if exist .env.example (
    echo Creation de .env.local a partir de .env.example...
    copy /y ".env.example" ".env.local" >nul
  )
)

if not exist node_modules (
  echo Installation des dependances de la console...
  call npm install
  if errorlevel 1 goto :error
)

echo.
echo Console d'administration : http://localhost:3100
echo API attendue : celle declaree dans admin-frontend\.env.local
echo.
call npm run dev
goto :eof

:error
echo.
echo Echec de l'installation des dependances.
pause
exit /b 1

