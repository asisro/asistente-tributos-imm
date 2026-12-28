#!/usr/bin/env python3
"""
Agrega a "Mi gestión de facturas" las cuentas de una planilla: de Contribución Inmobiliaria
(por defecto), de Tributos Domiciliarios (anteponiendo "tributos") o de Adicional Mercantil
(anteponiendo "mercantil"; en el sitio se agrega como Tributos domiciliarios) o de Saneamiento
(anteponiendo "saneamiento"; en el sitio, "Tarifa de saneamiento").

Instalación (una sola vez, además de lo que pide descargar_facturas_migf.py):
    pip install openpyxl

Uso (en este orden):
    python agregar_cuentas_migf.py revisar               # sin navegador: muestra qué se cargaría
    python agregar_cuentas_migf.py explorar              # abre el formulario y lo captura, SIN guardar
    python agregar_cuentas_migf.py cargar 1              # carga de prueba: una sola cuenta
    python agregar_cuentas_migf.py cargar todas          # carga todas las pendientes
    python agregar_cuentas_migf.py tributos revisar      # lo mismo, para Tributos Domiciliarios

Si una fila no se puede cargar, se anota la causa y se sigue con la siguiente.
Se lee la primera hoja de la planilla (la más reciente), solo la grilla de arriba: lo que
está bajo "NO PAGAR o PAGAN LOS ..." no se carga. La unidad sale del final de la
columna DIRECCIÓN. El resultado de cada fila queda en resultados/; lo ya agregado no se repite.
"""
import csv
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import openpyxl

from descargar_facturas_migf import (
    BASE, START_URL, completar_credenciales, detener_pedido, ejecutar, esperar_login_completo,
    ir_a, lanzar_navegador, leer_clasificacion, listar_cuentas, normalizar, sync_playwright, volcar_pantalla,
)

RESULTADOS = BASE / "resultados"
# Cada tipo de cuenta tiene su planilla, su opción en el desplegable "Tipo de cuenta" del sitio y sus
# propios archivos de resultados (lo agregado de un tipo no se mezcla con el otro).
# "nombre" = opción del desplegable del sitio (y "Tipo de cuenta" en Mis cuentas); "titulo" = cómo se muestra;
# "variable" = variable de entorno con la que la ventana pasa la planilla elegida.
TIPOS = {
    "contribucion": {
        "nombre": "Contribución inmobiliaria",
        "titulo": "Contribución inmobiliaria",
        "variable": "MIGF_PLANILLA",
        "planilla": Path(os.environ.get("MIGF_PLANILLA") or BASE / "Planillas" / "Copia de Contribución.xlsx"),
        "vista_previa": RESULTADOS / "vista_previa.csv",
        "registro": RESULTADOS / "cuentas_agregadas.csv",
        "verificacion": RESULTADOS / "verificacion.csv",
        "unidad_obligatoria": True,
    },
    "tributos": {
        "nombre": "Tributos domiciliarios",
        "titulo": "Tributos domiciliarios",
        "variable": "MIGF_PLANILLA_TRIBUTOS",
        "planilla": Path(os.environ.get("MIGF_PLANILLA_TRIBUTOS")
                         or BASE / "Planillas" / "Tributos domiciliarios.xlsx"),
        "vista_previa": RESULTADOS / "vista_previa_tributos.csv",
        "registro": RESULTADOS / "cuentas_agregadas_tributos.csv",
        "verificacion": RESULTADOS / "verificacion_tributos.csv",
        "unidad_obligatoria": False,  # la cuenta corriente ya identifica la unidad: si no se lee, se avisa y se carga
    },
    # Adicional Mercantil: en el sitio se agrega como "Tributos domiciliarios" (no hay otra opción), pero tiene
    # su propia planilla y sus propios registros para no mezclarse con los Tributos domiciliarios.
    "mercantil": {
        "nombre": "Tributos domiciliarios",
        "titulo": "Adicional mercantil",
        "variable": "MIGF_PLANILLA_MERCANTIL",
        "planilla": Path(os.environ.get("MIGF_PLANILLA_MERCANTIL")
                         or BASE / "Planillas" / "Adicional Mercantil.xlsx"),
        "vista_previa": RESULTADOS / "vista_previa_mercantil.csv",
        "registro": RESULTADOS / "cuentas_agregadas_mercantil.csv",
        "verificacion": RESULTADOS / "verificacion_mercantil.csv",
        "unidad_obligatoria": False,
    },
    # Saneamiento (2026-12-28): en el desplegable del sitio es "Tarifa de saneamiento". Planilla con el mismo
    # formato que Tributos ("PAGAMOS NOSOTROS" arriba, "NO PAGAR o PAGAN LOS INQUILINOS" abajo).
    "saneamiento": {
        "nombre": "Tarifa de saneamiento",
        "buscar": "saneamiento",  # en Mis cuentas: no se sabe si dice "TARIFA DE SANEAMIENTO" o "SANEAMIENTO"
        "titulo": "Saneamiento",
        "variable": "MIGF_PLANILLA_SANEAMIENTO",
        "planilla": Path(os.environ.get("MIGF_PLANILLA_SANEAMIENTO") or BASE / "Planillas" / "Saneamiento.xlsx"),
        "vista_previa": RESULTADOS / "vista_previa_saneamiento.csv",
        "registro": RESULTADOS / "cuentas_agregadas_saneamiento.csv",
        "verificacion": RESULTADOS / "verificacion_saneamiento.csv",
        "unidad_obligatoria": False,
    },
}


