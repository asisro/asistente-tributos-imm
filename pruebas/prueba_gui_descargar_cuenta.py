import sys
sys.path.insert(0, ".")
import gui_migf
v = gui_migf.Ventana()
llamadas = []
v.correr = lambda args, nota=None: llamadas.append(args)
gui_migf.messagebox.showwarning = lambda *a, **k: llamadas.append("AVISO")
for texto in ("", "abc", "242564", "242564, 5185880 99"):
    v.cuenta_descarga.delete(0, "end"); v.cuenta_descarga.insert(0, texto); v.descargar_cuentas()
print(llamadas)
v.destroy()
