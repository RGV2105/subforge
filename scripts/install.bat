@echo off
setlocal enabledelayedexpansion

:: ============================================================
:: SubForge - Instalador de dependencias (Windows 10/11)
:: ============================================================
:: Instala todo lo necesario para correr el proyecto en modo
:: desarrollo: entorno virtual de Python + dependencias del
:: backend, y dependencias de Node para el frontend/Electron.
::
:: Uso: doble click en este archivo, o desde una terminal:
::   scripts\install.bat
:: ============================================================

echo.
echo ===============================================
echo   SubForge - Instalacion de dependencias
echo ===============================================
echo.

cd /d "%~dp0\.."

:: --------------------------------------------------------------
:: 1. Encontrar una version de Python REALMENTE instalada y
::    compatible (3.10/3.11/3.12).
::
::    Las librerias de IA (faster-whisper -^> ctranslate2/av, y
::    mas adelante torch/paddlepaddle) son paquetes compilados que
::    tardan en dar soporte a versiones nuevas de Python. En
::    Python 3.13+ suelen faltar wheels precompilados y pip
::    intenta compilar desde codigo fuente, lo cual falla si no
::    tienes Visual Studio Build Tools / Rust instalados.
::
::    NOTA: "py -3.12 --version" puede devolver exito incluso si
::    esa version NO esta instalada (el launcher a veces cae al
::    interprete por defecto). Por eso verificamos ejecutando
::    codigo real y comparando la salida, no solo el errorlevel.
:: --------------------------------------------------------------
echo [1/5] Buscando una version de Python compatible (3.10 - 3.12)...

set PYTHON_CMD=
set PYTHON_FOUND_VERSION=

where py >nul 2>nul
if not errorlevel 1 (
    for %%V in (3.12 3.11 3.10) do (
        if not defined PYTHON_CMD (
            set "PROBE="
            for /f "delims=" %%O in ('py -%%V -c "print(1)" 2^>nul') do set "PROBE=%%O"
            if "!PROBE!"=="1" (
                set PYTHON_CMD=py -%%V
                set PYTHON_FOUND_VERSION=%%V
            )
        )
    )
)

:: Si no hay Launcher o ninguna version pedida esta instalada,
:: probamos si el "python" del PATH ya es compatible por si solo.
if not defined PYTHON_CMD (
    where python >nul 2>nul
    if not errorlevel 1 (
        for /f "tokens=2" %%v in ('python --version 2^>^&1') do set RAW_VERSION=%%v
        for /f "tokens=1,2 delims=." %%a in ("!RAW_VERSION!") do (
            set PY_MAJOR=%%a
            set PY_MINOR=%%b
        )
        if "!PY_MAJOR!"=="3" (
            if !PY_MINOR! GEQ 10 if !PY_MINOR! LEQ 12 (
                set PYTHON_CMD=python
                set PYTHON_FOUND_VERSION=!RAW_VERSION!
            )
        )
    )
)

:: --------------------------------------------------------------
:: Si aun no encontramos nada compatible, y existe el Python
:: Launcher moderno (soporta "py install X.Y" para descargar una
:: version oficial), ofrecemos instalarla automaticamente.
:: --------------------------------------------------------------
if not defined PYTHON_CMD (
    where py >nul 2>nul
    if not errorlevel 1 (
        py install --help >nul 2>nul
        if not errorlevel 1 (
            echo.
            echo   No tienes Python 3.10-3.12 instalado, pero tu Python
            echo   Launcher soporta instalar versiones oficiales automaticamente.
            echo.
            set /p AUTOINSTALL="Instalar Python 3.12 automaticamente ahora? (s/n): "
            if /i "!AUTOINSTALL!"=="s" (
                py install 3.12
                set "PROBE="
                for /f "delims=" %%O in ('py -3.12 -c "print(1)" 2^>nul') do set "PROBE=%%O"
                if "!PROBE!"=="1" (
                    set PYTHON_CMD=py -3.12
                    set PYTHON_FOUND_VERSION=3.12
                )
            )
        )
    )
)

if not defined PYTHON_CMD (
    echo.
    echo ===============================================
    echo   AVISO: no se encontro Python 3.10-3.12
    echo ===============================================
    echo.
    where python >nul 2>nul
    if not errorlevel 1 (
        for /f "tokens=2" %%v in ('python --version 2^>^&1') do echo   Version detectada: %%v
    )
    echo.
    echo   Esa version puede ser demasiado nueva para instalar
    echo   faster-whisper y sus dependencias ^(ctranslate2, av^), que
    echo   son paquetes compilados y suelen tardar meses en dar
    echo   soporte a versiones nuevas de Python. Si continuas, pip
    echo   intentara compilarlos desde codigo fuente y probablemente
    echo   fallara pidiendo Visual Studio Build Tools / Rust.
    echo.
    echo   RECOMENDADO: instala Python 3.12 manualmente desde
    echo   https://www.python.org/downloads/release/python-3120/
    echo   ^(marca "Add python.exe to PATH" al instalar^) y vuelve a
    echo   correr este script - lo detectara automaticamente, sin
    echo   afectar la version que ya tienes.
    echo.
    set /p CONTINUAR="Continuar de todas formas con la version actual? (s/n): "
    if /i not "!CONTINUAR!"=="s" (
        exit /b 1
    )
    where python >nul 2>nul
    if errorlevel 1 (
        echo   No se encontro Python en el PATH en absoluto. Abortando.
        pause
        exit /b 1
    )
    set PYTHON_CMD=python
    set PYTHON_FOUND_VERSION=desconocida
)

