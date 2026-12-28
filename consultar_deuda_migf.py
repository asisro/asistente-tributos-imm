#!/usr/bin/env python3
"""
Consultar deuda: para cada cuenta corriente consulta "Consulta de Deuda Web" de la Intendencia
(https://mi.montevideo.gub.uy/app/consdeudaweb/) e informa si tiene deuda de más de 50 días.

    python consultar_deuda_migf.py planilla "C:\\ruta\\planilla.xlsx"
    python consultar_deuda_migf.py cuentas 844562 660171 ...
    python consultar_deuda_migf.py explorar 844562      (una cuenta, guardando captura de cada pantalla)

- Planilla: se lee la primera hoja; la fila de encabezados es la que tiene "CUENTA CORRIENTE". Si hay una fila
  "NO PAGAR o PAGAN LOS ..." solo se consulta la grilla de arriba. Sirve cualquier tributo: la consulta es por
  número de cuenta. Resultado: una COPIA "<nombre> - deuda AAAA-MM-DD HHMM.xlsx" en la misma carpeta, con una
  columna "¿Pagó? / deuda" (si la planilla no la tiene, una columna "Deuda" al final) y una hoja "Detalle deuda"
  (la planilla original no se modifica). Si hay columna "Fecha de control", se anota la fecha de la consulta, y en
  "Observación" los casos especiales (deuda vencida sin fecha, motivo de error), sin borrar lo que había.
- Texto: "Sin deuda" o "$importe desde dd/mm/aaaa (N días)" (suma de lo vencido; lo "a vencer" no cuenta).
- Cuentas escritas a mano: resultado en resultados\\Consulta de deuda AAAA-MM-DD HHMM.xlsx.
- Por cada cuenta se recorre el asistente del sitio: Consentimiento informado (SI) -> Datos de la persona
  (Titular + número de cuenta) -> Términos y condiciones (SI) -> Datos de la cuenta (deuda por tributo).
  Después "Para consultar otra cuenta presione aquí" y se empieza de nuevo.
- "Más de 50 días": filas de "Deuda por tributo" cuya fecha "Desde" es de hace más de 50 días
  (MIGF_DEUDA_DIAS cambia la cantidad). Las marcadas "a vencer" no cuentan.
- Si el sitio pide iniciar sesión (ID Uruguay), se hace a mano en la ventana del navegador.

Solo consulta: no modifica nada en el sitio.
"""
import json
import os
import re
import sys
from copy import copy
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill

import descargar_facturas_migf as d
from descargar_facturas_migf import (
    BASE, PWError, completar_credenciales, detener_pedido, ejecutar, ir_a, lanzar_navegador, navegador_cerrado,
    normalizar, sync_playwright,
)
from verificar_pagos_migf import leer_planilla, sin_ceros

URL = os.environ.get("MIGF_DEUDA_URL") or "https://mi.montevideo.gub.uy/app/consdeudaweb/"
DIAS = int(os.environ.get("MIGF_DEUDA_DIAS") or 50)
RESULTADOS = BASE / "resultados"
COLUMNA = "Deuda"
MARCA = "Columna agregada por la consulta de deuda del asistente."  # comentario del encabezado
COLORES = {"atrasada": "FFC7CE", "reciente": "FFEB9C", "sin deuda": "C6EFCE", "error": "D9D9D9"}
ESPERA_PASO_MS = 30000
EXPLORAR = False  # con "explorar" se guarda captura de cada pantalla

# El botón real es <button class="boton-siguiente"><span><i class="fa fa-arrow-right"></i></span> Siguiente</button>:
# el ícono de Font Awesome entra en el nombre accesible ("\uf061 Siguiente"), así que no se ancla al principio.
SIGUIENTE = re.compile(r"(^|[^a-z])siguiente\s*$", re.I)
AQUI = re.compile(r"(^|[^a-z])aqu[ií]\s*$", re.I)

