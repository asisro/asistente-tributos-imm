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
# La sesión de ID Uruguay se guarda en una carpeta común al .exe y al programa en Python (de cada usuario
# de Windows), así un solo inicio de sesión sirve para los dos y regenerar el .exe no la borra.
# MIGF_PERFIL=<carpeta> la cambia.
PERFIL = Path(os.environ.get("MIGF_PERFIL") or Path(
    os.environ.get("LOCALAPPDATA") or BASE) / "Asistente de Tributos Intendencia Montevideo" / "perfil_navegador")
# Carpeta donde se guardan los PDF (una subcarpeta por tipo de cuenta). La ventana permite elegirla;
# por línea de comandos se cambia con la variable de entorno MIGF_SALIDA.
SALIDA = Path(os.environ.get("MIGF_SALIDA") or BASE / "facturas_descargadas")
SOBRESCRIBIR = False  # si el PDF ya existe: False = se saltea, True = se vuelve a bajar y se reemplaza
CONTEO = {"bajadas": 0, "salteadas": 0, "sobrescritas": 0}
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
    """Abre el navegador con el perfil guardado. Tanto el .exe como Python usan el Microsoft Edge de
    Windows y el mismo perfil, para compartir la sesión. MIGF_NAVEGADOR=msedge|chrome|chromium lo cambia.
    Cada navegador usa su propia subcarpeta: mezclar perfiles de navegadores distintos pierde la sesión."""
    DETENER.unlink(missing_ok=True)
    opciones.setdefault("headless", False)
    canal = os.environ.get("MIGF_NAVEGADOR") or "msedge"
    if canal != "chromium":
        verificar_perfil_libre(perfil_de(canal))
        try:
            return p.chromium.launch_persistent_context(str(perfil_de(canal)), channel=canal, **opciones)
        except PWError as e:
            print(f">> No se pudo abrir {canal} ({str(e).splitlines()[0]}); se prueba con Chromium.")
    verificar_perfil_libre(perfil_de("chromium"))
    return p.chromium.launch_persistent_context(str(perfil_de("chromium")), **opciones)


def perfil_de(canal):
    return PERFIL if canal == "msedge" else PERFIL.with_name(f"perfil_navegador_{canal}")


def verificar_perfil_libre(carpeta):
    """Si otro programa del asistente (la ventana o la línea de comandos) tiene el navegador abierto
    con esta sesión, avisa y termina. El navegador mantiene "lockfile" abierto y Windows no deja borrarlo."""
    candado = Path(carpeta) / "lockfile"
    try:
        candado.unlink(missing_ok=True)
    except PermissionError:
        sys.exit("!! La sesión ya está en uso: hay otro navegador del asistente abierto (desde la ventana o "
                 "la línea de comandos). Cerralo o esperá a que termine, y volvé a intentar.")

PATRON_DESCARGA = re.compile(r"(factura|duplicado|descargar|imprimir|pdf|ver)", re.I)
PATRON_PROHIBIDO = re.compile(r"(elimin|borrar|quitar|agregar|cerrar sesi|pagar|pago|generar|aviso)", re.I)
BOTON_HISTORICO = re.compile(r"hist[oó]rico de facturas", re.I)
ESPERA_MANUAL_MS = 5 * 60 * 1000
MAX_FALLOS_SEGUIDOS = 3


def ir_a(page, url, intentos=3):
    """page.goto tolerante: el sitio (o ID Uruguay) a veces redirige mientras carga y Playwright
    informa net::ERR_ABORTED aunque la página termine de abrir. En ese caso se espera y se reintenta."""
    for intento in range(1, intentos + 1):
        try:
            page.goto(url)
            return
        except PWError as e:
            if "ERR_ABORTED" not in str(e) and "interrupted by another navigation" not in str(e):
                raise
            page.wait_for_timeout(1500)
            try:
                page.wait_for_load_state("load", timeout=30000)
            except PWError:
                pass
            # Si la redirección llevó a alguna página (el sitio o el login de ID Uruguay), se sigue desde
            # ahí: lo que viene después espera lo que haga falta. Solo se reintenta si quedó en blanco.
            if not page.url.startswith("about:") or intento == intentos:
                return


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
    ir_a(page, START_URL)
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