echo   Usando: !PYTHON_CMD! (version !PYTHON_FOUND_VERSION!)
echo.

:: --------------------------------------------------------------
:: 2. Verificar Node.js
:: --------------------------------------------------------------
echo [2/5] Verificando Node.js...
where node >nul 2>nul
if errorlevel 1 (
    echo.
    echo ERROR: No se encontro Node.js en el PATH.
    echo Instala Node.js 18 LTS o superior desde https://nodejs.org/
    echo.
    pause
    exit /b 1
)
for /f "tokens=1" %%v in ('node --version 2^>^&1') do set NODE_VERSION=%%v
echo   Node.js %NODE_VERSION% encontrado.
echo.

:: --------------------------------------------------------------
:: 3. Crear entorno virtual de Python (si no existe o esta roto)
:: --------------------------------------------------------------
echo [3/5] Configurando entorno virtual de Python (backend)...

if exist "backend\venv" (
    if not exist "backend\venv\Scripts\python.exe" (
        echo   El entorno virtual existente esta incompleto/roto, se recreara.
        rmdir /s /q "backend\venv"
    )
)

if not exist "backend\venv" (
    !PYTHON_CMD! -m venv backend\venv
    if errorlevel 1 (
        echo ERROR: no se pudo crear el entorno virtual.
        pause
        exit /b 1
    )
) else (
    echo   Entorno virtual ya existe, se reutiliza.
    echo   ^(si quieres forzar la version de Python detectada arriba,
    echo    borra la carpeta backend\venv y vuelve a correr este script^)
)

:: Verificacion dura: si tras crearlo el ejecutable no existe, algo
:: fallo silenciosamente (por ejemplo, el launcher cayo a una version
:: distinta a la pedida). No seguimos con una instalacion a medias.
if not exist "backend\venv\Scripts\python.exe" (
    echo.
    echo ERROR: el entorno virtual no se creo correctamente
    echo ^(no existe backend\venv\Scripts\python.exe^).
    echo.
    echo Borra la carpeta backend\venv manualmente y vuelve a correr
    echo este script. Si el problema persiste, instala Python 3.12
    echo desde https://www.python.org/downloads/release/python-3120/
    echo.
    pause
    exit /b 1
)

echo   Entorno virtual listo en backend\venv
for /f "tokens=2" %%v in ('"backend\venv\Scripts\python.exe" --version 2^>^&1') do echo   Version dentro del venv: %%v
echo.

:: --------------------------------------------------------------
:: 4. Instalar dependencias del backend
::
::    Se usa directamente el python.exe del venv en vez de
::    "call activate.bat" para evitar depender del estado de la
::    sesion de cmd (activate/deactivate pueden fallar en silencio
::    si el venv quedo en un estado inesperado).
:: --------------------------------------------------------------
echo [4/5] Instalando dependencias de Python (esto puede tardar varios minutos)...
"backend\venv\Scripts\python.exe" -m pip install --upgrade pip >nul
"backend\venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
if errorlevel 1 (
    echo.
    echo ===============================================
    echo   ERROR instalando dependencias de Python
    echo ===============================================
    echo.
    echo Si el error menciona pydantic-core, av, ctranslate2 o torch,
    echo y pide Rust o "Microsoft Visual C++ Build Tools", es un
    echo problema de version de Python muy nueva sin wheels
    echo precompilados todavia disponibles para esa version.
    echo.
    echo Solucion: instala Python 3.12 desde
    echo https://www.python.org/downloads/release/python-3120/
    echo ^(marca "Add python.exe to PATH"^), borra la carpeta
    echo backend\venv, y vuelve a correr este script.
    echo.
    pause
    exit /b 1
)
echo   Dependencias de Python instaladas correctamente.
echo.

:: --------------------------------------------------------------
:: 5. Instalar dependencias de Node (frontend + Electron)
:: --------------------------------------------------------------
echo [5/5] Instalando dependencias de Node (frontend/Electron)...
call npm install
if errorlevel 1 (
    echo.
    echo ERROR: fallo "npm install".
    echo Revisa el mensaje de error de npm arriba.
    pause
    exit /b 1
)
echo   Dependencias de Node instaladas correctamente.
echo.

echo ===============================================
echo   Instalacion completa.
echo ===============================================
echo.

:: --------------------------------------------------------------
:: Verificacion informativa de FFmpeg (no bloquea la instalacion,
:: pero la Fase 3 en adelante -importacion de videos- lo necesita).
:: --------------------------------------------------------------
where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo ===============================================
    echo   AVISO: FFmpeg no esta instalado / no esta en el PATH
    echo ===============================================
    echo.
    echo   La importacion de videos no funcionara hasta que lo instales.
    echo   En una terminal, corre:
    echo.
    echo     winget install ffmpeg
    echo.
    echo   Luego reinicia la terminal y vuelve a iniciar SubForge.
    echo   Si no tienes winget, descarga un build estatico desde
    echo   https://www.gyan.dev/ffmpeg/builds/ y agrega su carpeta
    echo   "bin" al PATH manualmente.
    echo.
) else (
    echo   FFmpeg encontrado correctamente.
    echo.
)

echo Para correr la app en modo desarrollo, en DOS terminales separadas:
echo.
echo   Terminal 1 (backend):
echo     backend\venv\Scripts\activate
echo     python -m app.main         (ejecutar dentro de backend\)
echo.
echo   Terminal 2 (frontend + Electron):
echo     npm run dev
echo.
echo O simplemente corre scripts\start.bat para lanzar ambas cosas a la vez.
echo.
pause
