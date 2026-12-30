@echo off
rem Corre todas las pruebas (unit tests + sitios simulados) y muestra un resumen. No entra al sitio real.
rem   correr_pruebas.bat            todas (unos minutos)
rem   correr_pruebas.bat rapidas    solo los unit tests (segundos)
rem   correr_pruebas.bat deuda      solo las que tienen "deuda" en el nombre
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo No se encontro el entorno .venv de Python en esta carpeta.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pytest --version >nul 2>&1 || (
    echo Instalando pytest en el entorno de desarrollo...
    ".venv\Scripts\python.exe" -m pip install -q pytest
)
".venv\Scripts\python.exe" pruebas\correr_pruebas.py %*
set CODIGO=%ERRORLEVEL%
echo.
pause
exit /b %CODIGO%
