@echo off
REM Script para ejecutar el scraper en modo visual (consola visible)
REM Esto es util para debugging y ver los logs en tiempo real.

echo [INFO] Construyendo la imagen Docker (arca-scraper)...
docker build -t arca-scraper .

if %errorlevel% neq 0 (
    echo [ERROR] Fallo la construccion de la imagen inside.
    pause
    exit /b %errorlevel%
)

echo.
echo [INFO] Iniciando contenedor en modo INTERACTIVO...
echo [INFO] Presiona Ctrl+C para detener.
echo.

REM --rm: Elimina el contenedor al salir
REM -it: Modo interactivo (para ver output)
REM --env-file .env: Carga las variables de entorno
REM -v %cd%:/app: Monta el directorio actual para guardar screenshots/archivos fuera del contenedor
docker run --rm -it --env-file .env -v "%cd%":/app arca-scraper

echo.
echo [INFO] Ejecucion finalizada.
pause