def usar_tipo(clave):
    """Fija el tipo de cuenta con el que trabajan las demás funciones."""
    global TIPO_CLAVE, TIPO, TITULO, PLANILLA, VISTA_PREVIA, REGISTRO, VERIFICACION
    TIPO_CLAVE = clave
    datos = TIPOS[clave]
    TIPO, TITULO, PLANILLA = datos["nombre"], datos["titulo"], datos["planilla"]
    VISTA_PREVIA, REGISTRO, VERIFICACION = datos["vista_previa"], datos["registro"], datos["verificacion"]


usar_tipo("contribucion")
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
        sys.exit(f'>> No se encontró la fila "NO PAGAR o PAGAN LOS ..." en la planilla {PLANILLA.name}: '
                 "no se hace nada.")
    for numero, fila in enumerate(hoja.iter_rows(min_row=2, values_only=True), start=2):
        direccion, padron, cuenta, comentarios = (texto(fila[i]) for i in col.values())
        if numero == corte or (numero > corte) != no_pagar or not (direccion or padron or cuenta):
            continue
        if normalizar(direccion).startswith("pagamos nosotros") and not (padron or cuenta):
            continue  # título de la grilla de arriba (planilla de Tributos)
        unidad, problema = extraer_unidad(direccion)
        motivos = []
        if not cuenta.isdigit():
            motivos.append("cuenta corriente vacía o no numérica")
        if not padron.isdigit():
            motivos.append("padrón vacío o no numérico")
        avisos = []
        if problema:
            (motivos if TIPOS[TIPO_CLAVE]["unidad_obligatoria"] else avisos).append(problema)
        if not motivos and cuenta in vistas:
            motivos.append("cuenta repetida en la planilla")
        vistas.add(cuenta)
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


def ultimo_estado():
    """Estado de cada cuenta según la ÚLTIMA línea del registro (una cuenta puede aparecer varias veces:
    reintentos, o "no figura" cuando la verificación no la encontró en Mis cuentas)."""
    if not REGISTRO.exists():
        return {}
    with REGISTRO.open(encoding="utf-8-sig", newline="") as f:
        return {r["cuenta"]: r["estado"] for r in csv.DictReader(f, delimiter=";") if r["estado"] != "omitida"}


def ya_agregadas():
    return {c for c, estado in ultimo_estado().items() if estado == "agregada"}


def revisar():
    hoja, filas = leer_planilla()
    cargar = [f for f in filas if f["estado"] == "cargar"]
    escribir_csv(VISTA_PREVIA, filas)
    print(f">> {TITULO} · planilla {PLANILLA.name}, hoja '{hoja}': {len(filas)} filas con datos.")
    print(f"   Para cargar: {len(cargar)}   Omitidas: {len(filas) - len(cargar)}")
    print(f"   Para cargar sin unidad: {sum(not f['unidad'] for f in cargar)}")
    print(f"   Para cargar con 'no administramos/no pagar': {sum('OJO' in f['nota'] for f in cargar)}")
    print(f">> Detalle fila por fila en {VISTA_PREVIA} (se abre con Excel).")


