# Sitio simulado: Mis cuentas con 3 páginas de 5, Gestionar cuenta, histórico y PDF por POST.
import sys, shutil, threading
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import descargar_facturas_migf as m
from pathlib import Path
from playwright.sync_api import sync_playwright
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

salida = Path(sys.argv[2]) / "salida_desc"; shutil.rmtree(salida, ignore_errors=True)
m.SALIDA = salida
m.CLASIFICACION = salida / "clasificacion_tributos.json"  # no tocar la del proyecto
capturas = []
m.volcar_pantalla = lambda page, etiqueta: capturas.append(etiqueta)
html = """<form method="post" action="/pdf"><div id="v1"><span>Mis cuentas</span>
<table><tbody id="form1:id_tabla_cuenta_data"></tbody></table><div id="form1:id_tabla_cuenta_paginator_bottom"></div></div>
<div id="v2" style="display:none"><button type="button" onclick="vista(3)">Ver histórico de facturas</button></div>
<div id="v3" style="display:none"><table><tbody id="form1:id_factura_cuenta_data"><tr><td><input type="submit" id="nro" value="N"
 onclick="this.form.target='_blank'"></td></tr></tbody></table></div></form>
<script>
var data=[]; for(let i=0;i<12;i++) data.push(1000+i); var P=5,p=1,cur=0;
function vista(n){ v1.style.display=n==1?'block':'none'; v2.style.display=n==2?'block':'none'; v3.style.display=n==3?'block':'none'; if(n==3) nro.value='DOC-'+cur; }
function draw(){
 let T=Math.ceil(data.length/P);
 document.getElementById('form1:id_tabla_cuenta_data').innerHTML=data.slice((p-1)*P,p*P).map(c=>`<tr><td><span class="ui-column-title" style="display:none">Cuenta corriente</span>${c}</td><td>${c%2?'TRIBUTOS DOMICILIARIOS':'CONTRIBUCION INMOBILIARIA'}</td><td><button type="button" onclick="cur=${c};vista(2)">Gestionar cuenta</button></td></tr>`).join('');
 let h=''; for(let n=1;n<=T;n++) h+=`<a href="#" class="ui-paginator-page ${n==p?'ui-state-active':''}" onclick="p=${n};draw();return false">${n}</a>`;
 h+=`<a href="#" class="ui-paginator-next ${p==T?'ui-state-disabled':''}" onclick="p++;draw();return false">&gt;</a>`;
 document.querySelector('[id$=paginator_bottom]').innerHTML=h;
}
draw();
</script>"""
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def out(self, tipo, cuerpo):
        self.send_response(200); self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo))); self.end_headers(); self.wfile.write(cuerpo)
    def do_GET(self): self.out("text/html; charset=utf-8", html.encode())
    def do_POST(self): self.rfile.read(int(self.headers["Content-Length"])); self.out("application/pdf", b"%PDF-1.4 prueba")
srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
m.START_URL = f"http://127.0.0.1:{srv.server_port}/"

with sync_playwright() as pw:
    import os
    if os.environ.get("PRUEBA_EDGE"):  # como corre de verdad: Edge con perfil persistente y ventana visible
        c = pw.chromium.launch_persistent_context(str(Path(sys.argv[2]) / "perfil_edge"), channel="msedge",
                                                  headless=False, accept_downloads=True)
        b = c; g = c.pages[0]
    else:
        b = pw.chromium.launch(); c = b.new_context(accept_downloads=True); g = c.new_page()
    abiertas = []
    c.on("page", lambda pg: abiertas.append(pg))
    m.MAX_FALLOS_SEGUIDOS = 2
    def correr():
        g.goto(m.START_URL)
        (m.descargar(g, numeros=sys.argv[4:]) if sys.argv[3:4] == ['cuenta'] else m.descargar(g, *(sys.argv[3:])))
        return {k: v for k, v in m.CONTEO.items() if k != "otro_tributo"}  # ese se prueba en sitio_simulado_mercantil
    primera = correr()
    repetir_ok = True
    if os.environ.get("PRUEBA_REPETIR"):  # otra vez sobre la misma carpeta: saltear y después sobrescribir
        salteo = correr()
        m.SOBRESCRIBIR = True
        reemplazo = correr()
        n = primera["bajadas"]
        print("\nConteos:", primera, salteo, reemplazo)
        repetir_ok = bool(n and salteo == {"bajadas": 0, "salteadas": n, "sobrescritas": 0}
                          and reemplazo == {"bajadas": 0, "salteadas": 0, "sobrescritas": n})
        print("REPETIR:", "OK" if repetir_ok else "FALLA")
    print("\nPestañas nuevas abiertas durante la corrida:", len(abiertas), "(debe ser 0)")
    print("Pestañas abiertas al terminar:", len(c.pages), "(debe ser 1)")
    print("Capturas tomadas:", capturas or "ninguna")
    pestanas_ok = not abiertas and len(c.pages) == 1
    b.close()
pdfs = sorted(str(f.relative_to(salida)) for f in salida.rglob("*.pdf"))
print("\nPDF:", pdfs)
srv.shutdown()
# Cuentas 1000..1011: pares = Contribución, impares = Tributos. Qué PDF tienen que quedar según los argumentos.
if sys.argv[3:4] == ["cuenta"]:
    esperadas = {int(n) for n in sys.argv[4:] if n.isdigit() and 1000 <= int(n) <= 1011}
elif sys.argv[3:4]:
    filtro = m.normalizar(sys.argv[3])
    esperadas = {c for c in range(1000, 1012) if filtro in ("tributos domiciliarios" if c % 2 else "contribucion inmobiliaria")}
else:
    esperadas = set(range(1000, 1012))
bajadas = {int(Path(p).name.split("_")[0]) for p in pdfs}
ok = bajadas == esperadas and pestanas_ok and not capturas and repetir_ok
print("RESULTADO:", "OK" if ok else f"FALLA (se esperaban {sorted(esperadas)})")
