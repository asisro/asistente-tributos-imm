@echo off
rem Genera el ejecutable "Asistente de Tributos Intendencia Montevideo" en dist\ (solo en la PC de desarrollo).
rem Requisitos: el entorno .venv con playwright, openpyxl y pyinstaller (pip install pyinstaller).
rem
rem Se construye en una carpeta aparte (build\nuevo) y despues se reemplazan SOLO el exe y _internal
rem en dist\: los datos que hay junto al exe (sesion, facturas, registros, Planillas, configuracion)
rem no se tocan, aunque alguna carpeta este abierta en otro programa.
cd /d "%~dp0"
set NOMBRE=Asistente de Tributos Intendencia Montevideo
set DESTINO=dist\%NOMBRE%
set NUEVO=build\nuevo\%NOMBRE%
set VIEJO=%DESTINO%\_version_anterior

if exist "%VIEJO%" rmdir /s /q "%VIEJO%"
if exist "%VIEJO%" (
  echo !! No se pudo borrar "%VIEJO%" de una construccion anterior. Cerra lo que la use y volve a ejecutar.
  goto :fin
)

.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed ^
  --name "%NOMBRE%" ^
  --distpath build\nuevo --workpath build\trabajo ^
  --collect-all playwright ^
  --hidden-import descargar_facturas_migf --hidden-import agregar_cuentas_migf ^
  --hidden-import eliminar_cuentas_migf --hidden-import gui_migf ^
  --hidden-import openpyxl ^
  --hidden-import drive_migf ^
  --hidden-import verificar_pagos_migf ^
  --hidden-import consultar_deuda_migf ^
  migf.py
if errorlevel 1 (
  echo !! Fallo PyInstaller: no se cambio nada en "%DESTINO%".
  goto :fin
)

rem Reemplazo: primero se aparta _internal (si el asistente esta abierto, Windows no deja y no se toca nada).
if not exist "%DESTINO%" mkdir "%DESTINO%"
mkdir "%VIEJO%"
if exist "%DESTINO%\_internal" move "%DESTINO%\_internal" "%VIEJO%\" >nul
if exist "%DESTINO%\_internal" (
  rmdir "%VIEJO%" 2>nul
  echo.
  echo !! El asistente de dist esta abierto ^(no se pudo apartar _internal^). Cerralo y volve a ejecutar.
  echo    No se cambio nada.
  goto :fin
)
if exist "%DESTINO%\%NOMBRE%.exe" move "%DESTINO%\%NOMBRE%.exe" "%VIEJO%\" >nul
rem Recien construida, el antivirus puede estar revisando _internal unos segundos: se reintenta.
set INTENTOS=0
:mover
move "%NUEVO%\_internal" "%DESTINO%\" >nul 2>nul
if not exist "%NUEVO%\_internal" goto :movido
set /a INTENTOS+=1
if %INTENTOS% GEQ 20 goto :movido
echo    _internal todavia en uso, reintento %INTENTOS% de 20...
ping -n 4 127.0.0.1 >nul
goto :mover
:movido
move "%NUEVO%\%NOMBRE%.exe" "%DESTINO%\" >nul
if not exist "%DESTINO%\%NOMBRE%.exe" goto :deshacer
if not exist "%DESTINO%\_internal" goto :deshacer
rmdir /s /q "%VIEJO%"

rem Se copian solo los archivos que el personal necesita; NUNCA perfil_navegador, resultados ni facturas.
copy /y INSTRUCCIONES.md "%DESTINO%\" >nul
if not exist "%DESTINO%\Planillas" mkdir "%DESTINO%\Planillas"

rem Actualizador de un solo archivo para llevar esta version a otras PC (escribe tambien version.txt).
echo.
echo Armando el actualizador...
.venv\Scripts\python.exe armar_actualizador.py
if errorlevel 1 echo !! No se pudo armar el actualizador (el asistente si quedo construido).
rmdir /s /q build 2>nul
del "%NOMBRE%.spec" 2>nul
echo.
echo Listo: %DESTINO%\%NOMBRE%.exe
echo Para actualizar o instalar en otra PC: mandar "dist\Actualizar Asistente de Tributos.exe" y ejecutarlo alli.
echo Se conservaron la sesion, las facturas y los registros que ya estaban junto al exe.
echo Para repartir: copiar la carpeta "%DESTINO%" SIN perfil_navegador, facturas_descargadas, resultados ni exploracion.
echo Se necesita Microsoft Edge (viene con Windows).
goto :fin

:deshacer
echo !! No se pudo poner la version nueva: se vuelve a la anterior.
if exist "%DESTINO%\_internal" if exist "%VIEJO%\_internal" rmdir /s /q "%DESTINO%\_internal"
if exist "%DESTINO%\%NOMBRE%.exe" if exist "%VIEJO%\%NOMBRE%.exe" del "%DESTINO%\%NOMBRE%.exe"
if exist "%VIEJO%\_internal" move "%VIEJO%\_internal" "%DESTINO%\" >nul
if exist "%VIEJO%\%NOMBRE%.exe" move "%VIEJO%\%NOMBRE%.exe" "%DESTINO%\" >nul
rmdir "%VIEJO%" 2>nul
:fin
pause
