#!/usr/bin/env python3
"""
Quita de "Mi gestión de facturas" las cuentas que en la planilla están en la grilla
"NO PAGAR o PAGAN LOS ..." (PROP. en Contribución, INQUILINOS en Saneamiento). Nunca quita cuentas que no
estén en esa grilla. El tipo de cuenta va primero (contribucion si no se indica):
    python eliminar_cuentas_migf.py saneamiento revisar

Uso:
    python eliminar_cuentas_migf.py revisar                 # sin navegador: qué se quitaría
    python eliminar_cuentas_migf.py eliminar 242607         # una cuenta (o varias, separadas por espacio)
    python eliminar_cuentas_migf.py eliminar todas          # todas las de esa grilla (pide confirmación)

Cada cuenta se quita solo si coinciden la cuenta corriente y el padrón.
El resultado queda en resultados/cuentas_eliminadas.csv.
"""
import re
import sys

from playwright.sync_api import TimeoutError as PWTimeout

import agregar_cuentas_migf as alta
from agregar_cuentas_migf import RESULTADOS, TIPOS, escribir_csv, leer_planilla, sesion_perdida, usar_tipo
from descargar_facturas_migf import (
    START_URL, cambiar_pagina, completar_credenciales, detener_pedido, ejecutar, esperar_login_completo,
    filas_cuentas, ir_a, ir_a_pagina, lanzar_navegador, listar_cuentas, pagina_actual, paginador, sync_playwright,
    volcar_pantalla, volver_a_cuentas,
)

VISTA_PREVIA = RESULTADOS / "vista_previa_eliminar.csv"
REGISTRO = RESULTADOS / "cuentas_eliminadas.csv"
MAX_ERRORES_SEGUIDOS = 5


def objetivos():
    """Devuelve (a_quitar {cuenta: fila}, filas que no se pueden quitar con el motivo)."""
    principal = {f["cuenta"] for f in leer_planilla()[1]}
    a_quitar, descartadas = {}, []
    for f in leer_planilla(no_pagar=True)[1]:
        padron = re.match(r"\d+", f["padron"])
        motivo = ""
        if not f["cuenta"].isdigit():
            motivo = "sin cuenta corriente numérica"
        elif not padron:
            motivo = "sin padrón para verificar"
        elif f["cuenta"] in principal:
            motivo = "la cuenta también está en la grilla principal"
        fila = {"fila": f["fila"], "direccion": f["direccion"], "cuenta": f["cuenta"],
                "padron": padron.group() if padron else f["padron"]}
        if motivo:
            descartadas.append({**fila, "estado": "no se quita", "nota": motivo})
        else:
            a_quitar[f["cuenta"]] = fila
    return a_quitar, descartadas


def revisar():
    a_quitar, descartadas = objetivos()
    previa = [{**f, "estado": "quitar", "nota": ""} for f in a_quitar.values()] + descartadas
    escribir_csv(VISTA_PREVIA, sorted(previa, key=lambda f: f["fila"]))
    print(f">> {alta.TITULO} · planilla {alta.PLANILLA.name}.")
    print(f">> Cuentas a quitar: {len(a_quitar)}   Filas que no se pueden identificar: {len(descartadas)}")
    print(f">> Detalle en {VISTA_PREVIA}. No se modificó nada.")


def numero_de(fila):
    return fila.locator("td").first.inner_text().strip()


def quitar(page, fila, datos):
    """Clic en el tacho de la fila y confirma. Devuelve (estado, detalle)."""
    descripcion = " ".join(fila.locator("td").nth(2).inner_text().split())
    if not re.search(rf"\bPADRON 0*{int(datos['padron'])}\b", descripcion, re.I):
        return "no se quitó", f"el padrón no coincide; el sitio dice: {descripcion[:80]}"

    exito = page.get_by_text("La cuenta se ha quitado con éxito")
    exito.evaluate_all("els => els.forEach(e => e.remove())")  # que no cuente un aviso anterior
    fila.get_by_role("button", name="Quitar cuenta").click()
    # El sitio puede acumular copias del diálogo: todas confirman la cuenta recién elegida.
    dialogo = page.locator(".ui-dialog:visible").filter(has_text="quitar esta cuenta").last
    dialogo.wait_for(timeout=30000)  # si el mensaje es otro, no se confirma nada
    dialogo.get_by_role("button", name="Confirmar").click()

    try:
        exito.first.wait_for(timeout=60000)
    except PWTimeout:
        volcar_pantalla(page, f"baja_sin_confirmar_{datos['cuenta']}")
        return "revisar", "se confirmó pero no apareció el mensaje de éxito"
    return "eliminada", ""


