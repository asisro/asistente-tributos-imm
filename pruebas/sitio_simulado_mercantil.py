# Sitio simulado: cuentas "TRIBUTOS DOMICILIARIOS" que en realidad son de Tributos (factura con "TASA GENERAL") o de
# Adicional Mercantil (factura con "ADICIONAL MERCANTIL"), mezcladas con Contribución. Controla:
#  1. descargar "ADICIONAL MERCANTIL": guarda solo las de Mercantil, en su carpeta, y recuerda la clasificación.
#  2. descargar "TRIBUTOS DOMICILIARIOS": saltea las de Mercantil SIN abrirlas (por lo recordado).
#  3. descargar (todas) con saltear: no vuelve a bajar nada de Tributos/Mercantil; baja Contribución.
#  4. verificador de pagos "mercantil" (sin clasificación previa): marca "OJO" la cuenta que es de Tributos.
#  5. agregar: de_otro_tributo() de Tributos incluye las de Mercantil.
# Uso: python pruebas/sitio_simulado_mercantil.py "<carpeta_del_proyecto>" "<carpeta_temporal>"
import json
import shutil
import sys
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import openpyxl  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

import agregar_cuentas_migf as a  # noqa: E402
import descargar_facturas_migf as d  # noqa: E402
import verificar_pagos_migf as vp  # noqa: E402

tmp = Path(sys.argv[2]) / "mercantil"
shutil.rmtree(tmp, ignore_errors=True)
tmp.mkdir(parents=True)
d.SALIDA = tmp / "facturas"
d.CLASIFICACION = tmp / "clasificacion_tributos.json"
capturas = []
d.volcar_pantalla = lambda page, etiqueta: capturas.append(etiqueta)

TD, CI = "TRIBUTOS DOMICILIARIOS", "CONTRIBUCION INMOBILIARIA"
# cuenta: (tipo en el sitio, conceptos de la factura, estado, fecha de pago)
SITIO = {
    "3001": (TD, ["ADICIONAL MERCANTIL", "IMPRES. Y ENVIO FACT"], "Pago en fecha", "02/12/2026"),
    "3002": (TD, ["TASA GENERAL", "ADIC.ILUMINACI\\323N"], "Pago con atraso", "21/10/2026"),
    "3003": (CI, ["CONTRIBUCION INMOBILIARIA"], "Pago en fecha", "18/08/2026"),
    "3004": (TD, ["ADIC. MERCANTIL"], "A vencer", ""),
    "3005": (TD, ["TASA GENERAL"], "Pago en fecha", "01/12/2026"),
    "3006": (TD, ["OTRO CONCEPTO"], "Pago en fecha", "01/12/2026"),
    "3007": (TD, ["TASA GENERAL"], "Pago en fecha", "03/12/2026"),
}
pedidos_pdf = []


def factura(cuenta):
    tipo, conceptos, _, _ = SITIO[cuenta]
    texto = [f"{tipo} \\(7431\\) CALLE {cuenta}   /1", "CONCEPTO", *conceptos, "TOTAL A PAGAR"]
    contenido = ("BT /F1 10 Tf " + " ".join(f"({t})Tj" for t in texto) + " ET").encode("latin-1")
    z = zlib.compress(contenido)
    return (b"%PDF-1.5\n1 0 obj\n<</Length " + str(len(z)).encode() + b"/Filter/FlateDecode>>stream\n" + z
            + b"\nendstream\nendobj\n%%EOF")