# Valores del formulario de la última etapa, por etiqueta ("Tipo de cuenta:" -> "TRIBUTOS DOMICILIARIOS"), y las
# tablas de "Deuda por tributo" con el rótulo que las precede ("VENCIDA", "A VENCER"...). Solo lo visible.
LEER_RESULTADO = r"""() => {
  const visible = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
  const limpio = t => (t || '').replace(/\s+/g, ' ').trim();
  const campos = {};
  for (const l of document.querySelectorAll('label')) {
    if (!visible(l)) continue;
    let c = l.control;
    if (!c) {
      let caja = l.parentElement;
      for (let i = 0; i < 4 && caja && !c; i++, caja = caja.parentElement)
        c = caja.querySelector('input:not([type=hidden]):not([type=radio]), textarea, select');
    }
    if (c) campos[limpio(l.innerText).replace(/[:*]+$/, '').trim()] = limpio(c.value || c.innerText);
  }
  const rotulo = tabla => {
    let e = tabla;
    for (let nivel = 0; nivel < 4 && e; nivel++, e = e.parentElement) {
      let h = e.previousElementSibling;
      for (let k = 0; k < 4 && h; k++, h = h.previousElementSibling) {
        if (h.tagName === 'TABLE' || h.querySelector('table')) return '';
        const t = limpio(h.innerText);
        if (t && t.length <= 25 && t === t.toUpperCase() && /[A-Z]/.test(t)) return t;
      }
    }
    return '';
  };
  const tablas = [];
  for (const t of document.querySelectorAll('table')) {
    if (!visible(t)) continue;
    const titulos = [...t.querySelectorAll('thead th')].map(th => limpio(th.innerText));
    if (!titulos.length) continue;
    const filas = [];
    for (const tr of t.querySelectorAll('tbody tr')) {
      const celdas = [...tr.querySelectorAll('td')].map(td => limpio(td.innerText));
      if (celdas.some(x => x)) filas.push(celdas);
    }
    tablas.push({rotulo: rotulo(t), titulos, filas});
  }
  const cuerpo = limpio(document.body.innerText);
  const calc = cuerpo.match(/calculados al:?\s*(\d{2}\/\d{2}\/\d{4})/i);
  return {campos, tablas, calculado: calc ? calc[1] : '', texto: cuerpo.slice(0, 4000)};
}"""

# Mensajes de error visibles (cuenta inexistente, datos inválidos...) mientras se está en una etapa.
LEER_MENSAJES = r"""() => {
  const visible = e => !!(e && (e.offsetWidth || e.offsetHeight || e.getClientRects().length));
  const sel = '.ui-messages, .ui-message, .ui-growl-message, .alert, .help-block, .invalid-feedback, ' +
              '[class*=error], [class*=Error], [class*=mensaje], [role=alert]';
  return [...document.querySelectorAll(sel)].filter(visible)
    .map(e => (e.innerText || '').replace(/\s+/g, ' ').trim()).filter(t => t && t.length < 300);
}"""


# ---------------------------------------------------------------- navegación por el asistente del sitio
def visible_con_texto(page, patron):
    return page.get_by_text(patron).locator("visible=true")


def esperar_texto(page, patron, ms=ESPERA_PASO_MS):
    visible_con_texto(page, patron).first.wait_for(timeout=ms)


def captura(page, etiqueta):
    if EXPLORAR:
        d.volcar_pantalla(page, f"deuda_{etiqueta}")


def marcar(page, texto):
    """Marca el botón de opción visible cuya etiqueta es exactamente `texto` (SI, Titular...)."""
    patron = re.compile(rf"^\s*{texto}\s*$", re.I)
    etiqueta = page.locator("label").filter(has_text=patron).locator("visible=true")
    try:
        etiqueta.first.wait_for(timeout=10000)
    except PWError:
        pass
    if etiqueta.count():
        etiqueta.first.click()
        marcado = etiqueta.first.evaluate(
            "l => { const c = l.control || l.querySelector('input'); return c ? c.checked : null; }")
        if marcado is not False:
            return
    opcion = page.get_by_role("radio", name=patron)
    if opcion.count():
        opcion.first.check(force=True)
        return
    raise RuntimeError(f'no se encontró la opción "{texto}"')


def siguiente(page):
    boton = page.locator("button.boton-siguiente, a.boton-siguiente").locator("visible=true")
    if not boton.count():
        boton = page.get_by_role("button", name=SIGUIENTE).locator("visible=true")
    if not boton.count():
        boton = page.locator("button, a").filter(has_text=re.compile(r"^\s*siguiente\s*$", re.I)).locator(
            "visible=true")
    if not boton.count():
        boton = page.get_by_role("link", name=SIGUIENTE).locator("visible=true")
    if not boton.count():
        boton = page.locator("input[value*='siguiente' i]").locator("visible=true")
    if not boton.count():
        raise RuntimeError('no se encontró el botón "Siguiente"')
    boton.first.click()


