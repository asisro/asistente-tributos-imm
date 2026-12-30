# Cerrar el navegador o apretar Ctrl+C no debe mostrar un error; un error de verdad sí (y sale con código 1).
import io
import sys
from contextlib import redirect_stdout

sys.dont_write_bytecode = True
sys.path.insert(0, ".")
from descargar_facturas_migf import ejecutar, sync_playwright  # noqa: E402


def cierra_el_navegador():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        page = b.new_page()
        b.close()                      # como si el usuario cerrara la ventana
        page.wait_for_url("**/nunca", timeout=5000)


def falla_otra_cosa():
    raise ValueError("otro problema")


def correr(funcion):
    """(salida, código de salida o None)."""
    salida = io.StringIO()
    codigo = None
    try:
        with redirect_stdout(salida):
            ejecutar(funcion)
    except SystemExit as e:
        codigo = e.code
    return salida.getvalue(), codigo


cerrado, c1 = correr(cierra_el_navegador)
print("1) navegador cerrado:", cerrado.strip(), "| código:", c1)
cancelado, c2 = correr(lambda: (_ for _ in ()).throw(KeyboardInterrupt()))
print("2) Ctrl+C:", cancelado.strip(), "| código:", c2)
error, c3 = correr(falla_otra_cosa)
print("3) error inesperado:", error.strip().splitlines()[-1:], "| código:", c3)
ok = ("se cerró el navegador" in cerrado and c1 is None
      and "cancelado por el usuario" in cancelado and c2 is None
      and "Error inesperado" in error and c3 == 1)
print("RESULTADO:", "OK" if ok else "FALLA")