def listar_cuentas(page, avisar=None):
    """Recorre todas las páginas de "Mis cuentas". Devuelve (página, cuenta, tipo) por fila.
    avisar(página, cantidad_hasta_ahora) se llama después de cada página; si devuelve True, se corta."""
    cuentas = []
    filas_cuentas(page).first.wait_for(timeout=60000)
    while True:
        numero = pagina_actual(page)
        for fila in filas_cuentas(page).all():
            celdas = [c.strip() for c in fila.locator("td").all_inner_texts()]
            cuentas.append((numero, celdas[0], celdas[1]))
        if avisar and avisar(numero, len(cuentas)):
            return cuentas
        siguiente = paginador(page).locator(".ui-paginator-next:not(.ui-state-disabled)")
        if not siguiente.count():
            return cuentas
        cambiar_pagina(page, siguiente)


def volver_a_cuentas(page):
    ir_a(page, START_URL)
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


def fila_de_cuenta(page, numero):
    """Fila de la página actual cuya cuenta corriente es `numero`. Se compara el texto VISIBLE de la
    primera celda: la página agrega un título oculto ("Cuenta corriente") dentro de la celda."""
    for fila in filas_cuentas(page).all():
        if fila.locator("td").first.inner_text().strip() == numero:
            return fila
    volcar_pantalla(page, f"error_fila_{numero}")
    raise RuntimeError(f"No se encontró la cuenta {numero} en la página de Mis cuentas.")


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
            try:
                nuevas.append(route.request.frame.page)  # la pestaña del visor, para cerrarla
            except Exception:
                pass
            route.fulfill(status=204)  # ya lo tenemos: no hace falta abrir el visor
        else:
            route.fulfill(response=resp)

    def pestana_nueva(p):
        nuevas.append(p)

    ctx.route("**/*", interceptar)
    ctx.on("page", pestana_nueva)
    try:
        # El botón hace this.form.target='_blank' (abre el PDF en otra pestaña). Se lo cambia para que
        # envíe en la misma: el PDF se intercepta y se responde 204, así la pestaña de MIGF no cambia.
        enlace.evaluate("e => { e.onclick = null; e.onblur = null; if (e.form) e.form.target = '_self'; }")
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
        for _ in range(4):                      # la pestaña puede aparecer un instante después (~2 s)
            if len(ctx.pages) > 1:
                break
            page.wait_for_timeout(500)
        cerrar_otras_pestanas(page, nuevas)


def cerrar_otras_pestanas(page, tambien=()):
    """Cierra todas las pestañas salvo la principal (las del visor del PDF quedan en blanco).
    Se llama después de cada descarga y antes de entrar a cada cuenta, por si alguna apareció tarde."""
    for extra in {*page.context.pages, *tambien}:
        if extra is page or extra.is_closed():
            continue
        try:
            extra.close()
        except Exception:
            pass


