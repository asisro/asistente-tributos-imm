# "Mis cuentas" simulada con 3 páginas, tacho y diálogo de confirmación. No toca el sitio real.
import sys, shutil
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import eliminar_cuentas_migf as e
import descargar_facturas_migf as d
from playwright.sync_api import sync_playwright
tmp = e.RESULTADOS.__class__(sys.argv[2]) / "res9"; shutil.rmtree(tmp, ignore_errors=True)
import agregar_cuentas_migf as a
a.RESULTADOS, e.REGISTRO = tmp, tmp / "elim.csv"
e.volcar_pantalla = lambda *x: None
html = """<span>Mis cuentas</span><table><tbody id="form1:id_tabla_cuenta_data"></tbody></table>
<div id="form1:id_tabla_cuenta_paginator_bottom"></div>
<div id="aviso"></div><div class="ui-dialog" id="old" style="display:none">¿quitar esta cuenta?<button>Confirmar</button></div>
<div class="ui-dialog" id="dlg" style="display:none">¿Estás seguro de que deseas quitar esta cuenta?<button onclick="dlg.style.display='none'">Cancelar</button><button onclick="ok()">Confirmar</button></div>
<script>
var data=[]; for(let i=0;i<25;i++) data.push(1000+i); var P=10,p=1,sel=null;
function draw(){
 let T=Math.max(1,Math.ceil(data.length/P)); if(p>T)p=T;
 document.querySelector('tbody').innerHTML=data.slice((p-1)*P,p*P).map(c=>`<tr><td>${c}</td><td>CONTRIBUCION INMOBILIARIA</td><td>PADRON ${c+5000} UNIDAD 1</td><td><button>Gestionar cuenta</button><button onclick="sel=${c};old.style.display=sel%2?'block':'none';dlg.style.display='block'">Quitar cuenta</button></td></tr>`).join('');
 let h=''; for(let n=1;n<=T;n++) h+=`<a href="#" class="ui-paginator-page ${n==p?'ui-state-active':''}" onclick="p=${n};draw();return false">${n}</a>`;
 h+=`<a href="#" class="ui-paginator-next ${p==T?'ui-state-disabled':''}" onclick="p++;draw();return false">&gt;</a>`;
 document.querySelector('[id$=paginator_bottom]').innerHTML=h;
}
function ok(){ old.style.display='block'; setTimeout(()=>{ if(sel!=1010){data=data.filter(c=>c!=sel); aviso.innerHTML='<strong>La cuenta se ha quitado con éxito.</strong>';} draw()},300) }
draw();
</script>"""
def mk(c, padron=None): return {"fila": c, "direccion": "x", "cuenta": str(c), "padron": str(padron or c + 5000)}
with sync_playwright() as pw:
    b = pw.chromium.launch(); g = b.new_page(); g.set_content(html)
    e.volver_a_cuentas = lambda page: page.evaluate("p=1;dlg.style.display='none';old.style.display='none';aviso.innerHTML='';draw()")
    pend = {str(c): mk(c) for c in (1003, 1009, 1010, 1011, 1024)}
    pend["1015"] = mk(1015, padron=1)   # padrón que no coincide
    pend["4444"] = mk(4444)             # no existe
    e.eliminar(g, pend)
    print("quedan:", g.evaluate("data"))
    b.close()
print(e.REGISTRO.read_text(encoding="utf-8-sig"))
import csv
estados = {r["cuenta"]: r["estado"] for r in csv.DictReader(e.REGISTRO.open(encoding="utf-8-sig"), delimiter=";")}
esperado = {"1003": "eliminada", "1009": "eliminada", "1010": "revisar", "1011": "eliminada",
            "1015": "no se quitó", "1024": "eliminada", "4444": "no encontrada"}
print("RESULTADO:", "OK" if estados == esperado else f"FALLA {estados}")