def campo(page, etiqueta):
    """Campo de texto VISIBLE por su etiqueta; si no está asociada, el primer input que la sigue.
    Solo visibles: el formulario puede tener campos ocultos de otro tipo de cuenta con la misma etiqueta."""
    patron = re.compile(rf"^\s*{etiqueta}\s*[:*]?\s*$", re.I)
    marca = page.get_by_text(patron).filter(visible=True).first
    siguiente = marca.locator(
        "xpath=following::input[not(@type='hidden') and not(@type='submit') and not(@type='button')][1]"
    )
    return page.get_by_label(patron).or_(siguiente).filter(visible=True).first


def hay_campo(page, etiqueta):
    patron = re.compile(rf"^\s*{etiqueta}\s*[:*]?\s*$", re.I)
    return page.get_by_text(patron).filter(visible=True).count() > 0


def abrir_formulario(page):
    """Mis cuentas -> Agregar cuenta -> el tipo elegido (Contribución inmobiliaria o Tributos domiciliarios)."""
    ir_a(page, START_URL)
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
    # Solo si el formulario de este tipo tiene el campo Unidad (no se sabe si el de Tributos lo trae)
    if f["unidad"] and hay_campo(page, "Unidad"):
        campo(page, "Unidad").fill(f["unidad"])
    page.get_by_role("button", name="Guardar").click()

    errores = page.locator(".ui-messages-error, .ui-message-error, .ui-growl-message, .alert-danger")
    exito = page.get_by_text("Cuenta registrada con éxito")
    # La confirmación muestra "Datos de la cuenta" con la cuenta corriente recién cargada: se exige verla,
    # para no tomar como éxito un cartel que haya quedado de una cuenta anterior.
    cuenta_confirmada = page.get_by_text(re.compile(rf"^\s*0*{re.escape(f['cuenta'].lstrip('0'))}\s*$"))
    confirmacion = page.locator(".ui-confirm-dialog:visible .ui-confirm-dialog-message")
    for _ in range(60):  # hasta ~30 s
        page.wait_for_timeout(500)
        if exito.first.is_visible() and cuenta_confirmada.filter(visible=True).count():
            return "agregada", ""
        if confirmacion.count():  # nunca se confirma: lo decide una persona
            pregunta = " ".join(confirmacion.first.inner_text().split())
            return "rechazada", f"el sitio pide confirmación (no se confirmó): {pregunta}"
        if errores.first.is_visible():
            error = " ".join(errores.first.inner_text().split())
            if "ya está registrada" in error.lower():  # ya figura en Mis cuentas: no hay nada que hacer
                return "agregada", f"ya estaba registrada ({error})"
            return "rechazada", error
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


def sin_ceros(cuenta):
    return cuenta.strip().lstrip("0") or "0"


def de_otro_tributo():
    """Cuentas (sin ceros) que en el sitio son del mismo tipo pero de otro tributo: Tributos domiciliarios y
    Adicional mercantil comparten el tipo "Tributos domiciliarios". Son las de la planilla del otro tributo y
    las que el descargador o el verificador de pagos ya clasificaron como del otro por su última factura."""
    nombres = ("TIPO_CLAVE", "TIPO", "TITULO", "PLANILLA", "VISTA_PREVIA", "REGISTRO", "VERIFICACION")
    estado = {n: globals()[n] for n in nombres}  # se restaura tal cual (rutas cambiadas incluidas)
    clave_actual = TIPO_CLAVE
    otras = set()
    for clave, datos in TIPOS.items():
        if clave == clave_actual or datos["nombre"] != TIPO:
            continue
        try:
            usar_tipo(clave)
            otras |= {sin_ceros(f["cuenta"]) for f in leer_planilla()[1] if f["cuenta"]}
        except (SystemExit, Exception) as e:  # sin esa planilla: solo se usa la clasificación
            print(f"   (no se pudo leer la planilla de {datos['titulo']}: {e})")
        finally:
            globals().update(estado)
    if clave_actual in ("tributos", "mercantil"):
        otras |= {sin_ceros(c) for c, clase in leer_clasificacion().items() if clase != clave_actual}
    return otras