def evaluar(page, script, intentos=20):
    """page.evaluate tolerando que el sitio esté cambiando de página justo en ese momento (cada "Siguiente" es una
    navegación completa: "Execution context was destroyed")."""
    for i in range(intentos):
        try:
            return page.evaluate(script)
        except PWError as e:
            if navegador_cerrado(e) or i == intentos - 1 or not re.search(
                    r"context was destroyed|navigat|Target page", str(e), re.I):
                raise
            try:
                page.wait_for_load_state("domcontentloaded", timeout=5000)
            except PWError:
                pass
            page.wait_for_timeout(300)


def mensajes(page):
    return [m for m in evaluar(page, LEER_MENSAJES) if not re.search(r"campos indicados", m, re.I)]


def esperar_alguno(page, opciones, antes=(), ms=ESPERA_PASO_MS):
    """Espera a que aparezca alguno de {nombre: patrón de texto}; devuelve (nombre, ""). Si en cambio aparece un
    mensaje nuevo (que no estaba antes del clic) y se mantiene, devuelve ("error", texto)."""
    limite = datetime.now().timestamp() + ms / 1000
    visto = None
    while datetime.now().timestamp() < limite:
        try:
            for nombre, patron in opciones.items():
                if visible_con_texto(page, patron).count():
                    return nombre, ""
            nuevos = [m for m in mensajes(page) if m not in antes]
        except PWError as e:  # la página cambió justo mientras se la miraba: se vuelve a mirar
            if navegador_cerrado(e) or not re.search(r"context was destroyed|navigat", str(e), re.I):
                raise
            page.wait_for_timeout(300)
            continue
        if nuevos:
            visto = visto or datetime.now().timestamp()
            if datetime.now().timestamp() - visto > 1.5:  # no es un aviso pasajero mientras carga
                return "error", " · ".join(dict.fromkeys(nuevos))
        else:
            visto = None
        page.wait_for_timeout(300)
    raise PWError("la página no avanzó (tiempo de espera agotado)")


# Ojo: los nombres de las etapas ("Consentimiento Informado", "Términos y condiciones"...) están siempre a la vista
# en la barra de arriba: para saber en qué etapa se está se usan los títulos propios de cada pantalla.
CONSENTIMIENTO = re.compile(r"cl[aá]usula de consentimiento", re.I)
RESPONSABLE = re.compile(r"seleccione responsable", re.I)
CAMPO_CUENTA = re.compile(r"n[°ºo.]*\s*de\s*cuenta", re.I)
TERMINOS = re.compile(r"t[ée]rminos y condiciones generales", re.I)
RESULTADO = re.compile(r"(deuda por tributo|para consultar otra cuenta)", re.I)
OTRA_CUENTA = re.compile(r"consultar otra cuenta", re.I)


def esperar_inicio(page):
    """Espera la primera pantalla del asistente. Si el sitio pide iniciar sesión, se hace a mano."""
    try:
        esperar_texto(page, CONSENTIMIENTO, 8000)
        return
    except PWError:
        pass
    print(">> Si el navegador pide iniciar sesión (ID Uruguay), ingresá ahí usuario, contraseña y el código "
          "del correo. Esperando...")
    completar_credenciales(page)
    esperar_texto(page, CONSENTIMIENTO, d.ESPERA_MANUAL_MS)
    print(">> Sesión iniciada.")


def campo_cuenta(page):
    """El campo "Nº de cuenta". En el sitio real lo agrega un AJAX unos instantes después de elegir "Titular" y su
    etiqueta no está enlazada (sin for=): no se decide ANTES de que exista, se espera cualquiera de las dos formas."""
    por_texto = page.get_by_placeholder(re.compile(r"n[uú]mero de cuenta", re.I))
    return por_texto.or_(page.get_by_label(CAMPO_CUENTA)).locator("visible=true").first


def volver_al_inicio(page):
    """Desde el resultado: "Para consultar otra cuenta presione aquí". Si no está, se abre el sitio de nuevo."""
    try:
        esperar_texto(page, CONSENTIMIENTO, 1500)
        return
    except PWError:
        pass
    linea = visible_con_texto(page, OTRA_CUENTA)
    if linea.count():
        aqui = linea.first.locator("xpath=ancestor-or-self::*[1]").get_by_role(
            "link", name=AQUI)
        if not aqui.count():
            aqui = page.get_by_role("link", name=AQUI).locator("visible=true")
        if aqui.count():
            aqui.first.click()
            try:
                esperar_texto(page, CONSENTIMIENTO, 15000)
                return
            except PWError:
                pass
    ir_a(page, URL)
    esperar_inicio(page)


