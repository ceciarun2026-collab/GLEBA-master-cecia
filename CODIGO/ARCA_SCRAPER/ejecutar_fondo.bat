@echo off
REM Script para ejecutar el scraper en SEGUNDO PLANO (Background)
REM El contenedor seguira corriendo aunque cierres esta ventana.

echo [INFO] Construyendo la imagen Docker (arca-scraper)...
docker build -t arca-scraper .

if %errorlevel% neq 0 (
    echo [ERROR] Fallo la construccion de la imagen.
    pause
    exit /b %errorlevel%
)

echo.
echo [INFO] Deteniendo contenedores previos (si existen)...
docker stop arca-scraper-bg 2>nul
docker rm arca-scraper-bg 2>nul

echo.
echo [INFO] Iniciando contenedor en SEGUNDO PLANO...
REM -d: Detached (segundo plano)
REM --name: Nombre fijo para poder administrarlo facil
REM --restart unless-stopped: Se reinicia si falla o reinicias Docker/PC
docker run -d --restart unless-stopped --env-file .env --name arca-scraper-bg arca-scraper

echo.
echo [EXITO] El contenedor se esta ejecutando bajo el nombre: arca-scraper-bg
echo.
echo Comandos utiles:
echo   - Ver logs:    docker logs -f arca-scraper-bg
echo   - Detener:     docker stop arca-scraper-bg
echo.
pause
