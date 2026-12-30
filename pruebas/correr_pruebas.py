"""Corre todas las pruebas y muestra un resumen. No entra al sitio real de la Intendencia ni a Google.

    .venv\\Scripts\\python.exe pruebas\\correr_pruebas.py            todas (unos minutos: abren navegadores)
    .venv\\Scripts\\python.exe pruebas\\correr_pruebas.py rapidas    solo los unit tests (segundos)
    .venv\\Scripts\\python.exe pruebas\\correr_pruebas.py deuda pdf  solo las que tienen esas palabras en el nombre

Primero van los unit tests (pruebas/unitarias, con pytest): la lógica sin navegador. Después las pruebas con
sitios simulados (pruebas/sitio_simulado_*.py y pruebas/prueba_*.py): cada una levanta una copia local del sitio,
corre el programa de verdad con un navegador y termina con "RESULTADO: OK" o "RESULTADO: FALLA".

Las simuladas que usan solo su carpeta temporal corren de a varias a la vez (A_LA_VEZ, por defecto 4; la variable
MIGF_PRUEBAS_A_LA_VEZ=1 las corre de a una). Las marcadas "aparte" (la ventana y Drive) escriben en resultados/
(vistas previas) o en configuracion.json: van después, de a una, con una copia de esos datos antes de cada una que se
restaura al terminar. Sale con código 1 si alguna falla.
"""
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

PROYECTO = Path(__file__).resolve().parent.parent
PRUEBAS = PROYECTO / "pruebas"
PYTHON = sys.executable
LIMITE_S = 450  # por prueba (corriendo varias juntas, cada una tarda algo más que sola)
try:
    A_LA_VEZ = max(1, int(os.environ.get("MIGF_PRUEBAS_A_LA_VEZ", "4")))
except ValueError:
    A_LA_VEZ = 4

# (nombre, archivo, argumentos extra, variables de entorno, ¿recibe carpeta del proyecto y temporal?,
#  segundos aproximados sola (para largar primero las lentas), ¿aparte?: escribe en resultados/ o configuracion.json)
SIMULADAS = [
    ("Descargar facturas", "sitio_simulado_descargar.py", [], {}, True, 84, False),
    ("Descargar: solo Tributos", "sitio_simulado_descargar.py", ["tributos"], {}, True, 47, False),
    ("Descargar: cuentas sueltas", "sitio_simulado_descargar.py", ["cuenta", "1001", "1007"], {}, True, 16, False),
    ("Descargar: saltear y sobrescribir", "sitio_simulado_descargar.py", [], {"PRUEBA_REPETIR": "1"}, True, 215, False),
    ("Descargar: PDF en pestaña nueva", "sitio_simulado_pdf.py", [], {}, True, 10, False),
    ("Adicional mercantil", "sitio_simulado_mercantil.py", [], {}, True, 131, False),
    ("Agregar cuentas", "sitio_simulado_agregar.py", [], {}, True, 48, False),
    ("Agregar: Tributos y Saneamiento", "sitio_simulado_agregar_tributos.py", [], {}, True, 9, False),
    ("Verificar en Mis cuentas", "sitio_simulado_verificar.py", [], {}, True, 13, False),
    ("Verificador de pagos", "sitio_simulado_pagos.py", [], {}, True, 58, False),
    ("Consultar deuda", "sitio_simulado_deuda.py", [], {}, True, 78, False),
    ("Quitar cuentas", "sitio_simulado_eliminar.py", [], {}, True, 68, False),
    ("Cerrar el navegador a mitad", "prueba_cierre_navegador.py", [], {}, False, 2, False),
    ("Google Drive", "prueba_drive_navegador.py", [], {}, True, 34, True),
    ("Ventana: descargar una cuenta", "prueba_gui_descargar_cuenta.py", [], {}, False, 3, True),
    ("Ventana: revisar planilla", "prueba_gui_revisar.py", [], {}, False, 14, True),
]


def foto_datos():
    """Contenido actual de resultados/ (solo el primer nivel) y de configuracion.json."""
    archivos = [PROYECTO / "configuracion.json"]
    resultados = PROYECTO / "resultados"
    if resultados.is_dir():
        archivos += [f for f in resultados.iterdir() if f.is_file()]
    return {f: f.read_bytes() for f in archivos if f.is_file()}


def restaurar(foto):
    cambios = 0
    resultados = PROYECTO / "resultados"
    actuales = [f for f in resultados.iterdir() if f.is_file()] if resultados.is_dir() else []
    for f in actuales + [PROYECTO / "configuracion.json"]:
        if f.is_file() and f not in foto:
            f.unlink()  # lo creó la prueba
            cambios += 1
    for f, datos in foto.items():
        if not f.is_file() or f.read_bytes() != datos:
            f.write_bytes(datos)
            cambios += 1
    return cambios


def correr(comando, entorno_extra, carpeta_log, nombre):
    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", **entorno_extra}
    inicio = time.time()
    try:
        r = subprocess.run(comando, cwd=PROYECTO, env=entorno, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=LIMITE_S)
        salida, codigo = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        salida = (e.stdout or "") if isinstance(e.stdout, str) else ""
        salida += f"\n!! Se cortó: tardó más de {LIMITE_S} s."
        codigo = None
    log = carpeta_log / (re.sub(r"[^\w]+", "_", nombre).strip("_") + ".log")
    log.write_text(salida, encoding="utf-8")
    return salida, codigo, time.time() - inicio, log


