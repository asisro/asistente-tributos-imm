import sys, time
sys.path.insert(0, ".")
import gui_migf
v = gui_migf.Ventana()
v.correr(["agregar", "revisar"])
fin = time.time() + 90
while v.proceso and time.time() < fin:
    v.update(); time.sleep(0.05)
for _ in range(20): v.update(); time.sleep(0.05)
print(v.registro.get("1.0", "end"))
print("estado:", v.estado.cget("text"), "| botones habilitados:", all(b.instate(["!disabled"]) for b in v.botones))
# consulta de quitar: cuenta inexistente / en la grilla principal
a, _ = gui_migf.eliminar_cuentas_migf.objetivos()
print("cuentas en grilla NO PAGAR:", len(a), "| ejemplo:", next(iter(a.items())))
v.destroy()
