# "Descargar una cuenta" de la ventana: avisa si el texto no son números y arma bien el comando.
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, ".")
import gui_migf  # noqa: E402

v = gui_migf.Ventana()
llamadas = []
v.correr = lambda args, nota=None: llamadas.append(args)
gui_migf.messagebox.showwarning = lambda *a, **k: llamadas.append("AVISO")
for texto in ("", "abc", "242564", "242564, 5185880 99"):
    v.cuenta_descarga.delete(0, "end"); v.cuenta_descarga.insert(0, texto); v.descargar_cuentas()
si_existe = v.si_existe.get()
v.destroy()
print(llamadas)
esperado = ["AVISO", "AVISO", ["facturas", "descargar", "cuenta", "242564", si_existe],
            ["facturas", "descargar", "cuenta", "242564", "5185880", "99", si_existe]]
print("RESULTADO:", "OK" if llamadas == esperado else "FALLA")
