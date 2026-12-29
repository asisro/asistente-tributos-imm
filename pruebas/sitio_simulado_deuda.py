# Sitio simulado de "Consulta de Deuda Web" (armado con las capturas y el HTML del sitio real, 2026-12-21):
# el botón es <button class="boton-siguiente"><span><i class="fa fa-arrow-right"></i></span> Siguiente</button>: el ícono
# de Font Awesome entra en el nombre accesible ("\uf061 Siguiente"); los SI/NO son <label><input type=radio>SI</label>.
# login simulado (redirige solo a los 3 s, como si la persona iniciara sesión), y el asistente de 4 etapas en una
# sola página (las etapas ocultas siguen en el HTML, con sus propios "SI" y "Siguiente", para comprobar que se
# usa solo lo visible): Consentimiento (NO/SI) -> Datos de la persona (Titular despliega los datos y el
# "N° de cuenta") -> Términos y condiciones (NO/SI, "Anterior") -> Datos de la cuenta (Deuda por tributo con rótulo
# VENCIDA / A VENCER) -> "Para consultar otra cuenta presione aquí".
# Cuentas: 844562 deuda de hace ~295 días; 1001 deuda de hace 20 días; 1002 sin deuda; 1003 vencida vieja + a vencer;
# 1004 solo "a vencer" (con Desde viejo: no debe contar); 9999 inexistente (mensaje de error en la etapa 2).
# Uso: python pruebas/sitio_simulado_deuda.py "<carpeta_del_proyecto>" "<carpeta_temporal>"
import shutil
import sys
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import openpyxl  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

import consultar_deuda_migf as cd  # noqa: E402
import descargar_facturas_migf as d  # noqa: E402

tmp = Path(sys.argv[2]) / "deuda"
shutil.rmtree(tmp, ignore_errors=True)
tmp.mkdir(parents=True)
capturas = []
d.volcar_pantalla = lambda page, etiqueta: capturas.append(etiqueta)
cd.RESULTADOS = tmp / "resultados"
hoy = date.today()
f = lambda dias: (hoy - timedelta(days=dias)).strftime("%d/%m/%Y")  # noqa: E731


def fila(desde, hasta, deuda, multas, recargos, total):
    return (f"<tr><td>{desde}</td><td>{hasta}</td><td>{deuda}</td><td>{multas}</td><td>{recargos}</td>"
            f"<td>{total}</td></tr>")


def tabla(rotulo, filas):
    return (f'<span class="label label-info">{rotulo}</span><div class="table-responsive"><table class="table">'
            '<thead><tr><th>Desde <i class="fa fa-sort"></i></th><th>Hasta</th><th>Deuda</th><th>Multas</th>'
            f'<th>Recargos</th><th>TOTAL</th></tr></thead><tbody>{"".join(filas)}</tbody></table></div>')


CUENTAS = {
    "844562": ("TRIBUTOS DOMICILIARIOS", "(7656) AV EJEMPLO 2487 /103 PADRON 87577",
               tabla("VENCIDA", [fila(f(295), f(-10), "$5,788.39", "$712.76", "$170.00", "$6,671.15")])),
    "1001": ("CONTRIBUCION INMOBILIARIA", "CALLE FICTICIA 1 PADRON 11",
             tabla("VENCIDA", [fila(f(20), f(-40), "$1,000.00", "$0.00", "$0.00", "$1,000.00")])),
    "1002": ("TRIBUTOS DOMICILIARIOS", "CALLE FICTICIA 2 PADRON 12",
             '<p class="sin-deuda">La cuenta no registra deuda.</p>'),
    "1003": ("TRIBUTOS DOMICILIARIOS", "CALLE FICTICIA 3 PADRON 13",
             tabla("VENCIDA", [fila(f(120), f(60), "$100.00", "$10.00", "$5.00", "$115.00"),
                               fila(f(90), f(30), "$200.00", "$20.00", "$10.00", "$230.00")])
             + tabla("A VENCER", [fila(f(5), f(-55), "$300.00", "$0.00", "$0.00", "$300.00")])),
    "1004": ("TRIBUTOS DOMICILIARIOS", "CALLE FICTICIA 4 PADRON 14",
             tabla("A VENCER", [fila(f(200), f(-30), "$50.00", "$0.00", "$0.00", "$50.00")])),
    # Como la real 5159798: VENCIDA sin fechas Desde/Hasta.
    "1005": ("TRIBUTOS DOMICILIARIOS", "CALLE FICTICIA 5 PADRON 15",
             tabla("VENCIDA", [fila("", "", "$50.00", "$0.00", "$0.00", "$50.00")])),
}

