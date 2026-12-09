#!/usr/bin/env python3
"""
Agrega a "Mi gestión de facturas" las cuentas de Contribución Inmobiliaria de una planilla.

Instalación (una sola vez, además de lo que pide descargar_facturas_migf.py):
    pip install openpyxl

Uso (en este orden):
    python agregar_cuentas_migf.py revisar      # sin navegador: muestra qué se cargaría
    python agregar_cuentas_migf.py explorar     # abre el formulario y lo captura, SIN guardar
    python agregar_cuentas_migf.py cargar 1     # carga de prueba: una sola cuenta
    python agregar_cuentas_migf.py cargar todas # carga todas las pendientes

Si una fila no se puede cargar, se anota la causa y se sigue con la siguiente.
Se lee la primera hoja de la planilla (la cuota más reciente), solo la grilla de arriba: lo que
está bajo "NO PAGAR o PAGAN LOS PROP." no se carga. La unidad sale del final de la
columna DIRECCIÓN. El resultado de cada fila queda en resultados/; lo ya agregado no se repite.
"""
import csv
import os
import re
import sys
from pathlib import Path

import openpyxl

from descargar_facturas_migf import (
    BASE, START_URL, completar_credenciales, detener_pedido, ejecutar, esperar_login_completo,
    lanzar_navegador, normalizar, sync_playwright, volcar_pantalla,
)

PLANILLA = Path(os.environ.get("MIGF_PLANILLA") or BASE / "Planillas" / "Copia de Contribución.xlsx")
RESULTADOS = BASE / "resultados"
VISTA_PREVIA = RESULTADOS / "vista_previa.csv"
REGISTRO = RESULTADOS / "cuentas_agregadas.csv"
TIPO = "Contribución inmobiliaria"
MAX_SIN_RESPUESTA = 10  # errores seguidos que indican que el sitio o el programa fallan

UNIDAD = re.compile(
    r"\b(?:ap|apto|apartamento|unidad|local|loc|garaje|garage|cochera)\b\.?\s*(?:n[°º]\s*)?"
    r"((?:EP\s*)?[A-Z]?\d+(?:\s?[A-Z]\b)?)"
    r"(?:\s+(?:SS|block\s+\w+))?$",
    re.I,
)
INDICA_UNIDAD = re.compile(r"\b(ap|apto|unidad|local|loc|garaje|garage|cochera|piso)\b", re.I)


def texto(valor):
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    return "" if valor is None else str(valor).strip()


def extraer_unidad(direccion):
    """Devuelve (unidad, problema). Sin indicación de unidad en la dirección, queda vacía."""
    limpia = " ".join(re.sub(r"\([^)]*\)", "", direccion).split())
    if "+" in limpia:
        return "", "la dirección menciona más de una unidad"
    hallada = UNIDAD.search(limpia)
    if hallada:
        return hallada.group(1).replace(" ", "").upper(), ""
    if INDICA_UNIDAD.search(limpia):
        return "", "no se pudo leer la unidad"
    return "", ""


def leer_planilla(no_pagar=False):
    """Una entrada por fila con datos. estado: 'cargar' u 'omitir' (con el motivo en 'nota').
    Lee la grilla principal o, con no_pagar=True, la de "NO PAGAR o PAGAN LOS PROP."."""
    hoja = openpyxl.load_workbook(PLANILLA, data_only=True).worksheets[0]
    encabezados = [normalizar(texto(c.value)) for c in hoja[1]]
    col = {n: encabezados.index(n) for n in ("direccion", "padron", "cuenta corriente", "comentarios")}
    filas, vistas = [], set()
    corte = next((n for n, fila in enumerate(hoja.iter_rows(values_only=True), start=1)
                  if normalizar(texto(fila[col["direccion"]])).startswith("no pagar o pagan")), None)
    if corte is None:
        sys.exit('>> No se encontró la fila "NO PAGAR o PAGAN LOS PROP." en la planilla: no se hace nada.')
    for numero, fila in enumerate(hoja.iter_rows(min_row=2, values_only=True), start=2):
        direccion, padron, cuenta, comentarios = (texto(fila[i]) for i in col.values())
        if numero == corte or (numero > corte) != no_pagar or not (direccion or padron or cuenta):
            continue
        unidad, problema = extraer_unidad(direccion)
        motivos = []
        if not cuenta.isdigit():
            motivos.append("cuenta corriente vacía o no numérica")
        if not padron.isdigit():
            motivos.append("padrón vacío o no numérico")
        if problema:
            motivos.append(problema)
        if not motivos and cuenta in vistas:
            motivos.append("cuenta repetida en la planilla")
        vistas.add(cuenta)
        avisos = []
        if re.search(r"no administr|no pagar", f"{comentarios} {direccion}", re.I):
            avisos.append("OJO: dice 'no administramos' o 'no pagar'")
        if unidad and not unidad.isdigit():
            avisos.append("unidad con letras")
        if not unidad and not problema:
            avisos.append("sin unidad")
        filas.append({
            "fila": numero, "direccion": direccion, "padron": padron, "cuenta": cuenta,
            "unidad": unidad, "estado": "omitir" if motivos else "cargar",
            "nota": "; ".join(motivos + avisos),
        })
    return hoja.title, filas


