@echo off
rem Genera el ejecutable "Asistente de Tributos Intendencia Montevideo" en dist\ (solo en la PC de desarrollo).
rem Requisitos: el entorno .venv con playwright, openpyxl y pyinstaller (pip install pyinstaller).
cd /d "%~dp0"
set NOMBRE=Asistente de Tributos Intendencia Montevideo

.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed ^
  --name "%NOMBRE%" ^
  --collect-all playwright ^
  --hidden-import descargar_facturas_migf --hidden-import agregar_cuentas_migf ^
  --hidden-import eliminar_cuentas_migf --hidden-import gui_migf ^
  --hidden-import openpyxl ^
  migf.py
if errorlevel 1 goto :fin

rem Se copian solo los archivos que el personal necesita; NUNCA perfil_navegador, resultados ni facturas.
copy /y INSTRUCCIONES.md "dist\%NOMBRE%\" >nul
if not exist "dist\%NOMBRE%\Planillas" mkdir "dist\%NOMBRE%\Planillas"
echo.
echo Listo: dist\%NOMBRE%\%NOMBRE%.exe
echo Copiar la carpeta completa "dist\%NOMBRE%" a la otra PC. Se necesita Microsoft Edge (viene con Windows).
:fin
pause
