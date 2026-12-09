#!/usr/bin/env python3
"""
Descarga de facturas desde "Mi gestión de facturas" (mi.montevideo.gub.uy/app/migf/),
con acceso por ID Uruguay.

Instalación (una sola vez):
    pip install playwright
    playwright install chromium

Uso:
    python descargar_facturas_migf.py abrir       # abre "Mis cuentas" para navegar a mano
    python descargar_facturas_migf.py explorar    # 1.ª vez: mapea "Mis cuentas" y la pantalla de cada cuenta
    python descargar_facturas_migf.py descargar   # recorre las cuentas e intenta descargar los PDF
    python descargar_facturas_migf.py descargar "TRIBUTOS DOMICILIARIOS"   # solo ese tipo de cuenta
Cada PDF se guarda en facturas_descargadas/<Tipo de cuenta>/.
El filtro compara con la columna "Tipo de cuenta"; acepta parte del nombre y no distingue
mayúsculas ni tildes.

Usuario y contraseña (opcionales; si no se definen, se escriben a mano en la ventana):
    set IDUY_USER=su_documento_o_correo
    set IDUY_PASS=su_contraseña
El código del correo (y cualquier CAPTCHA) lo resuelve usted en la ventana; el script espera.

Seguridad: el script NUNCA hace clic en el botón de eliminar cuenta (tacho) ni en
elementos con texto eliminar/borrar/quitar/agregar/pagar/generar/avisos, y rechaza cualquier diálogo de confirmación.
"""
import json
import re
import os
import sys
import traceback
import unicodedata
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Error as PWError
from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

START_URL = "https://mi.montevideo.gub.uy/app/migf/"
# Junto al .exe cuando está empaquetado; junto al script en caso contrario
BASE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
PERFIL = BASE / "perfil_navegador"
SALIDA = BASE / "facturas_descargadas"
EXPLORACION = BASE / "exploracion"
DETENER = BASE / "detener.flag"  # lo crea la interfaz gráfica para pedir que se frene entre cuenta y cuenta


def navegador_cerrado(error):
    """¿El error se debe a que el usuario cerró la ventana del navegador?"""
    return type(error).__name__ == "TargetClosedError" or "has been closed" in str(error)


def ejecutar(principal):
    """Corre el programa. Si se cierra el navegador o se interrumpe, avisa en vez de mostrar un error."""
    try:
        principal()
    except KeyboardInterrupt:
        print()
        print(">> Proceso cancelado por el usuario.")
    except Exception as e:
        if navegador_cerrado(e):
            print()
            print(">> Proceso cancelado: se cerró el navegador antes de terminar. "
                  "Lo ya hecho quedó registrado; se puede volver a ejecutar.")
            return
        traceback.print_exc()
        print()
        print("!! Error inesperado (detalle arriba).")
        sys.exit(1)


def detener_pedido():
    return DETENER.exists()


def lanzar_navegador(p, **opciones):
    """Abre el navegador con el perfil guardado. Empaquetado usa el Microsoft Edge de Windows
    (no hace falta instalar nada); con Python usa el Chromium de Playwright.
    MIGF_NAVEGADOR=msedge|chrome|chromium lo cambia."""
    DETENER.unlink(missing_ok=True)
    canal = os.environ.get("MIGF_NAVEGADOR") or ("msedge" if getattr(sys, "frozen", False) else "chromium")
    if canal != "chromium":
        try:
            return p.chromium.launch_persistent_context(str(PERFIL), headless=False, channel=canal, **opciones)
        except PWError as e:
            print(f">> No se pudo abrir {canal} ({str(e).splitlines()[0]}); se prueba con Chromium.")
    return p.chromium.launch_persistent_context(str(PERFIL), headless=False, **opciones)

PATRON_DESCARGA = re.compile(r"(factura|duplicado|descargar|imprimir|pdf|ver)", re.I)
PATRON_PROHIBIDO = re.compile(r"(elimin|borrar|quitar|agregar|cerrar sesi|pagar|pago|generar|aviso)", re.I)
BOTON_HISTORICO = re.compile(r"hist[oó]rico de facturas", re.I)
ESPERA_MANUAL_MS = 5 * 60 * 1000
MAX_FALLOS_SEGUIDOS = 3


def sello():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def completar_credenciales(page):
    usuario, clave = os.getenv("IDUY_USER"), os.getenv("IDUY_PASS")
    if not (usuario and clave):
        print(">> Sin IDUY_USER/IDUY_PASS: ingrese usuario y contraseña en la ventana.")
        return
    try:
        page.locator("input[type='password']").first.wait_for(timeout=15000)
        page.locator(
            "input[type='text']:visible, input[type='email']:visible, input:not([type]):visible"
        ).first.fill(usuario)
        page.locator("input[type='password']").first.fill(clave)
        page.keyboard.press("Enter")
    except PWTimeout:
        print(">> No se detectó formulario de login (¿sesión ya iniciada?).")


