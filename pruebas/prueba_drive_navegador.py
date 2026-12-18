# "Google" simulado local para drive_migf.py y la ventana (no toca Google ni el perfil real):
#  - /drive/folders/carpeta1 deja una cookie de sesión y, como si el usuario hiciera doble clic, abre la hoja
#    en otra pestaña con el título "... - Hojas de cálculo de Google";
#  - /spreadsheets/d/<id>/export?format=xlsx entrega un .xlsx solo si está la cookie (si no, una página de login).
# Recorrido: "Elegir de Google Drive…" en la ventana -> planilla fijada; "Revisar" -> baja la versión actual
# (sin mostrar el navegador) y revisa; sin sesión -> pregunta si seguir con la copia anterior.
# Uso: python pruebas/prueba_drive_navegador.py "<carpeta_del_proyecto>" "<carpeta_temporal>"
import io
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
proyecto, tmp = sys.argv[1], Path(sys.argv[2])
tmp.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, proyecto)
import openpyxl  # noqa: E402

HOJA_ID = "HojaSimulada_0123456789abcdef"
NOMBRE = "Prueba simulada Drive"
libro = openpyxl.Workbook()
h = libro.active
h.title = "DICIEMBRE 2026"
h.append(["DIRECCIÓN", "PADRÓN", "CUENTA CORRIENTE", "MONTO", "VENCIMIENTO", "COMENTARIOS"])
h.append(["PAGAMOS NOSOTROS"])
h.append(["Colonia 2164 ap 906", 21384, "5797566"])
h.append(["NO PAGAR o PAGAN LOS INQUILINOS"])
libro.create_sheet("Octubre 2026")
memoria = io.BytesIO()
libro.save(memoria)
XLSX = memoria.getvalue()
estado = {"con_sesion": True, "exportaciones": 0}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def responder(self, cuerpo, tipo="text/html; charset=utf-8", cookie=None):
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        logueado = "sesion=ok" in (self.headers.get("Cookie") or "") and estado["con_sesion"]
        if self.path.startswith("/drive/"):
            html = (f"<title>Planillas - Google Drive</title><p>Carpeta</p><script>setTimeout(() => "
                    f"window.open('/spreadsheets/d/{HOJA_ID}/edit', '_blank'), 1500)</script>")
            self.responder(html.encode(), cookie="sesion=ok; Max-Age=86400; Path=/")
        elif "/export" in self.path:
            estado["exportaciones"] += 1
            if logueado:
                self.responder(XLSX, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            else:
                self.responder(b"<title>Acceder - Cuentas de Google</title>Iniciar sesion")
        elif self.path.startswith("/spreadsheets/d/"):
            self.responder(f"<title>{NOMBRE} - Hojas de cálculo de Google</title>hoja".encode())
        else:
            self.responder(b"?")


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
origen = f"http://127.0.0.1:{srv.server_port}"
os.environ.update(MIGF_PERFIL=str(tmp / "perfil"), MIGF_DRIVE_URL=f"{origen}/drive/folders/carpeta1",
                  MIGF_HOJAS_URL=origen, PYTHONDONTWRITEBYTECODE="1")

import gui_migf  # noqa: E402

gui_migf.CONFIG = tmp / "configuracion.json"
preguntas = []
gui_migf.messagebox.askokcancel = lambda *a, **k: True
gui_migf.messagebox.askyesno = lambda titulo, texto, **k: preguntas.append(texto) or False
v = gui_migf.Ventana()
v.withdraw()
v.tipo_alta.set("tributos")
pasos = []


def esperar(siguiente):
    if v.proceso is not None or v.al_terminar is not None:
        v.after(200, lambda: esperar(siguiente))
    else:
        v.after(300, siguiente)


def paso1():
    v.elegir_de_drive()
    esperar(paso2)


def paso2():
    pasos.append(("elegida", v.drive_de("tributos"), v.etiqueta_planilla.cget("text"),
                  str(gui_migf.agregar_cuentas_migf.TIPOS["tributos"]["planilla"])))
    antes = estado["exportaciones"]
    v.correr(["agregar", "tributos", "revisar"])
    esperar(lambda: paso3(antes))


def paso3(antes):
    pasos.append(("revisar con sesión", estado["exportaciones"] - antes))
    estado["con_sesion"] = False
    v.correr(["agregar", "tributos", "revisar"])
    esperar(paso4)


def paso4():
    pasos.append(("sin sesión, preguntas", len(preguntas)))
    pasos.append(("registro", v.registro.get("1.0", "end")))
    v.destroy()


v.after(300, paso1)
v.mainloop()
srv.shutdown()

elegida, revisar, sin_sesion, registro = pasos
print("Elegida:", elegida[1])
print("Etiqueta:", elegida[2])
print("Planilla:", elegida[3])
print("Exportaciones al revisar con sesión:", revisar[1])
print("Preguntas sin sesión:", sin_sesion[1])
lineas = [l for l in registro[1].splitlines() if l.strip()]
print("Registro (extracto):")
for l in lineas:
    if l.startswith(("===", ">>", "!!", "   Para cargar")):
        print("   ", l)
ok = (elegida[1] and elegida[1]["id"] == HOJA_ID and elegida[1]["nombre"] == NOMBRE
      and elegida[1]["carpeta"].endswith("/drive/folders/carpeta1")
      and revisar[1] == 1 and "Para cargar: 1" in registro[1] and sin_sesion[1] == 1
      and "@@DRIVE" not in registro[1])
Path(elegida[3]).unlink(missing_ok=True)  # la copia quedó en Planillas/Google Drive del proyecto
print("RESULTADO:", "OK" if ok else "FALLA")