def consultar_cuenta(page, cuenta):
    """Recorre las cuatro etapas para una cuenta y devuelve lo leído de la pantalla final."""
    volver_al_inicio(page)
    captura(page, f"{cuenta}_1_consentimiento")
    marcar(page, "S[IÍ]")
    siguiente(page)

    esperar_texto(page, RESPONSABLE)
    marcar(page, "Titular")
    campo_cuenta(page).wait_for(timeout=ESPERA_PASO_MS)  # se despliega al elegir Titular
    captura(page, f"{cuenta}_2_persona")
    campo = campo_cuenta(page)
    campo.fill(cuenta)
    page.wait_for_timeout(300)
    if campo.input_value() != cuenta:  # por si un AJAX tardío volvió a dibujar el campo
        campo_cuenta(page).wait_for(timeout=ESPERA_PASO_MS)
        campo_cuenta(page).fill(cuenta)
    antes = set(mensajes(page))
    siguiente(page)

    paso, mensaje = esperar_alguno(page, {"terminos": TERMINOS, "resultado": RESULTADO}, antes)
    if paso == "error":
        captura(page, f"{cuenta}_2_error")
        return {"error": mensaje}
    if paso == "terminos":
        captura(page, f"{cuenta}_3_terminos")
        marcar(page, "S[IÍ]")
        antes = set(mensajes(page))
        siguiente(page)
        paso, mensaje = esperar_alguno(page, {"resultado": RESULTADO}, antes)
        if paso == "error":
            captura(page, f"{cuenta}_3_error")
            return {"error": mensaje}
    try:
        page.wait_for_load_state("domcontentloaded", timeout=10000)
    except PWError:
        pass
    page.wait_for_timeout(500)  # que terminen de dibujarse las tablas
    captura(page, f"{cuenta}_4_resultado")
    return evaluar(page, LEER_RESULTADO)


# ---------------------------------------------------------------- interpretación
def fecha(texto_):
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto_ or "")
    return date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def importe(texto_):
    """'$5,788.39' -> 5788.39 (el sitio usa coma de miles y punto decimal)."""
    limpio = re.sub(r"[^\d,.\-]", "", texto_ or "")
    if not limpio:
        return None
    if "," in limpio and "." in limpio and limpio.rfind(",") > limpio.rfind("."):
        limpio = limpio.replace(".", "").replace(",", ".")  # por si viniera 5.788,39
    else:
        limpio = limpio.replace(",", "")
    try:
        return float(limpio)
    except ValueError:
        return None


def campo(datos, *nombres):
    for clave, valor in datos.get("campos", {}).items():
        if normalizar(clave) in nombres:
            return valor
    return ""


def interpretar(cuenta, datos, hoy=None):
    """Devuelve (resumen, clase, filas_detalle). clase: atrasada / reciente / sin deuda / error."""
    hoy = hoy or date.today()
    if "error" in datos:
        return f"No se pudo consultar: {datos['error'][:150]}", "error", []
    tipo = campo(datos, "tipo de cuenta")
    descripcion = campo(datos, "descripcion de la cuenta")
    detalle = []
    for tabla in datos.get("tablas", []):
        titulos = [re.sub(r"[^a-z ]", "", normalizar(t)).strip() for t in tabla["titulos"]]
        if "desde" not in titulos:
            continue
        for celdas in tabla["filas"]:
            if len(celdas) < len(titulos):
                continue  # "No hay registros" u otra fila de mensaje
            fila = dict(zip(titulos, celdas))
            desde = fecha(fila.get("desde"))
            dias = (hoy - desde).days if desde else None
            a_vencer = re.search(r"(a|por) vencer", normalizar(tabla["rotulo"]))
            detalle.append({
                "cuenta": cuenta, "tipo": tipo, "descripcion": descripcion, "estado": tabla["rotulo"],
                "desde": fila.get("desde", ""), "hasta": fila.get("hasta", ""),
                "deuda": fila.get("deuda", ""), "multas": fila.get("multas", ""),
                "recargos": fila.get("recargos", ""), "total": fila.get("total", ""),
                "dias": dias, "atrasada": bool(dias is not None and dias > DIAS and not a_vencer),
                "calculado": datos.get("calculado", ""),
            })
    # Texto pedido por el usuario: "Sin deuda" o "$importe desde dd/mm/aaaa (N días)". Cuenta toda la deuda que
    # no está "a vencer"; el color dice si pasa de DIAS días (atrasada) o no (reciente).
    vencidas = [f for f in detalle if not re.search(r"(a|por) vencer", normalizar(f["estado"]))]
    if not vencidas:
        return "Sin deuda", "sin deuda", detalle
    total = sum(importe(f["total"]) or 0 for f in vencidas)
    con_fecha = [f for f in vencidas if fecha(f["desde"])]
    if not con_fecha:
        # Pasa en el sitio real (cuenta 5159798): VENCIDA con Desde y Hasta vacíos. Se aclara en observacion().
        return f"${total:,.2f}", "reciente", detalle
    primera = min(con_fecha, key=lambda f: fecha(f["desde"]))
    clase = "atrasada" if any(f["atrasada"] for f in vencidas) else "reciente"
    return f"${total:,.2f} desde {primera['desde']} ({primera['dias']} días)", clase, detalle