def esperar_login_completo(page):
    print(">> Ingrese el código recibido por correo en la ventana. Esperando...")
    page.wait_for_load_state("networkidle")  # deja que termine la redirección a ID Uruguay
    # Tras el login se puede volver a cualquier página de la Intendencia, no solo a la de facturas.
    page.wait_for_url(
        re.compile(r"^https://([\w-]+\.)?montevideo\.gub\.uy/"), timeout=ESPERA_MANUAL_MS
    )
    page.wait_for_load_state("networkidle")
    print(">> Login completo. Abriendo la lista de servicios...")
    page.goto(START_URL)
    page.get_by_text("Mis cuentas").first.wait_for(timeout=60000)
    page.wait_for_load_state("networkidle")


def volcar_pantalla(page, etiqueta):
    EXPLORACION.mkdir(exist_ok=True)
    s = sello()
    page.screenshot(path=str(EXPLORACION / f"{etiqueta}_{s}.png"), full_page=True)
    (EXPLORACION / f"{etiqueta}_{s}.html").write_text(page.content(), encoding="utf-8")
    elementos = page.eval_on_selector_all(
        "a, button, [role='button'], table",
        "els => els.map(e => ({tag: e.tagName, texto: (e.innerText||'').trim().slice(0,160),"
        " href: e.href || null, id: e.id || null, clase: e.className || null,"
        " titulo: e.title || e.getAttribute('aria-label') || null}))",
    )
    (EXPLORACION / f"{etiqueta}_{s}.json").write_text(
        json.dumps(elementos, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def normalizar(texto):
    """Minúsculas, sin tildes y con espacios simples, para comparar tipos de cuenta."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sin_tildes.lower().split())


def carpeta_tipo(tipo):
    """Carpeta de salida con el nombre del tipo de cuenta, sin caracteres inválidos en Windows."""
    nombre = re.sub(r'[<>:"/\|?*\x00-\x1f]+', "-", " ".join(tipo.split())).strip(" .")
    carpeta = SALIDA / (nombre or "SIN TIPO")
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def filas_cuentas(page):
    return page.locator("[id$='id_tabla_cuenta_data'] > tr").filter(has=page.locator("td button"))


def paginador(page):
    return page.locator("[id$='id_tabla_cuenta_paginator_bottom']")


def cambiar_pagina(page, boton):
    """Clic en un botón del paginador y espera a que la tabla muestre otras filas."""
    antes = filas_cuentas(page).first.inner_text()
    boton.click()
    for _ in range(120):  # hasta ~60 s
        page.wait_for_timeout(500)
        if filas_cuentas(page).first.inner_text() != antes:
            return
    volcar_pantalla(page, "error_paginador")
    raise RuntimeError("La tabla de cuentas no cambió de página.")


def pagina_actual(page):
    activa = paginador(page).locator(".ui-paginator-page.ui-state-active")
    return int(activa.inner_text()) if activa.count() else 1


def ir_a_pagina(page, numero):
    """El paginador solo muestra algunos números: se salta al más cercano hasta llegar."""
    while pagina_actual(page) != numero:
        botones = paginador(page).locator(".ui-paginator-page")
        visibles = [int(t) for t in botones.all_inner_texts()]
        destino = min(visibles, key=lambda n: abs(n - numero))
        if destino == pagina_actual(page):  # esa página ya no existe
            break
        cambiar_pagina(page, botones.nth(visibles.index(destino)))


def listar_cuentas(page):
    """Recorre todas las páginas de "Mis cuentas". Devuelve (página, cuenta, tipo) por fila."""
    cuentas = []
    filas_cuentas(page).first.wait_for(timeout=60000)
    while True:
        numero = pagina_actual(page)
        for fila in filas_cuentas(page).all():
            celdas = [c.strip() for c in fila.locator("td").all_inner_texts()]
            cuentas.append((numero, celdas[0], celdas[1]))
        siguiente = paginador(page).locator(".ui-paginator-next:not(.ui-state-disabled)")
        if not siguiente.count():
            return cuentas
        cambiar_pagina(page, siguiente)


def volver_a_cuentas(page):
    page.goto(START_URL)
    page.get_by_text("Mis cuentas").first.wait_for(timeout=60000)
    page.wait_for_load_state("networkidle")


def esperar_pantalla(page, elemento, etiqueta):
    """El sitio muestra un indicador de carga: se espera a que aparezca algo propio de la
    pantalla siguiente. Si no aparece, deja captura para diagnosticar."""
    try:
        elemento.first.wait_for(timeout=60000)
    except PWTimeout:
        volcar_pantalla(page, f"error_{etiqueta}")
        raise
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1000)


def abrir_cuenta(page, fila):
    """Clic en el engranaje. El tacho ("Quitar cuenta") no se usa."""
    fila.get_by_role("button", name="Gestionar cuenta").click()
    esperar_pantalla(page, control_historico(page), "gestionar_cuenta")


def control_historico(page):
    return page.get_by_role("button", name=BOTON_HISTORICO).or_(
        page.get_by_role("link", name=BOTON_HISTORICO)
    )


def explorar(page):
    volcar_pantalla(page, "mis_cuentas")
    n = filas_cuentas(page).count()
    print(f">> {n} cuentas detectadas.")
    if n:
        fila = filas_cuentas(page).first
        print(f">> Abriendo la primera cuenta: {fila.inner_text()[:80]!r}")
        abrir_cuenta(page, fila)
        volcar_pantalla(page, "gestionar_cuenta")
        abrir_historico(page)
        volcar_pantalla(page, "historico_facturas")
    print(f">> Exploración guardada en {EXPLORACION}.")


def abrir_historico(page):
    """Desde 'Gestionar cuenta', abre únicamente 'Ver histórico de facturas'."""
    control_historico(page).first.click()
    page.wait_for_timeout(1000)
    esperar_pantalla(page, enlace_factura(page), "historico_facturas")


def enlace_factura(page):
    """Control del "Nro. de documento" en la primera fila del histórico. Se ve como enlace pero
    no es necesariamente un <a>. Solo mira la primera celda, lejos del botón "Pagar factura"."""
    celda = page.locator("[id$='id_factura_cuenta_data'] > tr").first.locator("td").first
    return celda.locator("a, input:not([type='hidden']), button, [onclick]").first


def guardar_factura(page, enlace, destino_base):
    """Hace clic en el Nro. de documento y guarda el PDF. El sitio envía un formulario y muestra
    la respuesta en el visor de una pestaña nueva, así que el PDF se toma de la respuesta del
    servidor antes de que llegue al visor (volver a pedir la URL no devuelve el PDF)."""
    ctx = page.context
    pdfs, nuevas = [], []

    def interceptar(route):
        if route.request.resource_type != "document":
            route.fallback()
            return
        resp = route.fetch()
        cuerpo = resp.body()
        if cuerpo.startswith(b"%PDF"):
            pdfs.append(cuerpo)
            route.fulfill(status=204)  # ya lo tenemos: no hace falta abrir el visor
        else:
            route.fulfill(response=resp)

    def pestana_nueva(p):
        nuevas.append(p)

    ctx.route("**/*", interceptar)
    ctx.on("page", pestana_nueva)
    try:
        enlace.click()
        for _ in range(120):                    # hasta ~60 s
            if pdfs:
                break
            page.wait_for_timeout(500)
        if pdfs:
            destino = destino_base.with_suffix(".pdf")
            destino.write_bytes(pdfs[0])
            return destino
        EXPLORACION.mkdir(exist_ok=True)
        resultado = nuevas[0] if nuevas else page
        resultado.screenshot(path=str(EXPLORACION / f"{destino_base.name}_resultado.png"), full_page=True)
        print(f"   !! No llegó ningún PDF. Captura en {EXPLORACION}.")
        return None
    finally:
        ctx.unroute("**/*", interceptar)
        ctx.remove_listener("page", pestana_nueva)
        for extra in nuevas:
            extra.close()


def descargar_cuenta(page, pagina, numero, tipo):
    """Descarga la factura más reciente de una cuenta. Devuelve False si no se obtuvo el PDF."""
    volver_a_cuentas(page)
    ir_a_pagina(page, pagina)
    fila = filas_cuentas(page).filter(
        has=page.locator("td", has_text=re.compile(rf"^\s*{re.escape(numero)}\s*$"))
    )
    abrir_cuenta(page, fila)
    abrir_historico(page)
    cuenta = re.sub(r"\W+", "_", f"{numero}_{tipo}")[:60]
    volcar_pantalla(page, f"historico_{cuenta}")

    enlace = enlace_factura(page)
    nro = enlace.evaluate("e => (e.innerText || e.value || '').trim()")
    nro = re.sub(r"[^\w-]+", "_", nro)
    base = carpeta_tipo(tipo) / f"{cuenta}_{nro}"
    print(f"   Primera fila: {nro}")
    if base.with_suffix(".pdf").exists():
        print("   Ya estaba descargada.")
        return True
    destino = guardar_factura(page, enlace, base)
    print(f"   OK  -> {destino.relative_to(SALIDA)}" if destino else "   --  sin PDF guardado")
    return destino is not None


def descargar(page, servicio=None):
    """Por cada cuenta (o solo las del tipo indicado), de todas las páginas de "Mis cuentas",
    descarga la factura de la PRIMERA fila del histórico (la más reciente)."""
    SALIDA.mkdir(exist_ok=True)
    cuentas = listar_cuentas(page)
    print(f">> {len(cuentas)} cuentas detectadas en {cuentas[-1][0]} página(s).")
    elegidas = [c for c in cuentas if not servicio or normalizar(servicio) in normalizar(c[2])]
    if servicio:
        if not elegidas:
            print(f'>> Ninguna cuenta coincide con "{servicio}". Tipos disponibles:')
            for t in sorted({c[2] for c in cuentas}):
                print(f"   - {t}")
            return
        print(f'>> {len(elegidas)} coinciden con "{servicio}".')

    fallidas, seguidas = [], 0
    for i, (pagina, numero, tipo) in enumerate(elegidas, start=1):
        if detener_pedido():
            print(">> Detenido a pedido. Se termina aquí.")
            break
        print(f"\n== {i}/{len(elegidas)} · Cuenta {numero} · {tipo} (página {pagina})")
        try:
            ok = descargar_cuenta(page, pagina, numero, tipo)
        except Exception as e:  # una cuenta con problemas no debe frenar las demás
            print(f"   !! {str(e).splitlines()[0]}")
            ok = False
        seguidas = 0 if ok else seguidas + 1
        if not ok:
            fallidas.append(f"{numero} ({tipo})")
        if seguidas >= MAX_FALLOS_SEGUIDOS:
            print(f"\n>> {seguidas} fallos seguidos: se detiene (¿venció la sesión?).")
            break
    if fallidas:
        print(f"\n>> Sin descargar ({len(fallidas)}): " + ", ".join(fallidas))


def navegar_a_mano(ctx):
    """Deja la ventana abierta para el usuario hasta que la cierre. No hace clic en nada."""
    carpeta = SALIDA / "manual"

    def al_descargar(d):  # sin esto, Playwright borra las descargas al cerrar
        carpeta.mkdir(parents=True, exist_ok=True)
        d.save_as(str(carpeta / d.suggested_filename))
        print(f">> Descarga guardada en {carpeta / d.suggested_filename}")

    def preparar(p):
        p.on("download", al_descargar)
        p.on("dialog", lambda d: None)  # el diálogo queda abierto para que usted responda

    for p in ctx.pages:
        preparar(p)
    ctx.on("page", preparar)
    print(">> Sesión lista. Navegue en la ventana; ciérrela para terminar.")
    while ctx.pages:
        try:
            ctx.pages[0].wait_for_timeout(500)
        except PWError:  # se cerró la pestaña mientras se esperaba
            pass


AYUDA = """descargar_facturas_migf.py: descarga las facturas desde "Mi gestión de facturas".

Opciones:
  abrir                  Abre Chromium en "Mis cuentas" con la sesión iniciada y lo deja abierto
                         para navegar a mano. No hace nada más; se cierra al cerrar la ventana.
  explorar               Mapea "Mis cuentas" y la pantalla de una cuenta (capturas en exploracion/).
  descargar              Recorre todas las cuentas (todas las páginas) y guarda el PDF de la
                         última factura de cada una.
  descargar "TIPO"       Igual, pero solo las cuentas de ese "Tipo de cuenta". Acepta parte del
                         nombre, sin distinguir mayúsculas ni tildes. Con espacios, entre comillas.
  ayuda                  Muestra este mensaje.

Los PDF quedan en facturas_descargadas/<Tipo de cuenta>/. No se vuelve a bajar uno que ya existe.

Ejemplos:
  python descargar_facturas_migf.py abrir
  python descargar_facturas_migf.py descargar "TRIBUTOS DOMICILIARIOS"
  python descargar_facturas_migf.py descargar contribucion
"""


def main():
    args = sys.argv[1:]
    if args[:1] in (["ayuda"], ["--ayuda"], ["-h"], ["--help"], ["help"]):
        print(AYUDA)
        return
    if not (args in (["explorar"], ["abrir"]) or (args[:1] == ["descargar"] and len(args) <= 2)):
        sys.exit(AYUDA)  # un nombre con espacios debe ir entre comillas
    with sync_playwright() as p:
        manual = args[0] == "abrir"
        ctx = lanzar_navegador(
            p, accept_downloads=True,
            no_viewport=manual,  # a mano, la página se ajusta al tamaño de la ventana
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        rechazar = lambda d: d.dismiss()  # nunca confirmar diálogos (p. ej. eliminar cuenta)
        page.on("dialog", rechazar)
        page.goto(START_URL)
        completar_credenciales(page)
        esperar_login_completo(page)
        if manual:
            page.remove_listener("dialog", rechazar)
            navegar_a_mano(ctx)
        elif args[0] == "explorar":
            explorar(page)
        else:
            descargar(page, *args[1:])
        ctx.close()


if __name__ == "__main__":
    ejecutar(main)
