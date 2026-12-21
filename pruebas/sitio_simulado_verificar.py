# Sitio simulado para "verificar": Mis cuentas con 3 páginas (5 por página, título oculto en la celda).
# Planilla de Tributos de prueba con: una cuenta que está, una que el registro da por agregada pero NO está,
# una que está pero como Contribución, una nunca intentada que falta; y en el sitio una de Tributos que no
# está en la planilla. Comprueba el CSV de verificación y que la "agregada" faltante quede pendiente.
# Uso: python pruebas/sitio_simulado_verificar.py "<carpeta_del_proyecto>" "<carpeta_temporal>"
import csv
import shutil
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import openpyxl  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

import agregar_cuentas_migf as a  # noqa: E402

tmp = Path(sys.argv[2]) / "verificar"
shutil.rmtree(tmp, ignore_errors=True)
tmp.mkdir(parents=True)
a.usar_tipo("tributos")
a.RESULTADOS = tmp
a.PLANILLA = tmp / "tributos.xlsx"
a.REGISTRO = tmp / "registro.csv"
a.VERIFICACION = tmp / "verificacion.csv"

libro = openpyxl.Workbook()
h = libro.active
h.append(["DIRECCIÓN", "PADRÓN", "CUENTA CORRIENTE", "COMENTARIOS"])
h.append(["PAGAMOS NOSOTROS"])
h.append(["Calle 1 ap 101", 11, "1001"])   # está
h.append(["Calle 2 ap 102", 12, "1002"])   # registro: agregada, pero NO está en el sitio
h.append(["Calle 3 ap 103", 13, "1003"])   # está, pero como Contribución
h.append(["Calle 4 ap 104", 14, "1004"])   # nunca intentada, falta
h.append(["Calle 5 ap 105", 15, "01005"])  # está (el sitio la muestra sin el cero); no está en el registro → queda agregada
h.append(["NO PAGAR o PAGAN LOS INQUILINOS"])
h.append(["Calle 9", 19, "1009"])
libro.save(a.PLANILLA)
filas = a.leer_planilla()[1]
a.escribir_csv(a.REGISTRO, [{**f, "estado": "agregada", "nota": ""} for f in filas if f["cuenta"] in ("1001", "1002")])

sitio = [("1001", "TRIBUTOS DOMICILIARIOS"), ("1003", "CONTRIBUCION INMOBILIARIA"), ("1005", "TRIBUTOS DOMICILIARIOS"),
         ("1050", "TRIBUTOS DOMICILIARIOS")] + [(str(2000 + i), "CONTRIBUCION INMOBILIARIA") for i in range(9)]
datos = ",".join(f"['{c}','{t}']" for c, t in sitio)
html = f"""<div><span>Mis cuentas</span><table><tbody id="form1:id_tabla_cuenta_data"></tbody></table>
<div id="form1:id_tabla_cuenta_paginator_bottom"></div></div><script>
var data=[{datos}], P=5, p=1;
function draw(){{
 let T=Math.ceil(data.length/P);
 document.getElementById('form1:id_tabla_cuenta_data').innerHTML=data.slice((p-1)*P,p*P).map(c=>`<tr><td><span class="ui-column-title" style="display:none">Cuenta corriente</span>${{c[0]}}</td><td>${{c[1]}}</td><td><button type="button" title="Gestionar cuenta">G</button></td></tr>`).join('');
 let h=''; for(let n=1;n<=T;n++) h+=`<a href="#" class="ui-paginator-page ${{n==p?'ui-state-active':''}}" onclick="p=${{n}};draw();return false">${{n}}</a>`;
 h+=`<a href="#" class="ui-paginator-next ${{p==T?'ui-state-disabled':''}}" onclick="p++;draw();return false">&gt;</a>`;
 document.getElementById('form1:id_tabla_cuenta_paginator_bottom').innerHTML=h;
}}
draw();</script>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *x):
        pass

    def do_GET(self):
        b = ('<meta charset="utf-8">' + html).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


s = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=s.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch()
    g = b.new_page()
    g.goto(f"http://127.0.0.1:{s.server_port}/")
    a.verificar(g)
    b.close()
s.shutdown()

with a.VERIFICACION.open(encoding="utf-8-sig", newline="") as f:
    resultado = {r["cuenta"]: r["resultado"] for r in csv.DictReader(f, delimiter=";")}
print("Verificación:", resultado)
pendientes = [f["cuenta"] for f in filas if f["estado"] == "cargar" and f["cuenta"] not in a.ya_agregadas()]
print("Pendientes para Cargar:", pendientes)
ok = (resultado == {"1001": "está", "1002": "falta", "1003": "está pero como CONTRIBUCION INMOBILIARIA",
                    "1004": "falta", "01005": "está",
                    "1050": "en Mis cuentas pero no en la grilla de arriba de la planilla"}
      and pendientes == ["1002", "1003", "1004"])  # 01005 está en el sitio: verificar la anota agregada
print("RESULTADO:", "OK" if ok else "FALLA")
