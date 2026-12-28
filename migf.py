#!/usr/bin/env python3
"""
Asistente de Tributos Intendencia Montevideo.

Sin argumentos abre la ventana gráfica. Con argumentos corre un programa por línea de comandos:

    migf facturas <opciones>   igual que descargar_facturas_migf.py (abrir, explorar, descargar ["TIPO"])
    migf agregar  <opciones>   igual que agregar_cuentas_migf.py   ([tributos|mercantil|saneamiento] revisar, explorar, cargar N|todas)
    migf quitar   <opciones>   igual que eliminar_cuentas_migf.py  ([tipo] revisar, eliminar <cuenta>... | todas)
    migf drive    <opciones>   igual que drive_migf.py             (elegir [carpeta], bajar ID "NOMBRE")
    migf pagos    <tipo> "PLANILLA"  igual que verificar_pagos_migf.py (contribucion|tributos|mercantil|saneamiento)
    migf deuda    planilla "PLANILLA" | cuentas N [N...]   igual que consultar_deuda_migf.py
    migf ayuda                 este mensaje

Para ver las opciones de cada uno:  migf facturas ayuda | migf agregar ayuda | migf quitar ayuda
"""
import os
import sys

PROGRAMAS = {
    "facturas": "descargar_facturas_migf",
    "agregar": "agregar_cuentas_migf",
    "quitar": "eliminar_cuentas_migf",
    "drive": "drive_migf",
    "pagos": "verificar_pagos_migf",
    "deuda": "consultar_deuda_migf",
}


def recordar_ubicacion():
    """El actualizador busca el exe en la carpeta anotada aquí (solo en el exe, no desde Python)."""
    if not getattr(sys, "frozen", False):
        return
    try:
        from pathlib import Path
        datos = Path(os.environ.get("LOCALAPPDATA", "")) / "Asistente de Tributos Intendencia Montevideo"
        datos.mkdir(parents=True, exist_ok=True)
        (datos / "ubicacion.txt").write_text(str(Path(sys.executable).parent), encoding="utf-8")
    except OSError:
        pass


def main():
    # Empaquetado sin consola no tiene salida estándar: se descarta si no la hay
    for nombre in ("stdout", "stderr"):
        if getattr(sys, nombre) is None:
            setattr(sys, nombre, open(os.devnull, "w", encoding="utf-8"))
        else:
            # Empaquetado ignora PYTHONUNBUFFERED: sin esto la ventana recibe los mensajes tarde y
            # desordenados (los errores antes que los avisos que los precedieron).
            # También ignora PYTHONIOENCODING: sin utf-8 la ventana mostraba "p�gina" en vez de "página".
            try:
                getattr(sys, nombre).reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
            except (AttributeError, ValueError):
                pass
    args = sys.argv[1:]
    recordar_ubicacion()
    from descargar_facturas_migf import ejecutar

    if args[:1] == ["--probar-navegador"]:  # verificación del empaquetado: abre el navegador y lo cierra
        from descargar_facturas_migf import lanzar_navegador, sync_playwright
        with sync_playwright() as p:
            ctx = lanzar_navegador(p)
            pagina = ctx.pages[0] if ctx.pages else ctx.new_page()
            pagina.goto("about:blank")
            print("Navegador OK:", ctx.browser.version if ctx.browser else "perfil persistente")
            ctx.close()
        return

    if not args:
        from gui_migf import abrir_ventana
        abrir_ventana()  # la ventana se encarga de sus propios avisos
    elif args[0] in PROGRAMAS:
        modulo = __import__(PROGRAMAS[args[0]])
        sys.argv = [PROGRAMAS[args[0]] + ".py"] + args[1:]
        ejecutar(modulo.main)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
