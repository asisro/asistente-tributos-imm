# Sitio simulado: éxito, rechazo, confirmación y formulario roto. Registro en carpeta temporal.
import sys, csv, shutil, threading
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import agregar_cuentas_migf as a
from playwright.sync_api import sync_playwright
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs
tmp = a.Path(sys.argv[2]) / "res8"; shutil.rmtree(tmp, ignore_errors=True)
a.RESULTADOS, a.REGISTRO = tmp, tmp / "reg.csv"
a.volcar_pantalla = lambda *x: None
nueva = '''<select onchange="f.style.display='block'"><option>-- Seleccione --</option><option>Contribución inmobiliaria</option></select>
<form id="f" method="post" action="/guardar" style="display:none"><label>Cuenta corriente</label><input name="cc"><label>Padrón</label><input name="p"><label>Unidad</label><input name="u"><button>Guardar</button></form>'''
resp = {"1": '<div class="alert-danger">Los datos ingresados no son válidos.</div>',
        "2": '<div class="ui-confirm-dialog"><span class="ui-confirm-dialog-message">La cuenta está dada de baja. ¿Deseas continuar?</span><form method="post" action="/confirmar"><button>Confirmar</button></form></div>',
        "3": '<div class="alert-danger">× Error:La cuenta ya está registrada.</div>',
        # cartel de éxito que quedó de OTRA cuenta (111): no debe contarse como agregada
        "8": '<b>Cuenta registrada con éxito.</b><p>Datos de la cuenta</p><span>Cuenta corriente:</span><span>111</span>'}


def exito(cc):  # como el real: el cartel y los "Datos de la cuenta" con la cuenta corriente
    return f'<b>Cuenta registrada con éxito.</b><p>Datos de la cuenta</p><span>Cuenta corriente:</span><span>{cc}</span>'
posts = []
class H(BaseHTTPRequestHandler):
    def log_message(self, *x): pass
    def ok(self, h):
        b = ('<meta charset="utf-8">' + h).encode()
        self.send_response(200); self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self): self.ok(nueva if self.path.startswith("/nueva") else '<form action="/nueva"><button>Agregar cuenta</button></form>')
    def do_POST(self):
        d = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()); posts.append(self.path)
        cc = d.get("cc", [""])[0]
        self.ok(resp.get(cc, exito(cc)))
s = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
a.START_URL = f"http://127.0.0.1:{s.server_port}/"
base = dict(direccion="x", padron="5", unidad="", estado="cargar", nota="")
with sync_playwright() as p:
    b = p.chromium.launch(); g = b.new_page()
    a.cargar(g, [{"fila": i, **base, "cuenta": c} for i, c in enumerate(["1", "2", "1", "2", "7", "3", "8"], 2)])
    b.close()
omit = [{"fila": 9, **base, "cuenta": "", "estado": "omitir", "nota": "cuenta vacía"}]
a.anotar_omitidas(omit); a.anotar_omitidas(omit)
print(a.REGISTRO.read_text(encoding="utf-8-sig"))
print("confirmaciones enviadas:", posts.count("/confirmar"), "| agregadas:", a.ya_agregadas(), "| intentadas:", sorted(a.ya_intentadas()))
estados = {}
for r in csv.DictReader(a.REGISTRO.open(encoding="utf-8-sig"), delimiter=";"):
    estados.setdefault(r["cuenta"], []).append(r["estado"])
ok = (posts.count("/confirmar") == 0                        # nunca se confirma "la cuenta está dada de baja"
      and a.ya_agregadas() == {"7", "3"}                    # "ya está registrada" cuenta como agregada
      and estados.get("8") == ["revisar"]                   # cartel de éxito de OTRA cuenta: no es éxito
      and estados.get("1") == ["rechazada"] * 2 and estados.get("2") == ["rechazada"] * 2
      and estados.get("") == ["omitida"]                    # la omitida se anota una sola vez
      and sorted(a.ya_intentadas()) == ["1", "2", "3", "7", "8"])
print("RESULTADO:", "OK" if ok else "FALLA")