def veredicto_simulada(salida, codigo):
    resultados = re.findall(r"^RESULTADO:\s*(\S+)", salida, re.M)
    if codigo is None:
        return "FALLA", "tardó demasiado"
    if not resultados:
        return "FALLA", f"no terminó (código {codigo})"
    if resultados[-1] == "SALTEADA":
        return "SALTEADA", next((l for l in salida.splitlines() if l.strip()), "")
    if codigo != 0 or any(r != "OK" for r in resultados):
        return "FALLA", ""
    return "OK", ""


def main():
    filtros = [a.lower() for a in sys.argv[1:] if a.lower() != "rapidas"]
    solo_unitarios = "rapidas" in [a.lower() for a in sys.argv[1:]]
    if any(a in ("ayuda", "-h", "--help") for a in filtros):
        print(__doc__)
        return 0
    carpeta = Path(tempfile.mkdtemp(prefix="pruebas_migf_"))
    comienzo = time.time()
    filas = []

    if not filtros or any(f in "unit tests unitarios" for f in filtros):
        print(">> Unit tests (pytest)...", flush=True)
        salida, codigo, segundos, log = correr(
            [PYTHON, "-m", "pytest", str(PRUEBAS / "unitarias"), "-q", "-p", "no:cacheprovider", "--color=no"],
            {}, carpeta, "unit tests")
        resumen = (re.findall(r"^=*\s*(\d+ (?:passed|failed).*?)\s*=*$", salida, re.M) or [""])[-1]
        resumen = resumen.replace("passed", "bien").replace("failed", "mal").replace("in ", "en ")
        filas.append(("Unit tests", "OK" if codigo == 0 else "FALLA", segundos, resumen, log, salida))
        print(f"   {filas[-1][1]}  {resumen}", flush=True)

    if not solo_unitarios:
        elegidas = [s for s in SIMULADAS
                    if not filtros or any(f in f"{s[0]} {s[1]}".lower() for f in filtros)]
        juntas = sorted([s for s in elegidas if not s[6]], key=lambda s: -s[5])  # primero las lentas
        aparte = [s for s in elegidas if s[6]]
        hechas = {}

        def una(prueba):
            nombre, archivo, args, entorno, con_carpetas = prueba[:5]
            comando = [PYTHON, str(PRUEBAS / archivo)]
            if con_carpetas:
                tmp = carpeta / re.sub(r"[^\w]+", "_", nombre)
                tmp.mkdir()
                comando += [str(PROYECTO), str(tmp)]
            salida, codigo, segundos, log = correr(comando + args, entorno, carpeta, nombre)
            estado, nota = veredicto_simulada(salida, codigo)
            return nombre, estado, segundos, nota, log, salida

        def anotar(fila, restaurados):
            if restaurados:
                fila = (fila[0], fila[1], fila[2], (fila[3] + " · " if fila[3] else "")
                        + f"se restauraron {restaurados} archivos de datos", *fila[4:])
            hechas[fila[0]] = fila
            print(f"   {fila[1]:<5} {fila[0]}  ({fila[2]:.0f} s)", flush=True)

        if juntas:
            print(f">> {len(juntas)} pruebas simuladas, de a {min(A_LA_VEZ, len(juntas))} a la vez "
                  f"(van apareciendo a medida que terminan)...", flush=True)
            foto = foto_datos()  # no deberían tocar los datos del proyecto; por las dudas se controla igual
            try:
                with ThreadPoolExecutor(max_workers=A_LA_VEZ) as grupo:
                    for futuro in as_completed([grupo.submit(una, s) for s in juntas]):
                        anotar(futuro.result(), 0)
            finally:
                restaurados = restaurar(foto)
            if restaurados:
                print(f"   (se restauraron {restaurados} archivos de datos que alguna cambió)", flush=True)
        for prueba in aparte:
            print(f">> {prueba[0]} (aparte: usa los datos del proyecto)...", flush=True)
            foto = foto_datos()
            try:
                fila = una(prueba)
            finally:
                restaurados = restaurar(foto)
            anotar(fila, restaurados)
        filas += [hechas[s[0]] for s in elegidas]  # en el orden de la lista, no en el que terminaron

    print()
    print("=" * 78)
    ancho = max(len(f[0]) for f in filas) if filas else 10
    for nombre, estado, segundos, nota, _, _ in filas:
        marca = {"OK": "OK   ", "FALLA": "FALLA", "SALTEADA": "  -  "}[estado]
        print(f" {marca}  {nombre:<{ancho}}  {segundos:5.0f} s  {nota}")
    print("=" * 78)
    fallas = [f for f in filas if f[1] == "FALLA"]
    for nombre, _, _, _, log, salida in fallas:
        print()
        print(f"--- {nombre}: últimas líneas (todo en {log})")
        for linea in salida.strip().splitlines()[-25:]:
            print("   " + linea)
    print()
    bien = sum(f[1] == "OK" for f in filas)
    print(f">> {bien} bien, {len(fallas)} con fallas, {sum(f[1] == 'SALTEADA' for f in filas)} salteadas. "
          f"Tardó {(time.time() - comienzo) / 60:.1f} min. Registros completos en {carpeta}")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