ASISTENTE = """<!doctype html><html><head><meta charset="utf-8"><title>Consulta de Deuda Web</title>
<style>.paso{display:none}.paso.activo{display:block}.label{background:#5bc0de;color:#fff;padding:2px 6px}
.fa-arrow-right::before{content:"\\f061"}</style></head>
<body><h1>Consulta de Deuda Web</h1><div class="usuario">Persona de Prueba</div>
<ul class="etapas"><li>Consentimiento Informado</li><li>Datos de la persona</li><li>Términos y condiciones</li>
<li>Datos de la cuenta</li></ul><p class="obligatorios">Los campos indicados con * son obligatorios</p>
<div id="p1" class="paso activo"><h3>Cláusula de consentimiento informado</h3><p>De conformidad con la Ley...</p>
 <label>Acepto los términos: *</label>
 <div class="radio"><label><input type="radio" name="c1" id="c1no">NO</label></div>
 <div class="radio"><label><input type="radio" name="c1" id="c1si">SI</label></div>
 <div class="error" id="e1" style="display:none">Debe aceptar los términos</div>
 <button type="submit" class="btn btn-default btn-primary boton-siguiente" onclick="paso1();return false;"><span><i class="fa fa-arrow-right"></i></span> Siguiente</button></div>
<div id="p2" class="paso"><h3>Tipo de solicitante</h3>
 <label>Seleccione responsable: *</label>
 <input type="radio" name="r" id="rt" onclick="titular()"><label for="rt">Titular</label>
 <input type="radio" name="r" id="rr"><label for="rr">Representante del titular</label>
 <div id="datos"></div>
 <div class="ui-messages-error" id="e2" style="display:none"></div>
 <button type="submit" class="btn btn-default btn-primary boton-siguiente-paso1" onclick="paso2();return false;"><span><i class="fa fa-arrow-right"></i></span> Siguiente</button></div>
<div id="p3" class="paso"><h3>Términos y condiciones generales de la consulta de deuda web</h3><p>A) La deuda...</p>
 <label>Acepto los términos: *</label>
 <div class="radio"><label><input type="radio" name="c3" id="c3no">NO</label></div>
 <div class="radio"><label><input type="radio" name="c3" id="c3si">SI</label></div>
 <a href="#" onclick="ir(2);return false">Anterior</a>
 <button type="submit" class="btn btn-default btn-primary boton-siguiente" onclick="paso3();return false;"><span><i class="fa fa-arrow-right"></i></span> Siguiente</button></div>
<div id="p4" class="paso"></div>
<script>
const CUENTAS = __CUENTAS__;
function ir(n){ document.querySelectorAll('.paso').forEach(p=>p.classList.remove('activo'));
  document.getElementById('p'+n).classList.add('activo'); }
function tarde(fn){ setTimeout(fn, 400); }   // como el AJAX del sitio
function paso1(){ if(!document.getElementById('c1si').checked){document.getElementById('e1').style.display='block';return;}
  tarde(()=>ir(2)); }
// Como el sitio real: el AJAX de "Titular" AGREGA los datos y el campo (antes no existen); las etiquetas no
// están enlazadas a su campo (sin for=), cada una en su columna.
function titular(){ tarde(()=>{ document.getElementById('datos').innerHTML =
  '<fieldset><legend>Datos de identificación del titular</legend><div class="row"><div class="col-sm-3">' +
  '<label class="obligatorio labels">Documento:</label></div><div class="col-sm-9"><input value="1234567" disabled></div></div>' +
  '</fieldset><fieldset><legend>Datos de la cuenta a consultar</legend><div class="row"><div class="col-sm-3">' +
  '<label class="labels obligatorio">Nº de cuenta:</label></div><div class="col-sm-7"><input id="cta" type="text" ' +
  'class="form-control" placeholder="Introduzca el número de cuenta" maxlength="8"></div></div></fieldset>'; }); }
function paso2(){ const cta=document.getElementById('cta'), c=cta ? cta.value.trim() : '', e=document.getElementById('e2');
  if(!CUENTAS[c]){ tarde(()=>{e.innerText='La cuenta '+c+' no existe o no es válida.'; e.style.display='block';}); return; }
  e.style.display='none'; window.cuenta=c; tarde(()=>ir(3)); }
function paso3(){ if(!document.getElementById('c3si').checked) return;
  const [tipo, desc, deuda] = CUENTAS[window.cuenta];
  document.getElementById('p4').innerHTML = '<h3>Datos de la cuenta a consultar</h3>' +
   '<div><label for="n4">Nº de cuenta: *</label><input id="n4" disabled value="'+window.cuenta+'"></div>' +
   '<div><label for="t4">Tipo de cuenta:</label><input id="t4" disabled value="'+tipo+'"></div>' +
   '<div><label for="d4">Descripción de la cuenta:</label><textarea id="d4" disabled>'+desc+'</textarea></div>' +
   '<h3>Deuda por tributo</h3>' + deuda +
   '<p><i>Multa y recargos calculados al: __HOY__</i></p>' +
   '<p>Para consultar otra cuenta presione <a href="/asistente">aquí</a></p>';
  tarde(()=>ir(4)); }
</script></body></html>"""

