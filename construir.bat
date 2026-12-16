@echo off
rem Genera el ejecutable "Asistente de Tributos Intendencia Montevideo" en dist\ (solo en la PC de desarrollo).
rem Requisitos: el entorno .venv con playwright, openpyxl y pyinstaller (pip install pyinstaller).
cd /d "%~dp0"
set NOMBRE=Asistente de Tributos Intendencia Montevideo
set DESTINO=dist\%NOMBRE%
set RESPALDO=respaldo_datos_exe

rem PyInstaller borra la carpeta del exe. Se apartan antes los datos del usuario que hay ahi
rem (sesion, facturas, registros, configuracion) y se devuelven al terminar.
if exist "%RESPALDO%" (
  echo !! Ya existe la carpeta %RESPALDO% de una construccion anterior que no termino.
  echo    Revisala y devolve su contenido a "%DESTINO%" antes de volver a construir.
  goto :fin
)
mkdir "%RESPALDO%"
for %%D in (perfil_navegador facturas_descargadas resultados exploracion Planillas) do (
  if exist "%DESTINO%\%%D" move "%DESTINO%\%%D" "%RESPALDO%\" >nul
)
if exist "%DESTINO%\configuracion.json" move "%DESTINO%\configuracion.json" "%RESPALDO%\" >nul

rem Si algo no se pudo apartar (carpeta abierta en el Explorador, PDF abierto...), NO se construye:
rem PyInstaller lo borraria.
set QUEDO=
for %%D in (perfil_navegador facturas_descargadas resultados exploracion Planillas configuracion.json) do (
  if exist "%DESTINO%\%%D" set QUEDO=%%D
)
if defined QUEDO (
  echo.
  echo !! No se pudo apartar "%QUEDO%": esta en uso. Cerra el asistente, las ventanas del Explorador
  echo    y los PDF abiertos de esa carpeta, y volve a ejecutar construir.bat. No se borro nada.
  set ERROR_CONSTRUCCION=1
  goto :devolver
)

.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed ^
  --name "%NOMBRE%" ^
  --collect-all playwright ^
  --hidden-import descargar_facturas_migf --hidden-import agregar_cuentas_migf ^
  --hidden-import eliminar_cuentas_migf --hidden-import gui_migf ^
  --hidden-import openpyxl ^
  --hidden-import drive_migf ^
  migf.py
set ERROR_CONSTRUCCION=%errorlevel%

:devolver
rem Devolver los datos (aunque la construccion haya fallado).
if not exist "%DESTINO%" mkdir "%DESTINO%"
for %%D in (perfil_navegador facturas_descargadas resultados exploracion Planillas) do (
  if exist "%RESPALDO%\%%D" move "%RESPALDO%\%%D" "%DESTINO%\" >nul
)
if exist "%RESPALDO%\configuracion.json" move "%RESPALDO%\configuracion.json" "%DESTINO%\" >nul
rmdir "%RESPALDO%" 2>nul
if exist "%RESPALDO%" echo !! No se pudo devolver todo: revisar la carpeta %RESPALDO%.
if not "%ERROR_CONSTRUCCION%"=="0" goto :fin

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
:fin
pause