def verificar(page):
    """Recorre TODAS las páginas de Mis cuentas y controla que cada cuenta a cargar de la planilla
    (grilla de arriba) figure ahí con el tipo correcto. Solo lee: no agrega ni quita nada.
    Las que el registro daba por agregadas y no aparecen se anotan "no figura", así "Cargar" las
    vuelve a intentar; las que están en el sitio y el registro no tenía se anotan "agregada"."""
    filas = [f for f in leer_planilla()[1] if f["estado"] == "cargar"]
    print(f">> {len(filas)} cuentas de la planilla a controlar ({TITULO}). Se recorre Mis cuentas página por página…")

    def avisar(pagina, cantidad):
        if pagina % 5 == 0:
            print(f"   … página {pagina} ({cantidad} cuentas leídas)")
        return detener_pedido()

    sitio = listar_cuentas(page, avisar)
    if detener_pedido():
        print(">> Detenido a pedido antes de terminar de leer Mis cuentas: no se anotó nada.")
        return
    print(f">> Mis cuentas: {len(sitio)} cuentas en {max((p for p, _, _ in sitio), default=0)} páginas.")
    tipo_buscado = normalizar(TIPOS[TIPO_CLAVE].get("buscar", TIPO))
    todas = {sin_ceros(c): t for _, c, t in sitio}
    del_tipo = {c for c, t in todas.items() if tipo_buscado in normalizar(t)}
    estados = ultimo_estado()

    detalle, no_figuran = [], []
    for f in filas:
        clave, registro = sin_ceros(f["cuenta"]), estados.get(f["cuenta"], "")
        if clave in del_tipo:
            resultado = "está"
        elif clave in todas:
            resultado = f"está pero como {todas[clave]}"
        else:
            resultado = "falta"
            if registro == "agregada":
                no_figuran.append(f)
        detalle.append({"fila": f["fila"], "direccion": f["direccion"], "padron": f["padron"], "cuenta": f["cuenta"],
                        "registro": registro or "(nunca se intentó)", "resultado": resultado})
    en_planilla = {sin_ceros(f["cuenta"]) for f in filas}
    de_otro = de_otro_tributo()
    sobrantes = sorted(c for c in del_tipo if c not in en_planilla and c not in de_otro)
    if del_tipo & de_otro - en_planilla:
        print(f">> No se cuentan {len(del_tipo & de_otro - en_planilla)} cuentas de Mis cuentas que son de otro tributo "
              "con el mismo tipo en el sitio (Tributos domiciliarios / Adicional mercantil).")
    for c in sobrantes:
        detalle.append({"fila": "", "direccion": "", "padron": "", "cuenta": c, "registro": "",
                        "resultado": "en Mis cuentas pero no en la grilla de arriba de la planilla"})
    escribir_csv(VERIFICACION, detalle)

    hoy = datetime.now().strftime("%d/%m/%Y")
    if no_figuran:
        escribir_csv(REGISTRO, [{**f, "estado": "no figura",
                                 "nota": f"verificación {hoy}: no aparece en Mis cuentas; Cargar la vuelve a intentar"}
                                for f in no_figuran], modo="a")
    # Las que ya están en el sitio pero este registro no las tiene (p. ej. se cargaron desde otra PC o con otra
    # versión del programa) se anotan "agregada", así esta PC no las cuenta como pendientes ni las vuelve a cargar.
    encontradas = [f for f in filas
                   if sin_ceros(f["cuenta"]) in del_tipo and estados.get(f["cuenta"]) != "agregada"]
    if encontradas:
        escribir_csv(REGISTRO, [{**f, "estado": "agregada", "nota": f"verificación {hoy}: ya figura en Mis cuentas"}
                                for f in encontradas], modo="a")
    faltan = [d for d in detalle if d["resultado"] == "falta"]
    otro_tipo = [d for d in detalle if d["resultado"].startswith("está pero")]
    print()
    print(f">> Están en Mis cuentas: {sum(d['resultado'] == 'está' for d in detalle)} de {len(filas)}")
    print(f">> Faltan: {len(faltan)}" + (f" (de ellas, {len(no_figuran)} figuraban como agregadas en el registro: "
                                          "quedan pendientes y \"Cargar\" las vuelve a intentar)" if no_figuran else ""))
    for d in faltan[:40]:
        print(f"   - fila {d['fila']}: cuenta {d['cuenta']} · {d['direccion']} · registro: {d['registro']}")
    if len(faltan) > 40:
        print(f"   … y {len(faltan) - 40} más (ver el detalle).")
    if otro_tipo:
        print(f"!! Con otro tipo de cuenta en el sitio: {len(otro_tipo)}: "
              + ", ".join(f"{d['cuenta']} ({d['resultado'][15:]})" for d in otro_tipo[:20]))
    if sobrantes:
        print(f">> En Mis cuentas como {TIPO} pero no en la grilla de arriba de la planilla: {len(sobrantes)}: "
              + ", ".join(sobrantes[:30]) + (" …" if len(sobrantes) > 30 else ""))
    if encontradas:
        print(f">> {len(encontradas)} cuentas que ya están en Mis cuentas se anotaron como agregadas en el registro "
              "de esta PC (ya no figuran como pendientes).")
    print(f">> Detalle en {VERIFICACION} (se abre con Excel). No se modificó nada en el sitio.")


