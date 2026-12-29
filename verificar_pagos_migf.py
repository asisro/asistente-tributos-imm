#!/usr/bin/env python3
"""
Verificador de pagos: para cada cuenta de una planilla, mira en "Mi gestión de facturas" el estado de la
ÚLTIMA factura (la primera fila del histórico) y lo anota en una columna "Pago" al final de la tabla.

    python verificar_pagos_migf.py contribucion "C:\\ruta\\planilla.xlsx"
    python verificar_pagos_migf.py tributos "C:\\ruta\\planilla.xlsx"
    python verificar_pagos_migf.py mercantil "C:\\ruta\\planilla.xlsx"   (Adicional mercantil: en el sitio
                                                                       figuran como Tributos domiciliarios)

- Se lee la primera hoja; la fila de encabezados es la que tiene "CUENTA CORRIENTE". Si hay una fila
  "NO PAGAR o PAGAN LOS ..." solo se revisa la grilla de arriba.
- En el sitio se recorren las páginas de Mis cuentas y solo se abren las cuentas del tipo elegido que están
  en la planilla (se corta al encontrarlas todas).
- Resultado: "Pago en fecha 02/12/2026", "Pago con atraso 21/10/2026", u otro estado tal como lo muestra el
  sitio (p. ej. "A vencer (vence 22/12/2026)"); "No está en Mis cuentas" si no figura.
- Tributos domiciliarios y Adicional mercantil (mismo tipo en el sitio): se mira además la última factura
  ("TASA GENERAL" / "ADICIONAL MERCANTIL") y, si la cuenta es del otro tributo, se agrega "OJO: ...".
- La planilla original NO se modifica: se guarda una copia "<nombre> - pagos AAAA-MM-DD HHMM.xlsx" en la
  misma carpeta.

Solo lectura en el sitio: entra a "Gestionar cuenta" y "Ver histórico de facturas"; nunca toca "Pagar factura".
"""
import json
import re
import sys
from copy import copy
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill

import descargar_facturas_migf as d
from agregar_cuentas_migf import TIPOS, texto
from descargar_facturas_migf import (
    START_URL, TITULO_CLASE, abrir_cuenta, abrir_historico, anotar_clasificacion, clase_factura, enlace_factura,
    leer_clasificacion, obtener_pdf, cambiar_pagina, cerrar_otras_pestanas, completar_credenciales,
    detener_pedido, ejecutar, esperar_login_completo, fila_de_cuenta, filas_cuentas, ir_a, ir_a_pagina,
    lanzar_navegador, navegador_cerrado, normalizar, pagina_actual, paginador, sync_playwright, volver_a_cuentas,
)

COLUMNA = "Pago"
MARCA = "Columna agregada por el verificador de pagos del asistente."  # comentario del encabezado
NO_FIGURA = "No está en Mis cuentas"
SIN_REVISAR = "Sin revisar (se detuvo antes)"
COLORES = {"en fecha": "C6EFCE", "atraso": "FFEB9C", "otro": "FFC7CE"}
# Tributos domiciliarios y Adicional mercantil son del mismo tipo en el sitio: se controla con la última
# factura (concepto "TASA GENERAL" o "ADICIONAL MERCANTIL") que la cuenta sea del tributo elegido.
CONTROLAR_CLASE = {"tributos", "mercantil"}

# Lee la primera fila del histórico: valores visibles por encabezado (sin el título oculto de cada celda;
# la fecha de pago es un botón, su texto está en "value").
LEER_PRIMERA_FILA = """() => {
  const cuerpo = document.querySelector("[id$='id_factura_cuenta_data']");
  if (!cuerpo) return null;
  const tabla = cuerpo.closest('table');
  const titulos = [...tabla.querySelectorAll('thead th')].map(th => th.innerText.replace(/\\s+/g, ' ').trim());
  const fila = cuerpo.querySelector(':scope > tr');
  if (!fila || fila.classList.contains('ui-datatable-empty-message')) return {titulos, valores: []};
  const valores = [...fila.querySelectorAll(':scope > td')].map(td => {
    const c = td.cloneNode(true);
    c.querySelectorAll('.ui-column-title, .ui-dialog, button').forEach(e => e.remove());
    const botones = [...c.querySelectorAll('input:not([type=hidden])')].map(i => i.value).join(' ');
    return (c.textContent.replace(/\\s+/g, ' ').trim() + ' ' + botones).trim();
  });
  return {titulos, valores};
}"""


def sin_ceros(cuenta):
    return cuenta.lstrip("0") or "0"