def observacion(resultado):
    """Comentario para los casos especiales (va a la columna "Observación" de la planilla, si la tiene)."""
    resumen, clase, detalle = resultado
    if clase == "error":
        return re.sub(r"^No se pudo consultar:\s*", "", resumen)
    notas = []
    vencidas = [f for f in detalle if not re.search(r"(a|por) vencer", normalizar(f["estado"]))]
    if vencidas and not any(fecha(f["desde"]) for f in vencidas):
        notas.append("Deuda vencida sin fecha en el sitio (no se sabe desde cuándo)")
    return ". ".join(notas)


def consultar(page, cuentas, resultados=None):
    """Completa {cuenta: (resumen, clase, detalle)} para cada cuenta (sin repetir). Una que falla no frena las
    demás. Se completa a medida que avanza, así lo consultado no se pierde si se cierra el navegador."""
    resultados = {} if resultados is None else resultados
    seguidas = 0
    for i, cuenta in enumerate(cuentas, start=1):
        if detener_pedido():
            print(">> Detenido a pedido. Se guarda lo consultado hasta aquí.")
            break
        print(f"== {i}/{len(cuentas)} cuenta {cuenta}")
        try:
            datos = consultar_cuenta(page, cuenta)
            resultados[cuenta] = interpretar(cuenta, datos)
            seguidas = 0
        except Exception as e:
            if navegador_cerrado(e):
                raise
            seguidas += 1
            resultados[cuenta] = (f"No se pudo consultar: {str(e).splitlines()[0][:120]}", "error", [])
            try:
                d.volcar_pantalla(page, f"error_deuda_{cuenta}")
            except Exception:
                pass
            try:  # para la próxima cuenta se empieza desde el sitio
                ir_a(page, URL)
            except Exception as e2:
                if navegador_cerrado(e2):
                    raise
        resumen, clase, _ = resultados[cuenta]
        nota = observacion(resultados[cuenta]) if clase != "error" else ""
        print(f"   {'ERROR' if clase == 'error' else 'OK'} {cuenta}: {resumen}" + (f" · {nota}" if nota else ""))
        if seguidas >= d.MAX_FALLOS_SEGUIDOS:
            print(f">> {seguidas} errores seguidos: se detiene (¿venció la sesión o cambió el sitio?).")
            break
    return resultados


# ---------------------------------------------------------------- planilla de salida
ENCABEZADOS_DETALLE = ["Cuenta", "Tipo de cuenta", "Descripción", "Estado", "Desde", "Hasta", "Deuda", "Multas",
                       "Recargos", "TOTAL", "Días desde", f"Más de {DIAS} días", "Calculado al"]