datos = ",".join(f"['{c}','{t}','{e}','{f}']" for c, (t, _, e, f) in SITIO.items())
html = """<meta charset="utf-8"><form id="form1" method="post" action="/doc">
<div id="v1"><span>Mis cuentas</span><table><tbody id="form1:id_tabla_cuenta_data"></tbody></table>
<div id="form1:id_tabla_cuenta_paginator_bottom"></div></div>
<div id="v2" style="display:none"><button type="button" onclick="vista(3)">Ver histórico de facturas</button></div>
<div id="v3" style="display:none"><table role="grid"><thead><tr>
<th>Nro. de documento</th><th>Tipo</th><th>Vencimiento</th><th>Límite de pago</th><th>Importe</th><th>Estado</th>
<th>Fecha de pago</th><th></th></tr></thead><tbody id="form1:id_factura_cuenta_data"></tbody></table></div></form>
<script>
var data=[DATOS], P=5, p=1, cur=null;
function td(t,v){ return '<td role="gridcell"><span class="ui-column-title">'+t+'</span>'+v+'</td>'; }
function vista(n){ v1.style.display=n==1?'block':'none'; v2.style.display=n==2?'block':'none';
 v3.style.display=n==3?'block':'none'; if(n==3) historico(); }
function historico(){
 let c=cur, fecha=c[3]?'<input type="submit" value="'+c[3]+'">':'';
 document.getElementById('form1:id_factura_cuenta_data').innerHTML='<tr data-ri="0">'
  +td('Nro. de documento','<input type="submit" name="nro" value="02-'+c[0]+'" onclick="this.form.target=\\'_blank\\'; return true;">')
  +td('Tipo','Factura')+td('Vencimiento','22/12/2026')+td('Límite de pago','28/12/2026')+td('Importe','$1,000.00')
  +td('Estado',c[2])+td('Fecha de pago',fecha)+'<td></td></tr>';
}
function draw(){
 let T=Math.ceil(data.length/P);
 document.getElementById('form1:id_tabla_cuenta_data').innerHTML=data.slice((p-1)*P,p*P).map((c,i)=>
  `<tr><td><span class="ui-column-title" style="display:none">Cuenta corriente</span>${c[0]}</td><td>${c[1]}</td>`+
  `<td><button type="button" title="Gestionar cuenta" onclick="cur=data[${(p-1)*P+i}];vista(2)"><span class="ui-icon"></span></button></td></tr>`).join('');
 let h=''; for(let n=1;n<=T;n++) h+=`<a href="#" class="ui-paginator-page ${n==p?'ui-state-active':''}" onclick="p=${n};draw();return false">${n}</a>`;
 h+=`<a href="#" class="ui-paginator-next ${p==T?'ui-state-disabled':''}" onclick="p++;draw();return false">&gt;</a>`;
 document.getElementById('form1:id_tabla_cuenta_paginator_bottom').innerHTML=h;
}
draw();</script>""".replace("DATOS", datos)


class H(BaseHTTPRequestHandler):
    def log_message(self, *x):
        pass

    def enviar(self, tipo, cuerpo):
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        self.enviar("text/html; charset=utf-8", html.encode())

    def do_POST(self):
        campos = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
        nro = campos.get("nro", [""])[0]
        if nro.startswith("02-"):
            pedidos_pdf.append(nro[3:])
            self.enviar("application/pdf", factura(nro[3:]))
        else:
            self.enviar("text/html; charset=utf-8", html.encode())


s = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=s.serve_forever, daemon=True).start()
d.START_URL = f"http://127.0.0.1:{s.server_port}/"


def pdfs():
    return sorted(str(f.relative_to(d.SALIDA)).replace("\\", "/") for f in d.SALIDA.rglob("*.pdf"))


