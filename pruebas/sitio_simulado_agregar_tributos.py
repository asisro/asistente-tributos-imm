# Sitio simulado: "Agregar cuenta" con el desplegable de tipos. Contribución muestra Cuenta, Padrón y Unidad;
# Tributos domiciliarios muestra solo Cuenta y Padrón (no se sabe aún cómo es el real). Verifica que se elija
# el tipo correcto, que no se intente llenar una Unidad inexistente y que el registro sea el de Tributos.
import sys, shutil, threading
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import agregar_cuentas_migf as a
from playwright.sync_api import sync_playwright
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

tmp = a.Path(sys.argv[2]) / "res_trib"; shutil.rmtree(tmp, ignore_errors=True)
a.RESULTADOS = tmp
for datos in a.TIPOS.values():
    datos["registro"] = tmp / datos["registro"].name
a.volcar_pantalla = lambda *x: None
nueva = '''<select onchange="fc.style.display=this.value=='c'?'block':'none'; ft.style.display=this.value=='t'?'block':'none'; fs.style.display=this.value=='s'?'block':'none'">
<option value="">-- Seleccione --</option><option value="c">Contribución inmobiliaria</option>
<option value="t">Tributos domiciliarios</option><option value="s">Tarifa de saneamiento</option></select>
<form id="fc" method="post" action="/guardar" style="display:none"><input type="hidden" name="tipo" value="contribucion">
<label>Cuenta corriente</label><input name="cc"><label>Padrón</label><input name="p"><label>Unidad</label><input name="u"><button>Guardar</button></form>
<form id="ft" method="post" action="/guardar" style="display:none"><input type="hidden" name="tipo" value="tributos">
<label>Cuenta corriente</label><input name="cc"><label>Padrón</label><input name="p"><button>Guardar</button></form>
<form id="fs" method="post" action="/guardar" style="display:none"><input type="hidden" name="tipo" value="saneamiento">
<label>Cuenta corriente</label><input name="cc"><label>Padrón</label><input name="p"><button>Guardar</button></form>'''
posts = []


class H(BaseHTTPRequestHandler):
    def log_message(self, *x): pass

    def ok(self, h):
        b = ('<meta charset="utf-8">' + h).encode()
        self.send_response(200); self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        self.ok(nueva if self.path.startswith("/nueva") else '<form action="/nueva"><button>Agregar cuenta</button></form>')

    def do_POST(self):
        d = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
        posts.append({k: v[0] for k, v in d.items()})
        cc = d.get("cc", [""])[0]
        self.ok(f"<b>Cuenta registrada con éxito.</b><p>Datos de la cuenta</p><span>Cuenta corriente:</span><span>{cc}</span>")


s = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
a.START_URL = f"http://127.0.0.1:{s.server_port}/"
fila = dict(direccion="Colonia 2164 ap 906", padron="21384", cuenta="", unidad="906", estado="cargar", nota="")
with sync_playwright() as p:
    b = p.chromium.launch(); g = b.new_page()
    a.usar_tipo("tributos")
    a.cargar(g, [{"fila": 3, **{**fila, "cuenta": "5797566"}}])
    a.usar_tipo("contribucion")
    a.cargar(g, [{"fila": 4, **{**fila, "cuenta": "111"}}])
    a.usar_tipo("saneamiento")
    a.cargar(g, [{"fila": 5, **{**fila, "cuenta": "2927493", "padron": "67607", "direccion": "8 de octubre 3836 local 3"}}])
    a.usar_tipo("contribucion")
    b.close()
print("POST recibidos:", posts)
print("Registro tributos:", a.TIPOS["tributos"]["registro"].read_text(encoding="utf-8-sig").strip().splitlines()[1:])
print("Registro contribución:", a.TIPOS["contribucion"]["registro"].read_text(encoding="utf-8-sig").strip().splitlines()[1:])
ok = (posts[0].get("tipo") == "tributos" and "u" not in posts[0]
      and posts[1].get("tipo") == "contribucion" and posts[1].get("u") == "906"
      and posts[2].get("tipo") == "saneamiento" and posts[2].get("cc") == "2927493" and "u" not in posts[2]
      and "2927493" in a.TIPOS["saneamiento"]["registro"].read_text(encoding="utf-8-sig"))
print("RESULTADO:", "OK" if ok else "FALLA")
s.shutdown()