def descargar_cuenta(page, pagina, numero, tipo):
    """Descarga la factura más reciente de una cuenta. Devuelve False si no se obtuvo el PDF."""
    cerrar_otras_pestanas(page)
    volver_a_cuentas(page)
    ir_a_pagina(page, pagina)
    abrir_cuenta(page, fila_de_cuenta(page, numero))
    abrir_historico(page)
    cuenta = re.sub(r"\W+", "_", f"{numero}_{tipo}")[:60]

    enlace = enlace_factura(page)
    nro = enlace.evaluate("e => (e.innerText || e.value || '').trim()")
    nro = re.sub(r"[^\w-]+", "_", nro)
    base = carpeta_tipo(tipo) / f"{cuenta}_{nro}"
    print(f"   Primera fila: {nro}")
    existia = base.with_suffix(".pdf").exists()
    if existia and not SOBRESCRIBIR:
        print("   Ya estaba descargada: se saltea.")
        CONTEO["salteadas"] += 1
        return True
    destino = guardar_factura(page, enlace, base)
    if destino:
        CONTEO["sobrescritas" if existia else "bajadas"] += 1
        print(f"   OK  -> {destino.relative_to(SALIDA)}" + ("  (reemplazó la que ya estaba)" if existia else ""))
    else:
        print("   --  sin PDF guardado")
    return destino is not None


def descargar(page, servicio=None, numeros=None):
    """Recorre "Mis cuentas" página por página y, por cada cuenta (o solo las del tipo `servicio`,
    o solo las cuentas corrientes de `numeros`, deteniéndose al encontrarlas todas),
    descarga la factura de la PRIMERA fila del histórico (la más reciente). Se descarga sobre la
    marcha, sin listar antes todas las páginas, para que el avance se vea desde el primer momento."""
    SALIDA.mkdir(parents=True, exist_ok=True)
    CONTEO.update(bajadas=0, salteadas=0, sobrescritas=0)
    print(f">> Carpeta de destino: {SALIDA}")
    print(">> Si un recibo ya existe: " + ("se vuelve a bajar y se reemplaza." if SOBRESCRIBIR else "se saltea."))
    filas_cuentas(page).first.wait_for(timeout=60000)
    tipos, vistas, hechas, fallidas, seguidas = set(), 0, 0, [], 0
    parar = False
    pendientes = set(numeros or [])
    while not parar:
        pagina = pagina_actual(page)
        cuentas = []
        for fila in filas_cuentas(page).all():
            celdas = [c.strip() for c in fila.locator("td").all_inner_texts()]
            cuentas.append((celdas[0], celdas[1]))
        vistas += len(cuentas)
        tipos.update(tipo for _, tipo in cuentas)
        if numeros:
            elegidas = [c for c in cuentas if c[0] in pendientes]
        else:
            elegidas = [c for c in cuentas if not servicio or normalizar(servicio) in normalizar(c[1])]
        print()
        print(f">> Página {pagina}: {len(cuentas)} cuentas"
              + (f", {len(elegidas)} de las pedidas" if numeros else "")
              + (f", {len(elegidas)} coinciden con \"{servicio}\"" if servicio and not numeros else ""))

        for numero, tipo in elegidas:
            if detener_pedido():
                print(">> Detenido a pedido. Se termina aquí.")
                parar = True
                break
            print()
            print(f"== Cuenta {numero} · {tipo} (página {pagina})")
            try:
                ok = descargar_cuenta(page, pagina, numero, tipo)
            except Exception as e:  # una cuenta con problemas no debe frenar las demás
                if navegador_cerrado(e):
                    raise
                print(f"   !! {str(e).splitlines()[0]}")
                if len(fallidas) < MAX_FALLOS_SEGUIDOS:  # captura para diagnosticar los primeros fallos
                    volcar_pantalla(page, f"error_cuenta_{numero}")
                ok = False
            hechas += 1
            pendientes.discard(numero)
            seguidas = 0 if ok else seguidas + 1
            if not ok:
                fallidas.append(f"{numero} ({tipo})")
            if seguidas >= MAX_FALLOS_SEGUIDOS:
                print()
                print(f">> {seguidas} fallos seguidos: se detiene (¿venció la sesión?).")
                parar = True
                break
        if parar or (numeros and not pendientes):
            break  # o ya se encontraron todas las cuentas pedidas

        if elegidas:  # se estuvo en otras pantallas: se vuelve a la lista, en la misma página
            volver_a_cuentas(page)
            ir_a_pagina(page, pagina)
        siguiente = paginador(page).locator(".ui-paginator-next:not(.ui-state-disabled)")
        if not siguiente.count():
            break
        cambiar_pagina(page, siguiente)

    if numeros:
        if pendientes and not parar:
            print()
            print("!! No se encontraron en Mis cuentas: " + ", ".join(sorted(pendientes)))
        elif not parar:
            print()
            print(f">> Terminado: {hechas} cuentas procesadas.")
    elif servicio and not hechas and not parar:
        print()
        print(f'>> Ninguna cuenta coincide con "{servicio}". Tipos disponibles:')
        for t in sorted(tipos):
            print(f"   - {t}")
    elif not parar:
        print()
        print(f">> Terminado: {vistas} cuentas revisadas, {hechas} procesadas.")
    print(f">> Bajadas: {CONTEO['bajadas']}   Ya existían y se saltearon: {CONTEO['salteadas']}   "
          f"Reemplazadas: {CONTEO['sobrescritas']}")
    if fallidas:
        print()
        print(f">> Sin descargar ({len(fallidas)}): " + ", ".join(fallidas))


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
  abrir                  Abre el navegador en "Mis cuentas" con la sesión iniciada y lo deja abierto
                         para navegar a mano. No hace nada más; se cierra al cerrar la ventana.
  explorar               Mapea "Mis cuentas" y la pantalla de una cuenta (capturas en exploracion/).
  descargar              Recorre todas las cuentas (todas las páginas) y guarda el PDF de la
                         última factura de cada una.
  descargar "TIPO"       Igual, pero solo las cuentas de ese "Tipo de cuenta". Acepta parte del
                         nombre, sin distinguir mayúsculas ni tildes. Con espacios, entre comillas.
  descargar cuenta N [N...]
                         Solo esas cuentas corrientes (una o varias, separadas por espacio). Recorre
                         las páginas hasta encontrarlas y avisa de las que no estén en Mis cuentas.
  ayuda                  Muestra este mensaje.

  Al final de cualquier "descargar" se puede agregar:
  sobrescribir           Si el recibo ya existe en la carpeta, se vuelve a bajar y se reemplaza.
  saltear                Si ya existe, no se baja de nuevo (es lo que pasa si no se indica nada).

