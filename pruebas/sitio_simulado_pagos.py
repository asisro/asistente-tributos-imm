# Sitio simulado para el verificador de pagos: Mis cuentas (3 páginas de 5, título oculto en la celda), Gestionar
# cuenta, "Ver histórico de facturas" con la tabla como la real (títulos ocultos por celda, fecha de pago como botón
# submit, "A vencer" con botón "Pagar factura" que NO debe tocarse).
# Planilla tipo Contribución (ya tiene una columna PAGO) con: en fecha, con atraso, a vencer, cuenta con cero
# adelante, cuenta que no está, cuenta que está pero como Tributos, cuenta repetida, fila sin cuenta, una cuenta en
# la página 3 y la grilla "NO PAGAR" (no se revisa). Después se vuelve a correr sobre la copia: debe reusar la columna.
# Uso: python pruebas/sitio_simulado_pagos.py "<carpeta_del_proyecto>" "<carpeta_temporal>"
import shutil
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import openpyxl  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

import descargar_facturas_migf as d  # noqa: E402
import verificar_pagos_migf as vp  # noqa: E402

tmp = Path(sys.argv[2]) / "pagos"
shutil.rmtree(tmp, ignore_errors=True)
tmp.mkdir(parents=True)
capturas = []
d.volcar_pantalla = lambda page, etiqueta: capturas.append(etiqueta)

planilla = tmp / "Contribución prueba.xlsx"
libro = openpyxl.Workbook()
h = libro.active
h.title = "3° cuota 2026"
h.append(["Planilla de prueba"])  # título antes de los encabezados
h.append(["N°", "DIRECCIÓN", "PADRÓN", "CUENTA CORRIENTE", "MONTO", "VENCIMIENTO", "PAGO", "COMENTARIOS"])
for fila in [
    [1, "Calle 1", 11, "1001"],          # fila 3: en fecha
    [2, "Calle 2", 12, 1002],            # fila 4: con atraso (número, no texto)
    [3, "Calle 3", 13, "1003"],          # fila 5: a vencer
    [4, "Calle 4", 14, "01004"],         # fila 6: el sitio la muestra sin el cero
    [5, "Calle 5", 15, "1005"],          # fila 7: no está en Mis cuentas
    [6, "Calle 6", 16, "1006"],          # fila 8: está, pero como Tributos
    [7, "Calle 7", 17, "1007"],          # fila 9
    [8, "Calle 7 bis", 17, "1007"],      # fila 10: repetida
    [9, "Sin cuenta", 19, None],         # fila 11: sin cuenta -> vacía
    [10, "Calle 11", 20, "1011"],        # fila 12: está en la página 3
    [None, "NO PAGAR o PAGAN LOS PROP."],  # fila 13
    [11, "Calle 8", 18, "1008"],         # fila 14: grilla de abajo -> vacía
]:
    h.append(fila)
h["G3"] = "pagado"  # la columna PAGO original no se toca
libro.save(planilla)

