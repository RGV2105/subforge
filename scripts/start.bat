@echo off
setlocal

:: ============================================================
:: SubForge - Arrancar en modo desarrollo (Windows 10/11)
:: ============================================================
:: Levanta el backend (FastAPI) en una ventana y el frontend +
:: Electron (Vite) en otra. Requiere haber corrido antes
:: scripts\install.bat al menos una vez.
:: ============================================================

cd /d "%~dp0\.."

if not exist "backend\venv" (
    echo No se encontro el entorno virtual del backend.
    echo Ejecuta primero scripts\install.bat
    pause
    exit /b 1
)

if not exist "node_modules" (
    echo No se encontraron las dependencias de Node.
    echo Ejecuta primero scripts\install.bat
    pause
    exit /b 1
)

echo Iniciando backend en una nueva ventana...
start "SubForge Backend" cmd /k "cd /d "%cd%\backend" && call venv\Scripts\activate.bat && python -m app.main"

echo Esperando a que el backend arranque...
timeout /t 4 /nobreak >nul

echo Iniciando frontend + Electron en una nueva ventana...
start "SubForge Frontend" cmd /k "cd /d "%cd%" && npm run dev"

echo.
echo SubForge arrancando en dos ventanas separadas.
echo Cierra ambas ventanas para detener la aplicacion por completo.
echo.
