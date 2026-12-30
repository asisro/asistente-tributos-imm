# La ventana corre "agregar revisar" como proceso aparte y muestra su salida. Usa la planilla REAL de
# Contribución (solo la lee: no entra al sitio); sin esa planilla la prueba se saltea.
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, ".")
import gui_migf  # noqa: E402

if not gui_migf.agregar_cuentas_migf.TIPOS["contribucion"]["planilla"].exists():
    print("No está la planilla de Contribución en Planillas/: no se puede probar en esta PC.")
    print("RESULTADO: SALTEADA")
    sys.exit(0)
v = gui_migf.Ventana()
v.correr(["agregar", "revisar"])
fin = time.time() + 90
while v.proceso and time.time() < fin:
    v.update(); time.sleep(0.05)
for _ in range(20): v.update(); time.sleep(0.05)
registro = v.registro.get("1.0", "end")
print(registro)
habilitados = all(b.instate(["!disabled"]) for b in v.botones)
print("estado:", v.estado.cget("text"), "| botones habilitados:", habilitados)
# consulta de quitar: cuenta inexistente / en la grilla principal
a, _ = gui_migf.eliminar_cuentas_migf.objetivos()
print("cuentas en grilla NO PAGAR:", len(a), "| ejemplo:", next(iter(a.items()), None))
terminado = v.proceso is None
v.destroy()
ok = terminado and "Para cargar:" in registro and "Traceback" not in registro and habilitados and len(a) > 0
print("RESULTADO:", "OK" if ok else "FALLA")
