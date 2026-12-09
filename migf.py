#!/usr/bin/env python3
"""
Asistente de Tributos Intendencia Montevideo.

Sin argumentos abre la ventana gráfica. Con argumentos corre un programa por línea de comandos:

    migf facturas <opciones>   igual que descargar_facturas_migf.py (abrir, explorar, descargar ["TIPO"])
    migf agregar  <opciones>   igual que agregar_cuentas_migf.py   (revisar, explorar, cargar N|todas)
    migf quitar   <opciones>   igual que eliminar_cuentas_migf.py  (revisar, eliminar <cuenta>... | todas)
    migf ayuda                 este mensaje

Para ver las opciones de cada uno:  migf facturas ayuda | migf agregar ayuda | migf quitar ayuda
"""
import os
import sys

PROGRAMAS = {
    "facturas": "descargar_facturas_migf",
    "agregar": "agregar_cuentas_migf",
    "quitar": "eliminar_cuentas_migf",
}


def main():
    # Empaquetado sin consola no tiene salida estándar: se descarta si no la hay
    for nombre in ("stdout", "stderr"):
        if getattr(sys, nombre) is None:
            setattr(sys, nombre, open(os.devnull, "w", encoding="utf-8"))
    args = sys.argv[1:]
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