def eliminar(page, pendientes):
    """Recorre "Mis cuentas" una vez, quitando las que estén en pendientes."""
    volver_a_cuentas(page)
    filas_cuentas(page).first.wait_for(timeout=60000)
    hechas, errores, primera = {}, 0, True
    while pendientes:
        if detener_pedido():
            print(">> Detenido a pedido. Se termina aquí.")
            return
        fila = next((f for f in filas_cuentas(page).all() if numero_de(f) in pendientes), None)
        if fila is None:
            siguiente = paginador(page).locator(".ui-paginator-next:not(.ui-state-disabled)")
            if not siguiente.count():
                break
            cambiar_pagina(page, siguiente)
            continue

        datos = pendientes.pop(numero_de(fila))
        pagina = pagina_actual(page)
        print(f"\n== Cuenta {datos['cuenta']} · padrón {datos['padron']} · {datos['direccion']}")
        try:
            estado, detalle = quitar(page, fila, datos)
        except Exception as e:
            estado, detalle = "error", str(e).splitlines()[0]
            if not sesion_perdida(page):
                volcar_pantalla(page, f"baja_error_{datos['cuenta']}")
        print(f"   {estado.upper()} {detalle}")
        hechas[datos["cuenta"]] = {**datos, "estado": estado, "nota": detalle}
        escribir_csv(REGISTRO, [hechas[datos["cuenta"]]], modo="a")
        if sesion_perdida(page):
            print("\n>> Se cerró la ventana o venció la sesión: se detiene.")
            return
        if primera:
            volcar_pantalla(page, f"baja_primera_{datos['cuenta']}")
            primera = False
        errores = errores + 1 if estado in ("error", "revisar") else 0
        if errores >= MAX_ERRORES_SEGUIDOS:
            print(f"\n>> {errores} errores seguidos: se detiene para revisar.")
            return
        if estado != "no se quitó":
            # Página limpia (sin diálogos ni avisos anteriores) y de vuelta donde estaba
            volver_a_cuentas(page)
            ir_a_pagina(page, pagina)

    for datos in pendientes.values():
        print(f">> Cuenta {datos['cuenta']} no está en \"Mis cuentas\".")
        escribir_csv(REGISTRO, [{**datos, "estado": "no encontrada", "nota": ""}], modo="a")

    # Verificación final recorriendo todas las páginas
    eliminadas = {c for c, d in hechas.items() if d["estado"] == "eliminada"}
    if eliminadas:
        print("\n>> Verificando...")
        volver_a_cuentas(page)
        siguen = eliminadas & {numero for _, numero, _ in listar_cuentas(page)}
        for c in sorted(siguen):
            escribir_csv(REGISTRO, [{**hechas[c], "estado": "revisar", "nota": "sigue en la lista"}], modo="a")
        print(f">> Quitadas y verificadas: {len(eliminadas - siguen)}. Siguen en la lista: {len(siguen)}.")


AYUDA = """eliminar_cuentas_migf.py: quita de "Mi gestión de facturas" las cuentas que en la planilla están
en la grilla "NO PAGAR o PAGAN LOS ...". Nunca quita cuentas que no estén en esa grilla.

Tipo de cuenta (opcional, va primero; mismas planillas que agregar_cuentas_migf.py):
  contribucion (si no se indica), tributos, mercantil o saneamiento.

Opciones:
  revisar                    Sin abrir el navegador: muestra qué cuentas se quitarían.
  eliminar <cuenta> [...]    Quita una o varias cuentas (cuenta corriente, separadas por espacio).
  eliminar todas             Quita todas las de esa grilla. Pide escribir SI para confirmar.
  ayuda                      Muestra este mensaje.

Cada cuenta se quita solo si coinciden cuenta corriente y padrón. Cada baja envía un correo.
Resultados en resultados/cuentas_eliminadas.csv.

Ejemplos:
  python eliminar_cuentas_migf.py revisar
  python eliminar_cuentas_migf.py eliminar 242607
  python eliminar_cuentas_migf.py saneamiento eliminar 2753259
  python eliminar_cuentas_migf.py eliminar 242607 242608
  python eliminar_cuentas_migf.py eliminar todas
"""


def main():
    args = sys.argv[1:]
    if args[:1] in (["ayuda"], ["--ayuda"], ["-h"], ["--help"], ["help"]):
        print(AYUDA)
        return
    global VISTA_PREVIA
    if args[:1] and args[0] in TIPOS:
        clave = args.pop(0)
        usar_tipo(clave)
        if clave != "contribucion":
            VISTA_PREVIA = RESULTADOS / f"vista_previa_eliminar_{clave}.csv"
    if args == ["revisar"]:
        revisar()
        return
    pedidas = args[1:]
    todas = pedidas == ["todas"]
    if args[:1] != ["eliminar"] or not (todas or (pedidas and all(c.isdigit() for c in pedidas))):
        sys.exit(AYUDA)

    a_quitar, _ = objetivos()
    if not todas:
        ajenas = [c for c in pedidas if c not in a_quitar]
        if ajenas:
            sys.exit(f">> No están en la grilla \"NO PAGAR o PAGAN LOS ...\" de la planilla de {alta.TITULO}: "
                     f"{', '.join(ajenas)}. "
                     "No se quitó nada.")
        a_quitar = {c: a_quitar[c] for c in pedidas}
    elif input(f">> Se van a quitar hasta {len(a_quitar)} cuentas. Escriba SI para continuar: ") != "SI":
        sys.exit(">> Cancelado. No se quitó nada.")

    with sync_playwright() as p:
        ctx = lanzar_navegador(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.on("dialog", lambda d: d.dismiss())
        ir_a(page, START_URL)
        completar_credenciales(page)
        esperar_login_completo(page)
        eliminar(page, a_quitar)
        print(f">> Registro en {REGISTRO}.")
        ctx.close()


if __name__ == "__main__":
    ejecutar(main)
