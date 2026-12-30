# Reproduce el botón real del sitio (submit con target=_blank y PDF "inline"), sin entrar al sitio.
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import descargar_facturas_migf as m
from playwright.sync_api import sync_playwright
out = m.Path(sys.argv[2])
pagina = """<form method="post" action="/misFacturas.xhtml"><table><tbody id="form1:id_factura_cuenta_data"><tr><td>
<span style="display:none">Nro. de documento</span><input type="submit" value="02-2026012-7444943"
 onclick="this.form.target = '_blank'; return true;" onblur="this.form.target = '_self'; return true;"></td></tr></tbody></table></form>"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def responder(self, tipo, cuerpo):
        self.send_response(200); self.send_header("Content-Type", tipo)
        self.send_header("Content-Disposition", "inline; filename=x.pdf" if "pdf" in tipo else "inline")
        self.send_header("Content-Length", str(len(cuerpo))); self.end_headers(); self.wfile.write(cuerpo)
    def do_GET(self): self.responder("text/html; charset=utf-8", pagina.encode())
    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"])); self.responder("application/pdf", b"%PDF-1.4 prueba")
srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()

with sync_playwright() as p:
    c = p.chromium.launch_persistent_context(str(out / "perfil_prueba"), headless=False, accept_downloads=True)
    g = c.pages[0]
    g.goto(f"http://127.0.0.1:{srv.server_port}/")
    bien = []
    for intento in (1, 2):
        d = m.guardar_factura(g, m.enlace_factura(g), out / f"factura{intento}")
        print(intento, d.name, d.read_bytes(), "pestañas abiertas:", len(c.pages))
        bien.append(d.read_bytes() == b"%PDF-1.4 prueba" and len(c.pages) == 1)
    c.close()
srv.shutdown()
print("RESULTADO:", "OK" if all(bien) else "FALLA")