def leer_planilla(ruta):
    """Devuelve (libro, hoja, fila_encabezados, {fila_excel: cuenta}) de la primera hoja."""
    ruta = Path(ruta)
    libro = openpyxl.load_workbook(ruta, keep_vba=ruta.suffix.lower() == ".xlsm")
    valores = openpyxl.load_workbook(ruta, data_only=True).worksheets[0]  # valores (no fórmulas)
    filas = [list(f) for f in valores.iter_rows(min_row=1, max_row=valores.max_row, values_only=True)]
    hoja = libro.worksheets[0]
    encabezado = next((n for n, f in enumerate(filas[:10], start=1)
                       if "cuenta corriente" in [normalizar(texto(v)) for v in f]), None)
    if encabezado is None:
        sys.exit(f'!! No se encontró la columna "CUENTA CORRIENTE" en la primera hoja de {ruta.name}.')
    col = [normalizar(texto(v)) for v in filas[encabezado - 1]].index("cuenta corriente")
    cuentas = {}
    for n, f in enumerate(filas[encabezado:], start=encabezado + 1):
        if any(normalizar(texto(v)).startswith("no pagar o pagan") for v in f):
            break  # grilla de abajo: no se revisa
        cuenta = texto(f[col]) if col < len(f) else ""
        if cuenta.isdigit():
            cuentas[n] = cuenta
    return libro, hoja, encabezado, cuentas


def columna_pago(hoja, encabezado):
    """Columna donde escribir: la que agregó una corrida anterior (marcada con un comentario) o una nueva
    a la derecha de la última columna con encabezado (la planilla de Contribución ya tiene otra "PAGO")."""
    ultima = 0
    for celda in hoja[encabezado]:
        if celda.comment and celda.comment.text.startswith(MARCA):
            return celda.column
        if celda.value not in (None, ""):
            ultima = celda.column
    nueva = hoja.cell(row=encabezado, column=ultima + 1, value=COLUMNA)
    if ultima:
        modelo = hoja.cell(row=encabezado, column=ultima)
        for atributo in ("font", "fill", "border", "alignment"):
            setattr(nueva, atributo, copy(getattr(modelo, atributo)))
    nueva.comment = Comment(f"{MARCA} {datetime.now():%d/%m/%Y %H:%M}", "Asistente")
    hoja.column_dimensions[nueva.column_letter].width = 32
    return nueva.column


def describir(fila):
    """Texto de la columna Pago a partir de la primera fila del histórico."""
    if not fila or not fila["valores"]:
        return "Sin facturas en el histórico", "otro"
    datos = {normalizar(t): v for t, v in zip(fila["titulos"], fila["valores"])}
    estado = datos.get("estado", "").strip()
    fecha = re.search(r"\d{2}/\d{2}/\d{4}", datos.get("fecha de pago", ""))
    fecha = fecha.group(0) if fecha else ""
    if normalizar(estado).startswith("pago en fecha"):
        return f"Pago en fecha {fecha}".strip(), "en fecha"
    if normalizar(estado).startswith("pago con atraso"):
        return f"Pago con atraso {fecha}".strip(), "atraso"
    vence = datos.get("vencimiento", "")
    texto_ = estado or "Sin estado"
    if fecha:
        texto_ += f" {fecha}"
    elif vence:
        texto_ += f" (vence {vence})"
    return texto_, "otro"


def clase_de(page, numero):
    """'tributos' / 'mercantil' según la última factura (lo ya averiguado se recuerda), o None."""
    conocida = leer_clasificacion().get(numero)
    if conocida:
        return conocida
    datos = obtener_pdf(page, enlace_factura(page), f"pagos_{numero}")
    clase = clase_factura(datos) if datos else None
    anotar_clasificacion(numero, clase)
    return clase


def estado_cuenta(page, pagina, numero, clave=None):
    cerrar_otras_pestanas(page)
    volver_a_cuentas(page)
    ir_a_pagina(page, pagina)
    abrir_cuenta(page, fila_de_cuenta(page, numero))
    abrir_historico(page)
    fila = page.evaluate(LEER_PRIMERA_FILA)
    texto_, clase = describir(fila)
    if clave in CONTROLAR_CLASE and fila and fila["valores"]:
        es = clase_de(page, numero)
        if es is None:
            texto_ += " · OJO: no se pudo saber si es Tributos domiciliarios o Adicional mercantil"
        elif es != clave:
            texto_ += f" · OJO: la factura es de {TITULO_CLASE[es]}"
    return texto_, clase