def escribir_csv(ruta, filas, modo="w"):
    RESULTADOS.mkdir(exist_ok=True)
    nuevo = modo == "w" or not ruta.exists()
    with ruta.open(modo, newline="", encoding="utf-8-sig" if nuevo else "utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]), delimiter=";")
        if nuevo:
            w.writeheader()
        w.writerows(filas)


def ya_agregadas():
    if not REGISTRO.exists():
        return set()
    with REGISTRO.open(encoding="utf-8-sig", newline="") as f:
        return {r["cuenta"] for r in csv.DictReader(f, delimiter=";") if r["estado"] == "agregada"}


def revisar():
    hoja, filas = leer_planilla()
    cargar = [f for f in filas if f["estado"] == "cargar"]
    escribir_csv(VISTA_PREVIA, filas)
    print(f">> Hoja '{hoja}': {len(filas)} filas con datos.")
    print(f"   Para cargar: {len(cargar)}   Omitidas: {len(filas) - len(cargar)}")
    print(f"   Para cargar sin unidad: {sum(not f['unidad'] for f in cargar)}")
    print(f"   Para cargar con 'no administramos/no pagar': {sum('OJO' in f['nota'] for f in cargar)}")
    print(f">> Detalle fila por fila en {VISTA_PREVIA} (se abre con Excel).")


def campo(page, etiqueta):
    """Campo de texto por su etiqueta; si no está asociada, el primer input que la sigue."""
    patron = re.compile(rf"^\s*{etiqueta}\s*[:*]?\s*$", re.I)
    marca = page.get_by_text(patron).first
    siguiente = marca.locator(
        "xpath=following::input[not(@type='hidden') and not(@type='submit') and not(@type='button')][1]"
    )
    return page.get_by_label(patron).or_(siguiente).first


def abrir_formulario(page):
    """Mis cuentas -> Agregar cuenta -> tipo Contribución inmobiliaria."""
    page.goto(START_URL)
    page.get_by_role("button", name="Agregar cuenta").click()
    lista = page.locator("select").filter(has=page.locator("option", has_text=TIPO))
    lista.select_option(label=TIPO)
    page.wait_for_timeout(1000)
    campo(page, "Cuenta corriente").wait_for()
    page.wait_for_load_state("networkidle")


def agregar(page, f):
    """Completa y guarda una cuenta. Devuelve (estado, detalle)."""
    abrir_formulario(page)
    campo(page, "Cuenta corriente").fill(f["cuenta"])
    campo(page, "Padr[oó]n").fill(f["padron"])
    if f["unidad"]:
        campo(page, "Unidad").fill(f["unidad"])
    page.get_by_role("button", name="Guardar").click()

    errores = page.locator(".ui-messages-error, .ui-message-error, .ui-growl-message, .alert-danger")
    exito = page.get_by_text("Cuenta registrada con éxito")
    confirmacion = page.locator(".ui-confirm-dialog:visible .ui-confirm-dialog-message")
    for _ in range(60):  # hasta ~30 s
        page.wait_for_timeout(500)
        if exito.first.is_visible():
            return "agregada", ""
        if confirmacion.count():  # nunca se confirma: lo decide una persona
            pregunta = " ".join(confirmacion.first.inner_text().split())
            return "rechazada", f"el sitio pide confirmación (no se confirmó): {pregunta}"
        if errores.first.is_visible():
            return "rechazada", " ".join(errores.first.inner_text().split())
    volcar_pantalla(page, f"alta_sin_confirmar_fila{f['fila']}")
    return "revisar", "el sitio no confirmó ni rechazó; hay captura en exploracion/"


def sesion_perdida(page):
    return page.is_closed() or "iduruguay" in page.url


def anotar_omitidas(filas):
    """Deja en el registro, una sola vez, las filas que no se pueden cargar por sus datos."""
    anotadas = set()
    if REGISTRO.exists():
        with REGISTRO.open(encoding="utf-8-sig", newline="") as f:
            anotadas = {(r["fila"], r["cuenta"], r["nota"])
                        for r in csv.DictReader(f, delimiter=";") if r["estado"] == "omitida"}
    nuevas = [{**f, "estado": "omitida"} for f in filas
              if f["estado"] == "omitir" and (str(f["fila"]), f["cuenta"], f["nota"]) not in anotadas]
    if nuevas:
        escribir_csv(REGISTRO, nuevas, modo="a")
        print(f">> {len(nuevas)} filas con datos incompletos o dudosos anotadas como 'omitida'.")


def ya_intentadas():
    if not REGISTRO.exists():
        return set()
    with REGISTRO.open(encoding="utf-8-sig", newline="") as f:
        return {r["cuenta"] for r in csv.DictReader(f, delimiter=";") if r["estado"] != "omitida"}


def cargar(page, pendientes):
    sin_respuesta = 0
    for i, f in enumerate(pendientes, start=1):
        if detener_pedido():
            print(">> Detenido a pedido. Se termina aquí.")
            break
        print(f"\n== {i}/{len(pendientes)} fila {f['fila']}: {f['direccion']} "
              f"(cuenta {f['cuenta']}, padrón {f['padron']}, unidad {f['unidad'] or '-'})")
        try:
            estado, detalle = agregar(page, f)
        except Exception as e:
            estado, detalle = "error", str(e).splitlines()[0]
            if not sesion_perdida(page):
                volcar_pantalla(page, f"alta_error_fila{f['fila']}")
        if estado != "agregada" and sesion_perdida(page):
            print("\n>> Se cerró la ventana o venció la sesión: se detiene. Vuelva a ejecutar.")
            break
        if i == 1:
            volcar_pantalla(page, f"alta_primera_fila{f['fila']}")
        print(f"   {estado.upper()} {detalle}")
        escribir_csv(REGISTRO, [{**f, "estado": estado, "nota": detalle}], modo="a")
        sin_respuesta = sin_respuesta + 1 if estado in ("error", "revisar") else 0
        if sin_respuesta >= MAX_SIN_RESPUESTA:
            print(f"\n>> {sin_respuesta} errores seguidos sin respuesta del sitio: se detiene.")
            break
    print(f"\n>> Registro en {REGISTRO}.")


AYUDA = """agregar_cuentas_migf.py: carga en "Mi gestión de facturas" las cuentas de Contribución Inmobiliaria
de la planilla (solo la grilla de arriba de la primera hoja).

Opciones:
  revisar         Sin abrir el navegador: muestra qué se cargaría y qué se omite (vista_previa.csv).
  explorar        Abre el formulario "Agregar cuenta" y lo captura en exploracion/. No guarda nada.
  cargar N        Carga las primeras N cuentas pendientes (por ejemplo "cargar 1" como prueba).
  cargar todas    Carga todas las cuentas pendientes.
  ayuda           Muestra este mensaje.

Si una fila falla, se anota la causa y se sigue con la siguiente. Lo ya agregado no se repite.
Resultados en resultados/cuentas_agregadas.csv.

Ejemplos:
  python agregar_cuentas_migf.py revisar
  python agregar_cuentas_migf.py cargar 1
  python agregar_cuentas_migf.py cargar todas
"""


def main():
    args = sys.argv[1:]
    if args[:1] in (["ayuda"], ["--ayuda"], ["-h"], ["--help"], ["help"]):
        print(AYUDA)
        return
    limite = None
    if len(args) == 2 and args[0] == "cargar" and (args[1] == "todas" or args[1].isdigit()):
        limite = None if args[1] == "todas" else int(args[1])
    elif args not in (["revisar"], ["explorar"]):
        sys.exit(AYUDA)

    if args[0] == "revisar":
        revisar()
        return

    pendientes = []
    if args[0] == "cargar":
        filas = leer_planilla()[1]
        anotar_omitidas(filas)
        hechas, intentadas = ya_agregadas(), ya_intentadas()
        pendientes = [f for f in filas if f["estado"] == "cargar" and f["cuenta"] not in hechas]
        pendientes.sort(key=lambda f: f["cuenta"] in intentadas)  # reintentos al final
        pendientes = pendientes[:limite]
        if not pendientes:
            print(">> No hay cuentas pendientes de cargar.")
            return

    with sync_playwright() as p:
        ctx = lanzar_navegador(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.on("dialog", lambda d: d.dismiss())
        page.goto(START_URL)
        completar_credenciales(page)
        esperar_login_completo(page)
        if args[0] == "explorar":
            try:
                abrir_formulario(page)
            finally:
                volcar_pantalla(page, "agregar_cuenta")
            print(">> Formulario capturado en exploracion/. No se guardó nada.")
        else:
            cargar(page, pendientes)
        ctx.close()


if __name__ == "__main__":
    ejecutar(main)