# cuenta: (tipo, estado, fecha de pago, vencimiento)
SITIO = {
    "1001": ("CONTRIBUCION INMOBILIARIA", "Pago en fecha", "02/12/2026", "20/11/2026"),
    "1002": ("CONTRIBUCION INMOBILIARIA", "Pago con atraso", "21/10/2026", "20/09/2026"),
    "1003": ("CONTRIBUCION INMOBILIARIA", "A vencer", "", "22/12/2026"),
    "1004": ("CONTRIBUCION INMOBILIARIA", "Pago en fecha", "18/08/2026", "20/08/2026"),
    "1006": ("TRIBUTOS DOMICILIARIOS", "Pago en fecha", "01/12/2026", "05/12/2026"),
    "1007": ("CONTRIBUCION INMOBILIARIA", "Pago con atraso", "17/06/2026", "20/05/2026"),
    "1008": ("CONTRIBUCION INMOBILIARIA", "Pago en fecha", "21/04/2026", "20/04/2026"),
    "1009": ("TRIBUTOS DOMICILIARIOS", "A vencer", "", "28/12/2026"),
    "1010": ("CONTRIBUCION INMOBILIARIA", "Pago en fecha", "21/04/2026", "20/04/2026"),
    "1011": ("CONTRIBUCION INMOBILIARIA", "Pago en fecha", "03/12/2026", "20/11/2026"),
    "2001": ("CONTRIBUCION INMOBILIARIA", "Pago en fecha", "03/12/2026", "20/11/2026"),
}
datos = ",".join(f"['{c}','{t}','{e}','{f}','{v}']" for c, (t, e, f, v) in SITIO.items())
TD = '<td role="gridcell"><span class="ui-column-title">{t}</span>{v}</td>'
html = """<meta charset="utf-8"><form id="form1" method="post" action="/doc">
<div id="v1"><span>Mis cuentas</span><table><tbody id="form1:id_tabla_cuenta_data"></tbody></table>
<div id="form1:id_tabla_cuenta_paginator_bottom"></div></div>
<div id="v2" style="display:none"><button type="button" onclick="vista(3)">Ver histórico de facturas</button></div>
<div id="v3" style="display:none"><table role="grid"><thead id="form1:id_factura_cuenta_head"><tr>
<th>Nro. de documento</th><th>Tipo</th><th>Vencimiento</th><th>Límite de pago</th><th>Importe</th><th>Estado</th>
<th>Fecha de pago</th><th></th></tr></thead><tbody id="form1:id_factura_cuenta_data"></tbody></table></div></form>
<script>
var data=[DATOS], P=5, p=1, cur=null; window.pagar=0;
function td(t,v){ return '<td role="gridcell"><span class="ui-column-title">'+t+'</span>'+v+'</td>'; }
function vista(n){ v1.style.display=n==1?'block':'none'; v2.style.display=n==2?'block':'none';
 v3.style.display=n==3?'block':'none'; if(n==3) historico(); }
function historico(){
 let c=cur, fecha=c[3]?'<input type="submit" value="'+c[3]+'" class="link-boton" onclick="this.form.target=\\'_blank\\'; return true;">':'';
 let pagar=c[3]?'':'<button type="button" onclick="window.pagar++">Pagar factura</button>';
 let fila='<tr data-ri="0">'+td('Nro. de documento','<input type="submit" value="06-'+c[0]+'" onclick="this.form.target=\\'_blank\\'; return true;">')
  +td('Tipo','Factura')+td('Vencimiento',c[4])+td('Límite de pago',c[4])+td('Importe','$1,000.00')
  +td('Estado','<span class="bficon"></span>'+c[2])+'<td role="gridcell" class="center-colum-pc"><span class="ui-column-title">Fecha de pago</span>'+fecha+'</td>'
  +'<td>'+pagar+'<div class="ui-dialog"><span class="ui-dialog-title"></span>cargando</div></td></tr>';
 let vieja='<tr data-ri="1">'+td('Nro. de documento','<input type="submit" value="viejo">')+td('Tipo','Factura')
  +td('Vencimiento','01/01/2020')+td('Límite de pago','01/01/2020')+td('Importe','$1')+td('Estado','Pago en fecha')
  +td('Fecha de pago','<input type="submit" value="01/01/2020">')+'<td></td></tr>';
 document.getElementById('form1:id_factura_cuenta_data').innerHTML=fila+vieja;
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

    def responder(self):
        b = html.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    do_GET = do_POST = responder


s = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=s.serve_forever, daemon=True).start()
d.START_URL = f"http://127.0.0.1:{s.server_port}/"

ESPERADO = {
    3: "Pago en fecha 02/12/2026", 4: "Pago con atraso 21/10/2026", 5: "A vencer (vence 22/12/2026)",
    6: "Pago en fecha 18/08/2026", 7: vp.NO_FIGURA, 8: vp.NO_FIGURA, 9: "Pago con atraso 17/06/2026",
    10: "Pago con atraso 17/06/2026", 11: None, 12: "Pago en fecha 03/12/2026", 14: None,
}


def corrida(entrada, page):
    libro_, hoja, enc, cuentas = vp.leer_planilla(entrada)
    page.goto(d.START_URL)
    resultados = vp.revisar(page, "contribucion", {vp.sin_ceros(c) for c in cuentas.values()})
    vp.guardar(entrada, libro_, hoja, enc, cuentas, resultados)
    return enc, cuentas


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context()
    g = ctx.new_page()
    nuevas = []
    ctx.on("page", lambda pg: nuevas.append(pg))
    enc, cuentas = corrida(planilla, g)
    copia1 = sorted(tmp.glob("* - pagos *.xlsx"))[-1]
    pagar = g.evaluate("window.pagar")
    # segunda corrida sobre la copia: debe reusar la columna "Pago" (no agregar otra)
    shutil.copy(copia1, tmp / "entrada2.xlsx")
    corrida(tmp / "entrada2.xlsx", g)
    b.close()
s.shutdown()

print("\nFila de encabezados:", enc, " cuentas leídas:", cuentas)
h1 = openpyxl.load_workbook(copia1).worksheets[0]
col = [c.value for c in h1[2]].index("Pago") + 1
obtenido = {f: h1.cell(row=f, column=col).value for f in ESPERADO}
print("Columna 'Pago':", h1.cell(row=2, column=col).column_letter, "| comentario:", bool(h1.cell(row=2, column=col).comment))
for f in ESPERADO:
    marca = "ok" if obtenido[f] == ESPERADO[f] else f"FALLA (esperado {ESPERADO[f]!r})"
    print(f"  fila {f}: {obtenido[f]!r}  {marca}")
original = openpyxl.load_workbook(planilla).worksheets[0]
h2 = openpyxl.load_workbook(sorted(tmp.glob("entrada2 - pagos *.xlsx"))[-1]).worksheets[0]
encabezados2 = [c.value for c in h2[2]]
chequeos = {
    "valores": obtenido == ESPERADO,
    "columna nueva al final (I)": col == 9,
    "PAGO original intacta": h1["G3"].value == "pagado" and h1["G2"].value == "PAGO",
    "planilla original sin cambios": [c.value for c in original[2]][-1] == "COMENTARIOS",
    "2a corrida reusa la columna": encabezados2.count("Pago") == 1 and len(encabezados2) == 9,
    "nunca tocó Pagar factura": pagar == 0,
    "sin pestañas nuevas": not nuevas,
    "sin capturas de error": not capturas,
}
for k, v in chequeos.items():
    print(f"  {k}: {'ok' if v else 'FALLA'}")
print("RESULTADO:", "OK" if all(chequeos.values()) else "FALLA")