def hoja_detalle(libro, resultados, cuentas_orden):
    if "Detalle deuda" in libro.sheetnames:
        del libro["Detalle deuda"]
    h = libro.create_sheet("Detalle deuda")
    h.append(ENCABEZADOS_DETALLE)
    for c in h[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="D9E1F2")
    for cuenta in cuentas_orden:
        if cuenta not in resultados:
            continue
        resumen, clase, detalle = resultados[cuenta]
        if not detalle:
            h.append([cuenta, "", "", resumen])
            continue
        for f in detalle:
            h.append([cuenta, f["tipo"], f["descripcion"], f["estado"], fecha(f["desde"]), fecha(f["hasta"]),
                      importe(f["deuda"]), importe(f["multas"]), importe(f["recargos"]), importe(f["total"]),
                      f["dias"], "Sí" if f["atrasada"] else "No", f["calculado"]])
            if f["atrasada"]:
                for c in h[h.max_row]:
                    c.fill = PatternFill("solid", fgColor=COLORES["atrasada"])
    for fila in h.iter_rows(min_row=2):
        for c in fila[4:6]:
            c.number_format = "dd/mm/yyyy"
        for c in fila[6:10]:
            c.number_format = '"$"#,##0.00'
    for letra, ancho in zip("ABCDEFGHIJKLM", (12, 24, 50, 12, 11, 11, 12, 11, 11, 12, 10, 12, 13)):
        h.column_dimensions[letra].width = ancho
    h.freeze_panes = "A2"


def columna_con_titulo(hoja, encabezado, patron):
    for celda in hoja[encabezado]:
        if re.search(patron, normalizar(str(celda.value or ""))):
            return celda.column
    return None


def columna_deuda(hoja, encabezado):
    """La columna "¿Pagó? / deuda" si la planilla la tiene; si no, la que agregó una corrida anterior (marcada con
    un comentario) o una nueva al final."""
    propia = columna_con_titulo(hoja, encabezado, r"pago.*deuda|deuda.*pago")
    if propia:
        return propia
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
    hoja.column_dimensions[nueva.column_letter].width = 44
    return nueva.column


def contar(resultados):
    conteo = {}
    for _, clase, _ in resultados.values():
        conteo[clase] = conteo.get(clase, 0) + 1
    print()
    print(f">> Con deuda de más de {DIAS} días: {conteo.get('atrasada', 0)}   Deuda de menos de {DIAS} días: "
          f"{conteo.get('reciente', 0)}   Sin deuda: {conteo.get('sin deuda', 0)}   "
          f"No se pudo consultar: {conteo.get('error', 0)}")


def guardar_planilla(ruta, libro, hoja, encabezado, cuentas, resultados):
    columna = columna_deuda(hoja, encabezado)
    col_fecha = columna_con_titulo(hoja, encabezado, r"^fecha de control")
    col_obs = columna_con_titulo(hoja, encabezado, r"^observacion")
    for fila, cuenta in cuentas.items():
        resultado = resultados.get(sin_ceros(cuenta), ("Sin consultar (se detuvo antes)", "error", []))
        resumen, clase, _ = resultado
        nota = observacion(resultado)
        if col_obs and nota and resultado[0].startswith("No se pudo consultar"):
            resumen = "No se pudo consultar"  # el motivo va a Observación
        if col_obs and nota:
            obs = hoja.cell(row=fila, column=col_obs)
            previa = str(obs.value or "").strip()
            obs.value = nota if not previa else (previa if nota in previa else f"{previa} · {nota}")
        elif not col_obs and nota and clase != "error":
            resumen = f"{resumen} ({nota})"
        celda = hoja.cell(row=fila, column=columna, value=resumen)
        if col_fecha and sin_ceros(cuenta) in resultados and clase != "error":
            hoja.cell(row=fila, column=col_fecha, value=datetime.now().replace(
                hour=0, minute=0, second=0, microsecond=0)).number_format = "dd/mm/yyyy"
        izquierda = hoja.cell(row=fila, column=max(columna - 1, 1))
        celda.border, celda.alignment = copy(izquierda.border), copy(izquierda.alignment)
        celda.font = Font(name=izquierda.font.name, size=izquierda.font.size, bold=clase == "atrasada",
                          color="9C0006" if clase == "atrasada" else None)
        celda.fill = PatternFill("solid", fgColor=COLORES[clase])
    orden = list(dict.fromkeys(sin_ceros(c) for c in cuentas.values()))
    hoja_detalle(libro, resultados, orden)
    libro.active = 0
    ruta = Path(ruta)
    base = re.sub(r" - deuda \d{4}-\d{2}-\d{2} \d{4}$", "", ruta.stem)  # si se eligió una copia anterior
    destino = ruta.with_name(f"{base} - deuda {datetime.now():%Y-%m-%d %H%M}{ruta.suffix}")
    libro.save(destino)
    contar(resultados)
    print(f">> Planilla con la columna \"{hoja.cell(row=encabezado, column=columna).value}\" y la hoja \"Detalle deuda\": {destino}")
    print("@@DEUDA " + json.dumps({"ruta": str(destino)}, ensure_ascii=False))
    return destino