LOGIN = """<!doctype html><html><head><meta charset="utf-8"></head><body><h2>ID Uruguay (simulado)</h2>
<input type="text" name="u"><input type="password" name="p">
<script>setTimeout(()=>{document.cookie='sesion=1;path=/'; location.href='/asistente';}, 3000);</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *x):
        pass

    def do_GET(self):
        if self.path.startswith("/asistente") and "sesion=1" in (self.headers.get("Cookie") or ""):
            import json
            cuerpo = ASISTENTE.replace("__CUENTAS__", json.dumps(CUENTAS)).replace("__HOY__", hoy.strftime("%d/%m/%Y"))
        elif self.path.startswith("/asistente"):
            self.send_response(302)
            self.send_header("Location", "/login")
            self.end_headers()
            return
        else:
            cuerpo = LOGIN
        b = cuerpo.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)


planilla = tmp / "Tributos prueba.xlsx"
libro = openpyxl.Workbook()
h = libro.active
h.title = "DICIEMBRE"
h.append(["DIRECCIÓN", "PADRÓN", "CUENTA CORRIENTE", "MONTO", "VENCIMIENTO", "COMENTARIOS", "FACTURA"])
h.append(["PAGAMOS NOSOTROS"])
for fila_ in [["Av Ejemplo 2487 ap 103", "87577", "844562"],   # fila 3: más de 50 días
              ["Calle Ficticia 1", "11", "1001"],               # fila 4: reciente
              ["Calle Ficticia 2", "12", "01002"],              # fila 5: sin deuda (con cero adelante)
              ["Calle Ficticia 3", "13", "1003"],               # fila 6: vencida vieja + a vencer
              ["Calle Ficticia 4", "14", "1004"],               # fila 7: solo a vencer
              ["Calle Ficticia 9", "19", "9999"],               # fila 8: no existe
              ["Calle Ficticia 1 bis", "11", "1001"],           # fila 9: repetida (se consulta una vez)
              ["NO PAGAR o PAGAN LOS INQUILINOS"],
              ["Calle de abajo", "20", "5555"]]:                # no se consulta
    h.append(fila_)
libro.save(planilla)

# Formato de la planilla real "Tributos a revisar si esta pagando inquilino": encabezado en la fila 1, columnas
# "Fecha de control" y "¿Pagó? / deuda" ya existentes (se completan ahí, sin agregar otra), y más pestañas.
planilla2 = tmp / "Tributos a revisar.xlsx"
libro = openpyxl.Workbook()
h = libro.active
h.title = "A controlar"
h.append(["Dirección (tributos)", "Cuenta corriente", "Padrón", "Dirección (control de pagos)",
          "Comentario de la planilla de tributos", "Observación", "Fecha de control", "¿Pagó? / deuda", "Fila en tributos"])
h.append(["Av Ejemplo 2487 ap 103", "844562", "87577", "AV EJEMPLO 2487/103", None, None, None, None, 172])
h.append(["Calle Ficticia 2", "1002", "12", "CALLE FICTICIA 2", "comentario", None, None, None, 173])
h.append(["Calle Ficticia 1", "1001", "11", "CALLE FICTICIA 1", None, None, None, None, 174])
h.append(["Calle Ficticia 9", "9999", "19", "CALLE FICTICIA 9", None, "nota previa", None, None, 175])
libro.create_sheet("Ya paga el inquilino").append(["Cuenta corriente", "7777"])
libro.save(planilla2)

s = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=s.serve_forever, daemon=True).start()
cd.URL = f"http://127.0.0.1:{s.server_port}/asistente"
fallas = []


def control(cond, texto):
    print(("OK   " if cond else "FALLA") + " " + texto)
    if not cond:
        fallas.append(texto)


with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page()
    cd.ir_a(page, cd.URL)
    cd.esperar_inicio(page)  # pasa por el login simulado
    libro_, hoja, enc, cuentas = cd.leer_planilla(planilla)
    pedidas = list(dict.fromkeys(cd.sin_ceros(c) for c in cuentas.values()))
    control(pedidas == ["844562", "1001", "1002", "1003", "1004", "9999"], f"cuentas a consultar {pedidas}")
    res = cd.consultar(page, pedidas)
    salida = cd.guardar_planilla(planilla, libro_, hoja, enc, cuentas, res)
    libro2, hoja2, enc2, cuentas2 = cd.leer_planilla(planilla2)
    control(list(cuentas2.values()) == ["844562", "1002", "1001", "9999"], f"planilla real: cuentas {cuentas2}")
    salida3 = cd.guardar_planilla(planilla2, libro2, hoja2, enc2, cuentas2,
                                  {c: res[c] for c in ("844562", "1002", "1001", "9999")})
    # Segunda vuelta con cuentas a mano (también prueba que "aquí" vuelve al principio varias veces)
    res2 = cd.consultar(page, ["1002", "844562", "1005"])
    salida2 = cd.guardar_cuentas(["1002", "844562", "1005"], res2)
    b.close()

# Corrida completa como la hace la ventana: proceso aparte por migf.py, navegador con perfil propio (temporal).
import os, subprocess  # noqa: E402,E401
proyecto = Path(sys.argv[1])
entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "MIGF_DEUDA_URL": cd.URL, "MIGF_NAVEGADOR": "chromium",
           "MIGF_PERFIL": str(tmp / "perfil")}
proc = subprocess.run([sys.executable, str(proyecto / "migf.py"), "deuda", "cuentas", "1002,844562"], env=entorno,
                      capture_output=True, text=True, encoding="utf-8", timeout=300, cwd=str(proyecto))
marca = [l for l in proc.stdout.splitlines() if l.startswith("@@DEUDA ")]
import json as _json  # noqa: E402
ruta_cli = Path(_json.loads(marca[-1][8:])["ruta"]) if marca else None
control(proc.returncode == 0 and ruta_cli and ruta_cli.exists() and "OK 844562: $6,671.15 desde" in proc.stdout,
        f"migf.py deuda cuentas (código {proc.returncode}) -> {ruta_cli}")
if ruta_cli and ruta_cli.exists() and ruta_cli.parent == proyecto / "resultados":
    ruta_cli.unlink()  # no dejar archivos de prueba en resultados del proyecto
if proc.returncode:
    print(proc.stdout[-2000:])
s.shutdown()

clases = {c: r[1] for c, r in res.items()}
control(clases == {"844562": "atrasada", "1001": "reciente", "1002": "sin deuda", "1003": "atrasada",
                   "1004": "sin deuda", "9999": "error"}, f"clases {clases}")
control(res["844562"][0] == f"$6,671.15 desde {f(295)} (295 días)", res["844562"][0])
control(res["1001"][0].endswith(f"desde {f(20)} (20 días)"), res["1001"][0])
control(res["1003"][0] == f"$345.00 desde {f(120)} (120 días)", f"1003 suma lo vencido, no lo a vencer: {res['1003'][0]}")
control(res["1004"][0] == "Sin deuda", f"1004 solo a vencer: {res['1004'][0]}")
control("no existe" in res["9999"][0], f"9999: {res['9999'][0]}")
control(res["844562"][2][0]["tipo"] == "TRIBUTOS DOMICILIARIOS" and "PADRON 87577" in res["844562"][2][0]["descripcion"],
        "lee tipo y descripción")
control([r[1] for r in res2.values()] == ["sin deuda", "atrasada", "reciente"], "segunda vuelta (cuentas a mano)")
control(res2["1005"][0] == "$50.00" and "sin fecha" in cd.observacion(res2["1005"]), f"1005 sin fechas: {res2['1005'][0]}")

hs = openpyxl.load_workbook(salida)
h1 = hs.worksheets[0]
col = [c.value for c in h1[1]].index("Deuda") + 1
valores = {r: h1.cell(r, col).value for r in range(3, 12)}
control(valores[3].startswith("$6,671.15 desde") and valores[5] == "Sin deuda" and valores[9] == valores[4]
        and valores[11] is None and valores[10] is None, f"columna Deuda {valores}")
control(h1.cell(3, col).fill.fgColor.rgb.endswith("FFC7CE"), "color rojo para más de 50 días")
det = hs["Detalle deuda"]
filas_det = [[c.value for c in r] for r in det.iter_rows(min_row=2)]
control(len([r for r in filas_det if r[0] == "1003"]) == 3 and [r[11] for r in filas_det if r[0] == "1003"] == ["Sí", "Sí", "No"],
        "detalle de 1003 (2 vencidas + 1 a vencer)")
control(filas_det[0][9] == 6671.15 and filas_det[0][4] is not None, f"importe y fecha como números: {filas_det[0]}")
control(" - deuda " in salida.name and planilla.exists(), f"copia {salida.name}; la original sigue igual")
r2 = openpyxl.load_workbook(salida2)["Resumen"]
control([c.value for c in r2[2]][:1] == ["1002"] and r2.cell(3, 4).value.startswith("$6,671.15"), "resultado de cuentas a mano")
h3 = openpyxl.load_workbook(salida3)
a3 = h3.worksheets[0]
control(a3.max_column == 9 and [a3.cell(r, 8).value for r in (2, 3, 4)] == [res["844562"][0], "Sin deuda", res["1001"][0]],
        f"planilla real: completa «¿Pagó? / deuda» sin agregar columna {[a3.cell(r, 8).value for r in (2, 3, 4)]}")
control(a3.cell(5, 8).value == "No se pudo consultar" and a3.cell(5, 6).value.startswith("nota previa · La cuenta 9999")
        and a3.cell(2, 6).value is None, f"Observación: {[a3.cell(r, 6).value for r in (2, 3, 4, 5)]}")
control(all(a3.cell(r, 7).value is not None and a3.cell(r, 7).value.date() == date.today() for r in (2, 3, 4)),
        "planilla real: anota la Fecha de control")
control(a3.cell(3, 5).value == "comentario" and h3.sheetnames == ["A controlar", "Ya paga el inquilino", "Detalle deuda"],
        f"planilla real: lo demás intacto {h3.sheetnames}")
control(not capturas or all(c.startswith("error_deuda_") for c in capturas), f"capturas: {capturas}")

print("RESULTADO:", "OK" if not fallas else f"FALLA ({len(fallas)})")