def revisar(page, clave, pedidas):
    """Recorre Mis cuentas y devuelve {cuenta_sin_ceros: (texto, clase)} de las cuentas pedidas del tipo."""
    tipo = normalizar(TIPOS[clave].get("buscar", TIPOS[clave]["nombre"]))
    pendientes = set(pedidas)
    resultados, seguidas = {}, 0
    filas_cuentas(page).first.wait_for(timeout=60000)
    while pendientes:
        pagina = pagina_actual(page)
        cuentas = []
        for fila in filas_cuentas(page).all():
            celdas = [c.strip() for c in fila.locator("td").all_inner_texts()]
            cuentas.append((celdas[0], celdas[1]))
        elegidas = [(n, t) for n, t in cuentas if sin_ceros(n) in pendientes and tipo in normalizar(t)]
        print(f">> Página {pagina}: {len(cuentas)} cuentas, {len(elegidas)} de la planilla "
              f"(faltan {len(pendientes)})")
        for numero, _ in elegidas:
            if detener_pedido():
                print(">> Detenido a pedido. Se guarda lo revisado hasta aquí.")
                return resultados
            try:
                resultados[sin_ceros(numero)] = estado_cuenta(page, pagina, numero, clave)
                seguidas = 0
                print(f"   {numero}: {resultados[sin_ceros(numero)][0]}")
            except Exception as e:  # una cuenta con problemas no frena las demás
                if navegador_cerrado(e):
                    raise
                seguidas += 1
                resultados[sin_ceros(numero)] = (f"Error al revisar: {str(e).splitlines()[0][:80]}", "otro")
                print(f"   !! {numero}: {str(e).splitlines()[0]}")
                if seguidas >= d.MAX_FALLOS_SEGUIDOS:
                    print(f">> {seguidas} errores seguidos: se detiene (¿venció la sesión?).")
                    return resultados
            pendientes.discard(sin_ceros(numero))
        if not pendientes:
            break
        if elegidas:  # se estuvo en otras pantallas: volver a la lista, en la misma página
            volver_a_cuentas(page)
            ir_a_pagina(page, pagina)
        siguiente = paginador(page).locator(".ui-paginator-next:not(.ui-state-disabled)")
        if not siguiente.count():
            for cuenta in pendientes:
                resultados[cuenta] = (NO_FIGURA, "otro")
            break
        cambiar_pagina(page, siguiente)
    return resultados


def guardar(ruta, libro, hoja, encabezado, cuentas, resultados):
    columna = columna_pago(hoja, encabezado)
    conteo = {}
    for fila, cuenta in cuentas.items():
        valor, clase = resultados.get(sin_ceros(cuenta), (SIN_REVISAR, "otro"))
        celda = hoja.cell(row=fila, column=columna, value=valor)
        izquierda = hoja.cell(row=fila, column=columna - 1)
        celda.border, celda.alignment = copy(izquierda.border), copy(izquierda.alignment)
        celda.font = Font(name=izquierda.font.name, size=izquierda.font.size,
                          bold="OJO" in valor, color="9C0006" if "OJO" in valor else None)
        if "OJO" in valor:
            conteo["ojo"] = conteo.get("ojo", 0) + 1
        celda.fill = PatternFill("solid", fgColor=COLORES[clase])
        conteo[clase] = conteo.get(clase, 0) + 1
    ruta = Path(ruta)
    base = re.sub(r" - pagos \d{4}-\d{2}-\d{2} \d{4}$", "", ruta.stem)  # si se eligió una copia anterior
    destino = ruta.with_name(f"{base} - pagos {datetime.now():%Y-%m-%d %H%M}{ruta.suffix}")
    libro.save(destino)
    print()
    print(f">> Pago en fecha: {conteo.get('en fecha', 0)}   Pago con atraso: {conteo.get('atraso', 0)}   "
          f"Otros (a vencer, no figura, error, sin revisar): {conteo.get('otro', 0)}")
    if conteo.get("ojo"):
        print(f"!! {conteo['ojo']} cuentas con \"OJO\": su última factura es de otro tributo (ver la columna).")
    print(f">> Planilla con la columna \"{COLUMNA}\": {destino}")
    print("@@PAGOS " + json.dumps({"ruta": str(destino)}, ensure_ascii=False))


AYUDA = __doc__


def main():
    args = sys.argv[1:]
    if len(args) != 2 or args[0] not in TIPOS:
        sys.exit(AYUDA)
    clave, ruta = args
    if not Path(ruta).exists():
        sys.exit(f"!! No existe la planilla {ruta}")
    libro, hoja, encabezado, cuentas = leer_planilla(ruta)
    pedidas = {sin_ceros(c) for c in cuentas.values()}
    print(f">> Planilla {Path(ruta).name}, hoja \"{hoja.title}\": {len(cuentas)} filas con cuenta corriente "
          f"({len(pedidas)} cuentas distintas) de {TIPOS[clave]['titulo']}.")
    if not cuentas:
        sys.exit("!! No hay cuentas para revisar.")
    resultados = {}
    try:
        with sync_playwright() as p:
            ctx = lanzar_navegador(p)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.on("dialog", lambda dialogo: dialogo.dismiss())  # nunca confirmar nada
            ir_a(page, START_URL)
            completar_credenciales(page)
            esperar_login_completo(page)
            resultados = revisar(page, clave, pedidas)
            ctx.close()
    finally:  # aunque se corte (navegador cerrado, Detener), se guarda lo revisado
        if resultados:
            guardar(ruta, libro, hoja, encabezado, cuentas, resultados)
        else:
            print(">> No se revisó ninguna cuenta: no se generó la planilla.")


if __name__ == "__main__":
    ejecutar(main)
