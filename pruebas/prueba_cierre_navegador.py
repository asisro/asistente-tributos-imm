import sys
sys.path.insert(0, ".")
from descargar_facturas_migf import ejecutar, sync_playwright

def cierra_el_navegador():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        page = b.new_page()
        b.close()                      # como si el usuario cerrara la ventana
        page.wait_for_url("**/nunca", timeout=5000)

def falla_otra_cosa():
    raise ValueError("otro problema")

print("1) navegador cerrado:"); ejecutar(cierra_el_navegador); print("   -> terminó sin excepción")
print("2) Ctrl+C:"); ejecutar(lambda: (_ for _ in ()).throw(KeyboardInterrupt()))
print("3) error inesperado:")
try: ejecutar(falla_otra_cosa)
except SystemExit as e: print("   -> SystemExit", e.code)
