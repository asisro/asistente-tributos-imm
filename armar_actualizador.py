#!/usr/bin/env python3
"""
Arma "dist\\Actualizar Asistente de Tributos.exe" (un solo archivo) con la versión recién construida del asistente.
Lo llama construir.bat al final. Pone version.txt junto al exe y empaqueta SOLO los archivos del programa
(nunca configuracion.json, Planillas, resultados, facturas_descargadas, exploracion ni perfil_navegador).
"""
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
NOMBRE = "Asistente de Tributos Intendencia Montevideo"
DESTINO = BASE / "dist" / NOMBRE
PROGRAMA = [NOMBRE + ".exe", "_internal", "INSTRUCCIONES.md", "version.txt"]
TRABAJO = BASE / "build" / "actualizador"
SALIDA = "Actualizar Asistente de Tributos"


def main():
    if not (DESTINO / (NOMBRE + ".exe")).exists():
        print("!! No está", DESTINO / (NOMBRE + ".exe"))
        return 1
    version = datetime.now().strftime("%Y-%m-%d %H:%M")
    (DESTINO / "version.txt").write_text(version, encoding="utf-8")

    TRABAJO.mkdir(parents=True, exist_ok=True)
    zip_ = TRABAJO / "programa.zip"
    print("Empaquetando la versión", version, "…")
    with zipfile.ZipFile(zip_, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for nombre in PROGRAMA:
            ruta = DESTINO / nombre
            if ruta.is_dir():
                for f in sorted(ruta.rglob("*")):
                    if f.is_file():
                        z.write(f, f.relative_to(DESTINO).as_posix())
            elif ruta.exists():
                z.write(ruta, nombre)
    print(f"programa.zip: {zip_.stat().st_size / 2**20:.0f} MB")

    r = subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
                        "--name", SALIDA, "--distpath", str(BASE / "dist"), "--workpath", str(TRABAJO / "work"),
                        "--specpath", str(TRABAJO), "--add-data", f"{zip_};.",
                        str(BASE / "actualizador_migf.py")])
    if r.returncode:
        return r.returncode
    print()
    print(f"Actualizador: dist\\{SALIDA}.exe (versión {version})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