Los PDF quedan en facturas_descargadas/<Tipo de cuenta>/ (otra carpeta: variable de entorno
MIGF_SALIDA, o "Elegir carpeta…" en la ventana).

Ejemplos:
  python descargar_facturas_migf.py abrir
  python descargar_facturas_migf.py descargar "TRIBUTOS DOMICILIARIOS"
  python descargar_facturas_migf.py descargar contribucion sobrescribir
  python descargar_facturas_migf.py descargar cuenta 242564 5185880
"""


def main():
    global SOBRESCRIBIR
    args = sys.argv[1:]
    if args[:1] in (["ayuda"], ["--ayuda"], ["-h"], ["--help"], ["help"]):
        print(AYUDA)
        return
    if args[:1] == ["descargar"] and args[-1:] in (["sobrescribir"], ["saltear"]):
        SOBRESCRIBIR = args.pop() == "sobrescribir"
    por_cuenta = args[:2] == ["descargar", "cuenta"]
    if por_cuenta:
        valido = len(args) > 2 and all(c.isdigit() for c in args[2:])
    else:
        valido = args in (["explorar"], ["abrir"]) or (args[:1] == ["descargar"] and len(args) <= 2)
    if not valido:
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
        ir_a(page, START_URL)
        completar_credenciales(page)
        esperar_login_completo(page)
        if manual:
            page.remove_listener("dialog", rechazar)
            navegar_a_mano(ctx)
        elif args[0] == "explorar":
            explorar(page)
        elif por_cuenta:
            descargar(page, numeros=args[2:])
        else:
            descargar(page, *args[1:])
        ctx.close()


if __name__ == "__main__":
    ejecutar(main)
