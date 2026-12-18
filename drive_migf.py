#!/usr/bin/env python3
"""
Planillas desde Google Drive usando el navegador del asistente (sin credenciales de Google Cloud).

    python drive_migf.py elegir [URL_de_carpeta]   abre Google Drive en Edge: se inicia sesión con Google
                                                   (la primera vez), se navega y se ABRE la planilla; el
                                                   programa la detecta, la baja como Excel y cierra.
    python drive_migf.py bajar ID "NOMBRE"         baja la versión actual de esa planilla (sin mostrar el
                                                   navegador), con la sesión de Google ya iniciada.

La sesión de Google queda en el mismo perfil de Edge que usa el asistente para la Intendencia.
Solo lee: nunca modifica nada en Drive. Las Hojas de cálculo de Google se bajan como .xlsx con
todas sus pestañas, en el mismo orden.
"""
import json
import os
import re
import sys
import time

from descargar_facturas_migf import BASE, PWError, ejecutar, ir_a, lanzar_navegador, sync_playwright

# Las variables de entorno solo se usan en las pruebas (un "Google" simulado local)
DRIVE = os.environ.get("MIGF_DRIVE_URL") or "https://drive.google.com/drive/my-drive"
HOJAS = os.environ.get("MIGF_HOJAS_URL") or "https://docs.google.com"  # origen de las Hojas de cálculo
PATRON_HOJA = re.compile(r"/spreadsheets/d/([\w-]{20,})")
PATRON_CARPETA = re.compile(r"/drive/(?:u/\d+/)?(?:folders/[\w-]+|my-drive|shared-with-me)")
DESTINO = BASE / "Planillas" / "Google Drive"
MARCA = "@@DRIVE "  # la ventana lee esta línea para saber qué planilla se eligió
ESPERA_ELEGIR_S = 15 * 60
# Google a veces rechaza iniciar sesión en un navegador controlado por un programa; esto lo evita en general.
SIGILO = {"ignore_default_args": ["--enable-automation"], "args": ["--disable-blink-features=AutomationControlled"]}


def nombre_archivo(nombre):
    limpio = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", nombre).strip(" .") or "planilla"
    return limpio if limpio.lower().endswith((".xlsx", ".xlsm")) else f"{limpio}.xlsx"


def titulo_hoja(page):
    titulo = page.title() or ""
    return re.sub(r"\s+-\s+(Hojas de cálculo de Google|Google Sheets|Google Drive)\s*$", "", titulo).strip()


def bajar_con(ctx, hoja_id, nombre):
    """Pide a Google la planilla como .xlsx usando las cookies de la sesión del navegador."""
    resp = ctx.request.get(f"{HOJAS}/spreadsheets/d/{hoja_id}/export?format=xlsx", timeout=120000)
    cuerpo = resp.body() if resp.ok else b""
    if not cuerpo.startswith(b"PK"):  # un .xlsx es un zip; si no, Google devolvió la página de inicio de sesión
        sys.exit("!! Google no entregó la planilla: hace falta iniciar sesión en Google (usá \"Elegir de Google "
                 "Drive…\" y entrá con tu cuenta) o esa cuenta no tiene acceso a la planilla.")
    DESTINO.mkdir(parents=True, exist_ok=True)
    ruta = DESTINO / nombre_archivo(nombre)
    ruta.write_bytes(cuerpo)
    return ruta


def informar(hoja_id, nombre, ruta, carpeta=None):
    print(f">> Planilla bajada de Google Drive: {nombre} -> {ruta}")
    print(MARCA + json.dumps({"id": hoja_id, "nombre": nombre, "ruta": str(ruta), "carpeta": carpeta},
                             ensure_ascii=False))


def elegir(carpeta=None):
    with sync_playwright() as p:
        ctx = lanzar_navegador(p, no_viewport=True, **SIGILO)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        print(">> Se abre Google Drive en el navegador. Si lo pide, iniciá sesión con tu cuenta de Google.")
        print(">> Navegá hasta la planilla y abrila (doble clic). El asistente la toma sola y cierra el navegador.")
        ir_a(page, carpeta or DRIVE)  # sin sesión, Google redirige a su inicio de sesión
        ultima_carpeta, limite = carpeta, time.time() + ESPERA_ELEGIR_S
        while time.time() < limite:
            if not ctx.pages:
                print(">> Se cerró el navegador sin elegir una planilla.")
                return
            for pagina in list(ctx.pages):
                url = pagina.url
                if PATRON_CARPETA.search(url) and not PATRON_HOJA.search(url):
                    ultima_carpeta = url
                hallada = PATRON_HOJA.search(url)
                if hallada:
                    hoja_id = hallada.group(1)
                    try:
                        pagina.wait_for_load_state("domcontentloaded", timeout=30000)
                        pagina.wait_for_timeout(1500)  # el título llega un poco después
                    except PWError:
                        pass
                    nombre = titulo_hoja(pagina) or hoja_id
                    print(f">> Planilla elegida: {nombre}")
                    informar(hoja_id, nombre, bajar_con(ctx, hoja_id, nombre), ultima_carpeta)
                    ctx.close()
                    return
            ctx.pages[0].wait_for_timeout(500)
        print(">> Pasó demasiado tiempo sin elegir una planilla: se cierra.")
        ctx.close()


def bajar(hoja_id, nombre):
    with sync_playwright() as p:
        ctx = lanzar_navegador(p, headless=True, **SIGILO)
        try:
            informar(hoja_id, nombre, bajar_con(ctx, hoja_id, nombre))
        finally:
            ctx.close()


AYUDA = __doc__


def main():
    args = sys.argv[1:]
    if args[:1] == ["elegir"] and len(args) <= 2:
        elegir(args[1] if len(args) == 2 else None)
    elif args[:1] == ["bajar"] and len(args) == 3:
        bajar(args[1], args[2])
    else:
        print(AYUDA)


if __name__ == "__main__":
    ejecutar(main)