def guardar_cuentas(cuentas, resultados):
    libro = openpyxl.Workbook()
    h = libro.active
    h.title = "Resumen"
    h.append(["Cuenta corriente", "Tipo de cuenta", "Descripción", COLUMNA, "Observación"])
    for c in h[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="D9E1F2")
    for cuenta in cuentas:
        if cuenta not in resultados:
            continue
        resumen, clase, detalle = resultados[cuenta]
        primera = detalle[0] if detalle else {}
        nota = observacion(resultados[cuenta]) if clase != "error" else ""
        h.append([cuenta, primera.get("tipo", ""), primera.get("descripcion", ""), resumen, nota])
        celda = h.cell(row=h.max_row, column=4)
        celda.fill = PatternFill("solid", fgColor=COLORES[clase])
        celda.font = Font(bold=clase == "atrasada", color="9C0006" if clase == "atrasada" else None)
    for letra, ancho in zip("ABCDE", (16, 24, 60, 48, 48)):
        h.column_dimensions[letra].width = ancho
    for fila in h.iter_rows(min_row=2):
        fila[2].alignment = Alignment(wrap_text=True, vertical="top")
    hoja_detalle(libro, resultados, cuentas)
    RESULTADOS.mkdir(exist_ok=True)
    destino = RESULTADOS / f"Consulta de deuda {datetime.now():%Y-%m-%d %H%M}.xlsx"
    libro.save(destino)
    contar(resultados)
    print(f">> Resultado: {destino}")
    print("@@DEUDA " + json.dumps({"ruta": str(destino)}, ensure_ascii=False))
    return destino


# ---------------------------------------------------------------- programa
def con_navegador(cuentas, resultados):
    with sync_playwright() as p:
        ctx = lanzar_navegador(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.on("dialog", lambda dialogo: dialogo.dismiss())  # nunca confirmar nada
        ir_a(page, URL)
        esperar_inicio(page)
        consultar(page, cuentas, resultados)
        ctx.close()


AYUDA = __doc__


def main():
    global EXPLORAR
    args = sys.argv[1:]
    if not args or args[0] not in ("planilla", "cuentas", "explorar"):
        sys.exit(AYUDA)
    if args[0] == "planilla":
        if len(args) != 2 or not Path(args[1]).exists():
            sys.exit(f"!! No existe la planilla {args[1] if len(args) > 1 else ''}".strip())
        ruta = args[1]
        libro, hoja, encabezado, cuentas = leer_planilla(ruta)
        pedidas = list(dict.fromkeys(sin_ceros(c) for c in cuentas.values()))
        print(f">> Planilla {Path(ruta).name}, hoja \"{hoja.title}\": {len(cuentas)} filas con cuenta corriente "
              f"({len(pedidas)} cuentas distintas).")
        if not pedidas:
            sys.exit("!! No hay cuentas para consultar.")
        guardar = lambda r: guardar_planilla(ruta, libro, hoja, encabezado, cuentas, r)  # noqa: E731
    else:
        pedidas = list(dict.fromkeys(sin_ceros(c) for c in re.split(r"[\s,;]+", " ".join(args[1:])) if c))
        malas = [c for c in pedidas if not c.isdigit()]
        if malas or not pedidas:
            sys.exit(f"!! Cuentas no válidas: {' '.join(malas)}" if malas else "!! Falta indicar las cuentas.")
        if args[0] == "explorar":
            EXPLORAR = True
            pedidas = pedidas[:1]
            print(f">> Explorar: se consulta la cuenta {pedidas[0]} y se guarda captura de cada pantalla en "
                  f"{d.EXPLORACION}.")
        print(f">> {len(pedidas)} cuentas a consultar. Más de {DIAS} días = la fecha \"Desde\" de la deuda es "
              f"anterior al {date.fromordinal(date.today().toordinal() - DIAS):%d/%m/%Y}.")
        guardar = lambda r: guardar_cuentas(pedidas, r)  # noqa: E731
    resultados = {}
    try:
        con_navegador(pedidas, resultados)
    finally:  # aunque se corte (navegador cerrado, Detener), se guarda lo consultado
        if resultados:
            guardar(resultados)
        else:
            print(">> No se consultó ninguna cuenta: no se generó la planilla.")


if __name__ == "__main__":
    ejecutar(main)