chequeos = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context()
    g = ctx.new_page()
    nuevas = []
    ctx.on("page", lambda pg: nuevas.append(pg))

    # 1. Solo Mercantil
    g.goto(d.START_URL)
    d.descargar(g, "ADICIONAL MERCANTIL")
    c1, pdf1, clas1 = dict(d.CONTEO), pdfs(), json.loads(d.CLASIFICACION.read_text(encoding="utf-8"))
    chequeos["1. solo Mercantil, en su carpeta"] = pdf1 == [
        "ADICIONAL MERCANTIL/3001_ADICIONAL_MERCANTIL_02-3001.pdf",
        "ADICIONAL MERCANTIL/3004_ADICIONAL_MERCANTIL_02-3004.pdf"]
    chequeos["1. conteo (2 bajadas, 4 de Tributos)"] = c1["bajadas"] == 2 and c1["otro_tributo"] == 4
    chequeos["1. clasificación recordada (3006 sin concepto: no se anota)"] = clas1 == {
        "3001": "mercantil", "3002": "tributos", "3004": "mercantil", "3005": "tributos", "3007": "tributos"}

    # 2. Solo Tributos: las de Mercantil no se abren
    pedidos_pdf.clear()
    g.goto(d.START_URL)
    d.descargar(g, "TRIBUTOS DOMICILIARIOS")
    c2, pdf2 = dict(d.CONTEO), pdfs()
    chequeos["2. Tributos en su carpeta (3006 sin concepto, como Tributos)"] = sorted(
        x for x in pdf2 if x.startswith("TRIBUTOS")) == [
        f"TRIBUTOS DOMICILIARIOS/{c}_TRIBUTOS_DOMICILIARIOS_02-{c}.pdf" for c in ("3002", "3005", "3006", "3007")]
    chequeos["2. Mercantil salteadas sin abrirlas"] = c2["otro_tributo"] == 2 and not {"3001", "3004"} & set(pedidos_pdf)

    # 3. Todas, salteando lo que ya está
    pedidos_pdf.clear()
    g.goto(d.START_URL)
    d.descargar(g)
    c3 = dict(d.CONTEO)
    chequeos["3. todas: solo baja Contribución"] = (pedidos_pdf == ["3003"] and c3["bajadas"] == 1
                                                    and c3["salteadas"] == 6 and c3["otro_tributo"] == 0)

    # 4. Verificador de pagos de Mercantil, sin clasificación previa
    d.CLASIFICACION.unlink()
    planilla = tmp / "Adicional Mercantil prueba.xlsx"
    libro = openpyxl.Workbook()
    h = libro.active
    h.append(["DIRECCION", "PADRÓN", "CUENTA CORRIENTE", "MONTO", "VENCIMIENTO", "COMENTARIOS", "FACTURA"])
    h.append(["PAGAMOS NOSOTROS"])
    h.append(["Calle 3001", 1, "3001"])
    h.append(["Calle 3002", 2, "3002"])  # en realidad es de Tributos
    h.append(["Calle 3004", 4, "3004"])
    h.append(["NO PAGAR o PAGAN LOS INQUILINOS"])
    libro.save(planilla)
    libro_, hoja, enc, cuentas = vp.leer_planilla(planilla)
    g.goto(d.START_URL)
    resultados = vp.revisar(g, "mercantil", {vp.sin_ceros(c) for c in cuentas.values()})
    vp.guardar(planilla, libro_, hoja, enc, cuentas, resultados)
    copia = openpyxl.load_workbook(sorted(tmp.glob("* - pagos *.xlsx"))[-1]).worksheets[0]
    columna = [c.value for c in copia[1]].index("Pago") + 1
    valores = {f: copia.cell(row=f, column=columna).value for f in (3, 4, 5)}
    print("Columna Pago:", valores)
    chequeos["4. verificador marca OJO solo la de Tributos"] = valores == {
        3: "Pago en fecha 02/12/2026",
        4: "Pago con atraso 21/10/2026 · OJO: la factura es de Tributos domiciliarios",
        5: "A vencer (vence 22/12/2026)"}
    chequeos["4. OJO en negrita"] = bool(copia.cell(row=4, column=columna).font.b)
    b.close()
s.shutdown()

# 5. Verificar (agregar) de Tributos no cuenta las de Mercantil
a.usar_tipo("tributos")
otras = a.de_otro_tributo()
chequeos["5. de_otro_tributo incluye las de Mercantil"] = {"3001", "3004"} <= otras and "3002" not in otras
chequeos["sin pestañas nuevas"] = not nuevas
chequeos["sin capturas de error"] = not capturas
print()
for k, v in chequeos.items():
    print(f"  {k}: {'ok' if v else 'FALLA'}")
print("RESULTADO:", "OK" if all(chequeos.values()) else "FALLA")