AYUDA = """agregar_cuentas_migf.py: carga en "Mi gestión de facturas" las cuentas de la planilla
(solo la grilla de arriba, "PAGAMOS NOSOTROS", de la primera hoja).

Tipo de cuenta (opcional, va primero):
  contribucion    Contribución inmobiliaria (si no se indica). Planilla: Planillas/Copia de Contribución.xlsx
  tributos        Tributos domiciliarios. Planilla: Planillas/Tributos domiciliarios.xlsx
  mercantil       Adicional mercantil (en el sitio se agrega como "Tributos domiciliarios").
                  Planilla: Planillas/Adicional Mercantil.xlsx
  saneamiento     Saneamiento (en el sitio, "Tarifa de saneamiento"). Planilla: Planillas/Saneamiento.xlsx

Opciones:
  revisar         Sin abrir el navegador: muestra qué se cargaría y qué se omite (vista previa).
  explorar        Abre el formulario "Agregar cuenta" y lo captura en exploracion/. No guarda nada.
  cargar N        Carga las primeras N cuentas pendientes (por ejemplo "cargar 1" como prueba).
  cargar todas    Carga todas las cuentas pendientes.
  verificar       Recorre Mis cuentas y controla que las cuentas de la planilla estén ahí con ese
                  tipo. Solo lee. Las que el registro daba por agregadas y no están quedan
                  pendientes para volver a cargarlas. Detalle en resultados/verificacion[_tributos|_mercantil|_saneamiento].csv.
  ayuda           Muestra este mensaje.

Si una fila falla, se anota la causa y se sigue con la siguiente. Lo ya agregado no se repite.
Resultados en resultados/cuentas_agregadas.csv (Contribución),
resultados/cuentas_agregadas_tributos.csv (Tributos domiciliarios),
resultados/cuentas_agregadas_mercantil.csv (Adicional mercantil) y
resultados/cuentas_agregadas_saneamiento.csv (Saneamiento).

Ejemplos:
  python agregar_cuentas_migf.py revisar
  python agregar_cuentas_migf.py cargar 1
  python agregar_cuentas_migf.py tributos revisar
  python agregar_cuentas_migf.py tributos cargar todas
  python agregar_cuentas_migf.py tributos verificar
  python agregar_cuentas_migf.py mercantil cargar todas
  python agregar_cuentas_migf.py saneamiento revisar
"""


def main():
    args = sys.argv[1:]
    if args[:1] in (["ayuda"], ["--ayuda"], ["-h"], ["--help"], ["help"]):
        print(AYUDA)
        return
    if args[:1] and args[0] in TIPOS:
        usar_tipo(args.pop(0))
    print(f">> Tipo de cuenta: {TITULO}" + (f" (en el sitio: {TIPO})" if TITULO != TIPO else ""))
    limite = None
    if len(args) == 2 and args[0] == "cargar" and (args[1] == "todas" or args[1].isdigit()):
        limite = None if args[1] == "todas" else int(args[1])
    elif args not in (["revisar"], ["explorar"], ["verificar"]):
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
        ir_a(page, START_URL)
        completar_credenciales(page)
        esperar_login_completo(page)
        if args[0] == "explorar":
            try:
                abrir_formulario(page)
            finally:
                volcar_pantalla(page, f"agregar_cuenta_{TIPO_CLAVE}")
            print(">> Formulario capturado en exploracion/. No se guardó nada.")
        elif args[0] == "verificar":
            verificar(page)
        else:
            cargar(page, pendientes)
        ctx.close()


if __name__ == "__main__":
    ejecutar(main)
