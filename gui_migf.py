"""Ventana gráfica de "Asistente de Tributos Intendencia Montevideo".

No reimplementa nada: cada botón corre el mismo programa que la línea de comandos (en un proceso
aparte) y muestra su salida en el panel de registro.

Diseño (opción B, "barra lateral"): navegación a la izquierda (tareas y accesos a los datos), la tarea
elegida al centro con el registro debajo (se puede ocultar con Ctrl+L) y, a la derecha, la última
actividad, los archivos recientes y los atajos. Colores, letras y espacios salen de C / F / ESP.
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

import agregar_cuentas_migf
import consultar_deuda_migf
import descargar_facturas_migf
import eliminar_cuentas_migf
from descargar_facturas_migf import BASE, DETENER

TITULO = "Asistente de Tributos Intendencia Montevideo"
CONFIG = BASE / "configuracion.json"
# "SANEAMIENTO": el filtro es parcial, así coincide con "Tarifa de saneamiento" como figure en Mis cuentas.
TIPOS = ["(todos)", "TRIBUTOS DOMICILIARIOS", "ADICIONAL MERCANTIL", "CONTRIBUCION INMOBILIARIA", "SANEAMIENTO"]
CLAVE_CONFIG = {"contribucion": "planilla", "tributos": "planilla_tributos", "mercantil": "planilla_mercantil",
                "saneamiento": "planilla_saneamiento"}

# ---------- Tokens de diseño
C = {
    "fondo": "#F3F4F6", "panel": "#FFFFFF", "borde": "#D7DBE0", "texto": "#1F2328", "suave": "#5F6B7A",
    "acento": "#1D5FA8", "acento_hover": "#174E8B", "acento_suave": "#E8F0FA",
    "ok": "#1E7B3C", "ok_fondo": "#E6F4EA", "aviso": "#8A5A00", "aviso_fondo": "#FFF4D6",
    "error": "#B42318", "error_fondo": "#FDECEC",
    "lateral": "#1E2733", "lateral_activo": "#2C3846", "lateral_texto": "#C9D1DB", "lateral_suave": "#6F7C8C",
}
F = {"base": ("Segoe UI", 9), "medio": ("Segoe UI", 10), "negrita": ("Segoe UI Semibold", 9),
     "titulo": ("Segoe UI Semibold", 13), "seccion": ("Segoe UI Semibold", 10), "numero": ("Segoe UI Semibold", 17),
     "chico": ("Segoe UI", 8), "mono": ("Consolas", 9)}
ESP = 8
VISTAS = [("descargar", "⇩", "Descargar facturas"), ("agregar", "＋", "Agregar cuentas"),
          ("quitar", "−", "Quitar una cuenta"), ("pagos", "✓", "Verificar pagos"),
          ("deuda", "$", "Consultar deuda")]
PROGRESO = re.compile(r"^== (\d+)/(\d+) ")  # "== 3/150 fila …" (agregar)
FALTAN = re.compile(r"\(faltan (\d+)\)")    # verificador de pagos


def leer_config():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guardar_config(**cambios):
    config = leer_config()
    for clave, valor in cambios.items():
        if valor is None:
            config.pop(clave, None)
        else:
            config[clave] = valor
    CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=1), encoding="utf-8")


def abrir_ruta(ruta):
    ruta = Path(ruta)
    if not ruta.exists():
        messagebox.showinfo(TITULO, f"Todavía no existe:\n{ruta}")
        return
    os.startfile(ruta)


def resumen_planilla(clave):
    """Lo que hay en la planilla de ese tipo, sin abrir el navegador: {hoja, filas, agregadas, pendientes,
    omitidas, error}. Usa las funciones de agregar_cuentas_migf y deja sus variables como estaban."""
    a = agregar_cuentas_migf
    nombres = ("TIPO_CLAVE", "TIPO", "TITULO", "PLANILLA", "VISTA_PREVIA", "REGISTRO", "VERIFICACION")
    antes = {n: getattr(a, n) for n in nombres}
    try:
        a.usar_tipo(clave)
        if not a.PLANILLA.exists():
            return {"error": "No se encuentra la planilla."}
        hoja, filas = a.leer_planilla()
        hechas, estados = a.ya_agregadas(), a.ultimo_estado()
    except SystemExit as e:
        return {"error": str(e).lstrip("> ")}
    except Exception as e:
        return {"error": f"No se pudo leer la planilla: {e}"}
    finally:
        for n, v in antes.items():
            setattr(a, n, v)
    cargar = [f for f in filas if f["estado"] == "cargar"]
    pendientes = [{**f, "previo": estados.get(f["cuenta"], "")} for f in cargar if f["cuenta"] not in hechas]
    return {"hoja": hoja, "filas": len(filas), "agregadas": len(cargar) - len(pendientes),
            "pendientes": pendientes, "omitidas": len(filas) - len(cargar), "error": None}


def estilo(raiz):
    raiz.configure(bg=C["fondo"])
    if "Cascadia Mono" in tkfont.families(raiz):
        F["mono"] = ("Cascadia Mono", 9)
    s = ttk.Style(raiz)
    s.theme_use("clam")
    s.configure(".", background=C["fondo"], foreground=C["texto"], font=F["base"], bordercolor=C["borde"],
                lightcolor=C["borde"], darkcolor=C["borde"], focuscolor=C["acento"])
    s.configure("TFrame", background=C["fondo"])
    s.configure("Panel.TFrame", background=C["panel"])
    s.configure("TLabel", background=C["fondo"])
    s.configure("Panel.TLabel", background=C["panel"])
    s.configure("Suave.TLabel", background=C["panel"], foreground=C["suave"])
    s.configure("SuaveF.TLabel", background=C["fondo"], foreground=C["suave"])
    s.configure("Titulo.TLabel", background=C["fondo"], font=F["titulo"])
    s.configure("TButton", padding=(10, 4), background="#FFFFFF", relief="solid", borderwidth=1,
                bordercolor="#C3C9D1", lightcolor="#FFFFFF", darkcolor="#FFFFFF")
    s.map("TButton", background=[("disabled", "#F3F4F6"), ("active", "#EEF1F4")],
          foreground=[("disabled", "#9AA3AE")], bordercolor=[("focus", C["acento"])])
    s.configure("Acento.TButton", background=C["acento"], foreground="#FFFFFF", bordercolor=C["acento"],
                font=F["negrita"], padding=(14, 5))
    s.map("Acento.TButton", background=[("disabled", "#9DB6D6"), ("active", C["acento_hover"])],
          foreground=[("disabled", "#F3F6FA")], bordercolor=[("disabled", "#9DB6D6")])
    s.configure("Peligro.TButton", foreground=C["error"], bordercolor="#E8A39C")
    s.map("Peligro.TButton", background=[("disabled", "#F3F4F6"), ("active", C["error_fondo"])])
    s.configure("PeligroLleno.TButton", background=C["error"], foreground="#FFFFFF", bordercolor=C["error"],
                font=F["negrita"], padding=(14, 5))
    s.map("PeligroLleno.TButton", background=[("disabled", "#E3A9A3"), ("active", "#93190F")])
    s.configure("TRadiobutton", background=C["panel"], indicatorbackground="#FFFFFF", indicatorrelief="flat")
    s.map("TRadiobutton", indicatorcolor=[("selected", C["acento"]), ("!selected", "#FFFFFF")],
          background=[("active", C["panel"])])
    s.configure("Seg.Toolbutton", background="#EEF1F4", padding=(12, 5), relief="flat", font=F["base"])
    s.map("Seg.Toolbutton", background=[("selected", C["acento"]), ("active", "#E2E7ED")],
          foreground=[("selected", "#FFFFFF"), ("disabled", "#9AA3AE")], font=[("selected", F["negrita"])])
    s.configure("TEntry", fieldbackground="#FFFFFF", padding=4)
    s.map("TEntry", fieldbackground=[("readonly", "#F8F9FA")])
    s.configure("TCombobox", fieldbackground="#FFFFFF", padding=3)
    s.configure("TSpinbox", fieldbackground="#FFFFFF", padding=3, arrowsize=10)
    s.configure("Horizontal.TProgressbar", background=C["acento"], troughcolor="#E5E8EC", thickness=8,
                bordercolor="#E5E8EC", lightcolor=C["acento"], darkcolor=C["acento"])
    s.configure("Treeview", background=C["panel"], fieldbackground=C["panel"], rowheight=22, font=F["base"],
                bordercolor=C["borde"])
    s.configure("Treeview.Heading", background="#EEF1F4", font=F["negrita"], relief="flat", padding=(6, 4))
    s.configure("Vertical.TScrollbar", background="#E5E8EC", troughcolor=C["panel"], arrowsize=11)
    s.configure("TPanedwindow", background=C["fondo"])
    return s


def tarjeta(padre, **kw):
    return tk.Frame(padre, bg=C["panel"], highlightthickness=1, highlightbackground=C["borde"], **kw)


def chip(padre, texto, tipo="info"):
    fg, fondo = {"ok": (C["ok"], C["ok_fondo"]), "aviso": (C["aviso"], C["aviso_fondo"]),
                 "error": (C["error"], C["error_fondo"]), "info": (C["acento"], C["acento_suave"])}[tipo]
    return tk.Label(padre, text=texto, fg=fg, bg=fondo, font=F["chico"], padx=8, pady=1)


def ajustable(etiqueta):
    """Hace que el texto de la etiqueta se acomode al ancho disponible."""
    etiqueta.bind("<Configure>", lambda e: etiqueta.config(wraplength=max(e.width - 4, 120)))
    return etiqueta


def enlace(padre, texto, comando, bg=C["panel"]):
    e = tk.Label(padre, text=texto, fg=C["acento"], bg=bg, font=F["base"], cursor="hand2", anchor="w")
    e.bind("<Button-1>", lambda _e: comando())
    e.bind("<Enter>", lambda _e: e.config(font=F["base"] + ("underline",)))
    e.bind("<Leave>", lambda _e: e.config(font=F["base"]))
    return e


class Ventana(tk.Tk):
    def __init__(self):
        super().__init__()
        try:  # version.txt lo escribe armar_actualizador.py junto al exe
            self.version = (BASE / "version.txt").read_text(encoding="utf-8").strip()
        except OSError:
            self.version = ""
        self.title(f"{TITULO} — versión {self.version}" if self.version else TITULO)
        self.geometry("1280x760")
        self.minsize(1120, 640)
        estilo(self)
        self.proceso = None
        self.salida = queue.Queue()
        self.botones = []  # se deshabilitan mientras corre un programa
        self.al_terminar, self.marcas = None, []
        self.corrida = {}  # datos de la corrida en curso: args, inicio, contadores, total
        self.resumenes = {}  # cache de resumen_planilla por (clave, planilla, fechas)
        # Una planilla por tipo de cuenta, recordada en configuracion.json ("planilla" = Contribución)
        config = leer_config()
        self.tipo_alta = tk.StringVar(value=config.get("alta_tipo", "contribucion"))
        for clave in agregar_cuentas_migf.TIPOS:
            guardada = config.get(CLAVE_CONFIG[clave])
            if guardada:
                agregar_cuentas_migf.TIPOS[clave]["planilla"] = Path(guardada)
        agregar_cuentas_migf.usar_tipo("contribucion")  # Quitar trabaja con la planilla de Contribución
        self.salida_facturas = Path(config.get("carpeta_facturas") or descargar_facturas_migf.SALIDA)

        self.barra_lateral()
        self.panel_derecho()
        self.centro = ttk.Frame(self)
        self.centro.pack(side="left", fill="both", expand=True, padx=(16, 12), pady=(12, 12))
        cab = ttk.Frame(self.centro)
        cab.pack(fill="x")
        self.titulo_vista = ttk.Label(cab, style="Titulo.TLabel")
        self.titulo_vista.pack(side="left")
        self.subtitulo_vista = ttk.Label(cab, style="SuaveF.TLabel")
        self.subtitulo_vista.pack(side="left", padx=(10, 0), pady=(4, 0))
        self.barra_estado()

        self.divisor = ttk.PanedWindow(self.centro, orient="vertical")
        self.divisor.pack(fill="both", expand=True, pady=(10, 0))
        self.contenedor = ttk.Frame(self.divisor)
        self.divisor.add(self.contenedor, weight=3)
        self.panel_registro()
        self.divisor.add(self.caja_registro, weight=2)
        self.registro_visible = True

        self.vistas = {}
        self.vista_descargar()
        self.vista_agregar()
        self.vista_quitar()
        self.vista_pagos()
        self.vista_deuda()
        self.vista_actual = None
        self.mostrar_vista(config.get("vista", "descargar") if config.get("vista") in self.vistas else "descargar")
        self.atajos()
        self.actualizar_recientes()
        self.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.after(100, self.drenar)
        self.after(1000, self.reloj)
        self.after(150, self.division_inicial)

    def division_inicial(self):
        self.update_idletasks()
        alto = self.divisor.winfo_height()
        if alto > 100 and self.registro_visible:
            self.divisor.sashpos(0, int(alto * 0.74))

    # ================================================================ estructura
    def boton(self, padre, texto, comando, **kw):
        b = ttk.Button(padre, text=texto, command=comando, **kw)
        self.botones.append(b)
        return b

    def barra_lateral(self):
        lat = tk.Frame(self, bg=C["lateral"], width=268)
        lat.pack(side="left", fill="y")
        lat.pack_propagate(False)
        tk.Label(lat, text="Asistente de\nTributos", bg=C["lateral"], fg="#FFFFFF", justify="left",
                 font=("Segoe UI Semibold", 14)).pack(anchor="w", padx=16, pady=(16, 2))
        tk.Label(lat, text="Intendencia de Montevideo", bg=C["lateral"], fg="#8B97A6", font=F["chico"]).pack(
            anchor="w", padx=16, pady=(0, 16))
        self.items = {}
        self.insignia = None

        def titulo(texto):
            tk.Label(lat, text=texto, bg=C["lateral"], fg=C["lateral_suave"], font=F["chico"]).pack(
                anchor="w", padx=16, pady=(10, 3))

        def item(clave, icono, texto, atajo, comando):
            f = tk.Frame(lat, bg=C["lateral"], cursor="hand2")
            f.pack(fill="x")
            marca = tk.Frame(f, bg=C["lateral"], width=3)
            marca.pack(side="left", fill="y")
            if atajo:
                tk.Label(f, text=atajo, bg=C["lateral"], fg=C["lateral_suave"], font=F["chico"]).pack(
                    side="right", padx=(4, 12))
            etiqueta = tk.Label(f, text=f"{icono}  {texto}", bg=C["lateral"], fg=C["lateral_texto"],
                                font=F["medio"], anchor="w")
            etiqueta.pack(side="left", padx=(12, 0), pady=7)
            for w in (f, etiqueta, *f.winfo_children()):
                w.bind("<Button-1>", lambda _e: comando())
                w.bind("<Enter>", lambda _e, c=clave: self.resaltar_item(c, True))
                w.bind("<Leave>", lambda _e, c=clave: self.resaltar_item(c, False))
            self.items[clave] = (f, marca, etiqueta)
            return f

        titulo("TAREAS")
        for i, (clave, icono, texto) in enumerate(VISTAS, start=1):
            f = item(clave, icono, texto, f"Ctrl+{i}", lambda c=clave: self.mostrar_vista(c))
            if clave == "agregar":
                self.insignia = tk.Label(f, bg=C["error"], fg="#FFFFFF", font=F["chico"], padx=5)
                self.insignia.bind("<Button-1>", lambda _e: self.mostrar_vista("agregar"))
        titulo("DATOS")
        item("_planillas", "▤", "Planillas", "", lambda: abrir_ruta(BASE / "Planillas"))
        item("_facturas", "▢", "Carpeta de facturas", "", lambda: abrir_ruta(self.salida_facturas))
        item("_registros", "☰", "Registros", "", lambda: abrir_ruta(agregar_cuentas_migf.RESULTADOS))
        pie = tk.Frame(lat, bg=C["lateral"])
        pie.pack(side="bottom", fill="x", padx=16, pady=14)
        if self.version:
            tk.Label(pie, text=f"Versión {self.version}", bg=C["lateral"], fg=C["lateral_texto"],
                     font=F["chico"]).pack(anchor="w")
        tk.Label(pie, text="El inicio de sesión se hace en la\nventana del navegador que se abre.",
                 bg=C["lateral"], fg=C["lateral_suave"], font=F["chico"], justify="left").pack(anchor="w")

    def resaltar_item(self, clave, encima):
        if clave == self.vista_actual:
            return
        f, marca, etiqueta = self.items[clave]
        bg = "#253040" if encima else C["lateral"]
        for w in (f, marca, *f.winfo_children()):
            if w is not self.insignia:
                w.config(bg=bg)

    def panel_derecho(self):
        der = ttk.Frame(self, width=240)
        der.pack(side="right", fill="y", padx=(0, 16), pady=12)
        der.pack_propagate(False)

        def bloque(titulo):
            c = tarjeta(der)
            c.pack(fill="x", pady=(0, 10))
            tk.Label(c, text=titulo, bg=C["panel"], font=F["seccion"]).pack(anchor="w", padx=12, pady=(10, 4))
            cuerpo = tk.Frame(c, bg=C["panel"])
            cuerpo.pack(fill="x", padx=12, pady=(0, 10))
            return cuerpo

        self.caja_actividad = bloque("Última actividad")
        self.caja_recientes = bloque("Archivos recientes")
        atajos = bloque("Atajos")
        for tecla, texto in (("Ctrl+1…5", "cambiar de tarea"), ("F5", "acción principal"),
                             ("Esc", "detener lo que corre"), ("Ctrl+L", "ver/ocultar registro")):
            r = tk.Frame(atajos, bg=C["panel"])
            r.pack(fill="x", pady=1)
            tk.Label(r, text=tecla, bg="#EEF1F4", font=F["chico"], padx=5, width=8).pack(side="left")
            tk.Label(r, text=texto, bg=C["panel"], fg=C["suave"], font=F["chico"]).pack(side="left", padx=6)

    def barra_estado(self):
        b = tk.Frame(self.centro, bg=C["panel"], highlightthickness=1, highlightbackground=C["borde"])
        b.pack(side="bottom", fill="x", pady=(10, 0))
        self.detener = ttk.Button(b, text="Detener   Esc", command=self.pedir_detener, style="Peligro.TButton",
                                  state="disabled")
        self.detener.pack(side="right", padx=4, pady=3)
        self.tiempo = tk.Label(b, bg=C["panel"], fg=C["suave"], font=F["chico"])
        self.tiempo.pack(side="right", padx=ESP)
        self.estado = tk.Label(b, text="Listo.", bg=C["panel"], fg=C["texto"], font=F["base"], anchor="w")
        self.estado.pack(side="left", padx=ESP, pady=5)
        self.progreso = ttk.Progressbar(b, length=200, mode="determinate", value=0)
        self.progreso.pack(side="left", padx=ESP)

    def panel_registro(self):
        self.caja_registro = tarjeta(self.divisor)
        cab = tk.Frame(self.caja_registro, bg=C["panel"])
        cab.pack(fill="x", padx=ESP, pady=(6, 4))
        tk.Label(cab, text="Registro", bg=C["panel"], font=F["seccion"]).pack(side="left")
        self.chip_ok = chip(cab, "", "ok")
        self.chip_error = chip(cab, "", "error")
        ttk.Button(cab, text="Copiar", command=self.copiar_registro).pack(side="right")
        ttk.Button(cab, text="Limpiar", command=lambda: self.registro.delete("1.0", "end")).pack(side="right", padx=4)
        marco = tk.Frame(self.caja_registro, bg="#FBFBFC")
        marco.pack(fill="both", expand=True, padx=1, pady=(0, 1))
        self.registro = tk.Text(marco, height=6, font=F["mono"], bg="#FBFBFC", fg=C["texto"], relief="flat",
                                wrap="word", highlightthickness=0, padx=ESP, pady=4, spacing1=1)
        barra = ttk.Scrollbar(marco, orient="vertical", command=self.registro.yview)
        self.registro.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.registro.pack(side="left", fill="both", expand=True)
        self.registro.tag_config("aviso", foreground=C["error"])
        self.registro.tag_config("info", foreground=C["acento"])
        self.registro.tag_config("ok", foreground=C["ok"])
        self.registro.tag_config("titulo", font=(F["mono"][0], 9, "bold"))
        self.registro.tag_config("vacio", foreground=C["suave"])
        self.registro.insert("end", "Sin actividad todavía. Elegí una tarea a la izquierda y apretá el botón azul "
                                    "(o F5).\n", "vacio")

    def atajos(self):
        for i, (clave, _, _) in enumerate(VISTAS, start=1):
            self.bind_all(f"<Control-Key-{i}>", lambda _e, c=clave: self.mostrar_vista(c))
        self.bind_all("<F5>", lambda _e: self.accion_principal())
        self.bind_all("<Escape>", lambda _e: self.proceso and self.pedir_detener())
        self.bind_all("<Control-l>", lambda _e: self.alternar_registro())
        self.bind_all("<Control-L>", lambda _e: self.alternar_registro())

    def mostrar_vista(self, clave):
        if clave == self.vista_actual:
            return
        for c, (f, marca, etiqueta) in self.items.items():
            activo = c == clave
            bg = C["lateral_activo"] if activo else C["lateral"]
            for w in (f, *f.winfo_children()):
                if w is not self.insignia:
                    w.config(bg=bg)
            marca.config(bg="#5AA0F0" if activo else bg)
            etiqueta.config(fg="#FFFFFF" if activo else C["lateral_texto"],
                            font=("Segoe UI Semibold", 10) if activo else F["medio"])
        if self.vista_actual:
            self.vistas[self.vista_actual][0].pack_forget()
        marco, titulo, subtitulo, _ = self.vistas[clave]
        marco.pack(fill="both", expand=True)
        self.titulo_vista.config(text=titulo)
        self.subtitulo_vista.config(text=subtitulo)
        self.vista_actual = clave
        guardar_config(vista=clave)
        if clave == "agregar":
            self.after(50, self.actualizar_resumen)

    def accion_principal(self):
        if self.proceso:
            return
        accion = self.vistas[self.vista_actual][3]
        if accion:
            accion()

    def alternar_registro(self):
        if self.registro_visible:
            self.divisor.forget(self.caja_registro)
        else:
            self.divisor.add(self.caja_registro, weight=2)
        self.registro_visible = not self.registro_visible

    def copiar_registro(self):
        self.clipboard_clear()
        self.clipboard_append(self.registro.get("1.0", "end"))
        self.estado.config(text="Registro copiado al portapapeles.")

    def selector_tipo(self, padre, variable, comando):
        """Botones segmentados: un botón por tipo de cuenta."""
        f = tk.Frame(padre, bg=C["panel"])
        for clave, datos in agregar_cuentas_migf.TIPOS.items():
            r = ttk.Radiobutton(f, text=datos["titulo"], value=clave, variable=variable, command=comando,
                                style="Seg.Toolbutton")
            r.pack(side="left", padx=(0, 1))
            self.botones.append(r)
        return f

    # ================================================================ vistas
    def nueva_vista(self, clave, titulo, subtitulo, accion):
        marco = ttk.Frame(self.contenedor)
        self.vistas[clave] = (marco, titulo, subtitulo, accion)
        return marco

    def vista_descargar(self):
        v = self.nueva_vista("descargar", "Descargar facturas", "La última factura de cada cuenta, en PDF",
                             self.descargar)
        t = tarjeta(v)
        t.pack(fill="x")
        g = tk.Frame(t, bg=C["panel"])
        g.pack(fill="x", padx=16, pady=12)
        g.columnconfigure(1, weight=1)
        tk.Label(g, text="Qué descargar", bg=C["panel"], font=F["seccion"]).grid(row=0, column=0, sticky="w")
        ttk.Label(g, text="Tipo de cuenta", style="Panel.TLabel").grid(row=1, column=0, sticky="w", pady=4)
        fila = tk.Frame(g, bg=C["panel"])
        fila.grid(row=1, column=1, sticky="ew", padx=ESP)
        self.tipo = ttk.Combobox(fila, values=TIPOS, width=32)
        self.tipo.set(TIPOS[0])
        self.tipo.pack(side="left")
        self.boton(fila, "Descargar   F5", self.descargar, style="Acento.TButton").pack(side="right")
        ttk.Label(g, text="o cuentas corrientes", style="Panel.TLabel").grid(row=2, column=0, sticky="w", pady=4)
        fila = tk.Frame(g, bg=C["panel"])
        fila.grid(row=2, column=1, sticky="ew", padx=ESP)
        self.boton(fila, "Descargar esas cuentas", self.descargar_cuentas).pack(side="right")
        self.cuenta_descarga = ttk.Entry(fila, width=35)
        self.cuenta_descarga.pack(side="left")
        self.cuenta_descarga.bind("<Return>", lambda _e: self.descargar_cuentas())
        ttk.Label(g, text="Varias cuentas: separadas por espacio. Enter descarga solo esas.",
                  style="Suave.TLabel").grid(row=3, column=1, sticky="w", padx=ESP)

        t = tarjeta(v)
        t.pack(fill="x", pady=(10, 0))
        g = tk.Frame(t, bg=C["panel"])
        g.pack(fill="x", padx=16, pady=12)
        g.columnconfigure(1, weight=1)
        tk.Label(g, text="Dónde y cómo", bg=C["panel"], font=F["seccion"]).grid(row=0, column=0, sticky="w")
        ttk.Label(g, text="Carpeta de destino", style="Panel.TLabel").grid(row=1, column=0, sticky="w", pady=4)
        fila = tk.Frame(g, bg=C["panel"])
        fila.grid(row=1, column=1, sticky="ew", padx=ESP)
        self.etiqueta_salida = ttk.Entry(fila)
        self.etiqueta_salida.pack(side="left", fill="x", expand=True)
        self.boton(fila, "Abrir", lambda: abrir_ruta(self.salida_facturas)).pack(side="right", padx=(4, 0))
        self.boton(fila, "Cambiar…", self.elegir_salida).pack(side="right", padx=(6, 0))
        self.mostrar_salida()
        ttk.Label(g, text="Si el PDF ya existe", style="Panel.TLabel").grid(row=2, column=0, sticky="w", pady=4)
        fila = tk.Frame(g, bg=C["panel"])
        fila.grid(row=2, column=1, sticky="w", padx=ESP)
        self.si_existe = tk.StringVar(value=leer_config().get("si_existe", "saltear"))
        for valor, texto in (("saltear", "Saltearlo (no se baja de nuevo)"), ("sobrescribir", "Sobrescribirlo")):
            r = ttk.Radiobutton(fila, text=texto, value=valor, variable=self.si_existe,
                                command=lambda: guardar_config(si_existe=self.si_existe.get()))
            r.pack(side="left", padx=(0, 16))
            self.botones.append(r)

        otras = ttk.Frame(v)
        otras.pack(fill="x", pady=(10, 0))
        self.boton(otras, "Abrir Mis cuentas para navegar a mano", lambda: self.correr(
            ["facturas", "abrir"], "Navegador abierto. Se cierra al cerrar su ventana.")).pack(side="left")
        ttk.Label(otras, text="Solo abre la sesión; no descarga nada.", style="SuaveF.TLabel").pack(
            side="left", padx=ESP)

    def vista_agregar(self):
        v = self.nueva_vista("agregar", "Agregar cuentas", "Carga en Mis cuentas la grilla «PAGAMOS NOSOTROS»",
                             self.cargar_todas)
        t = tarjeta(v)
        t.pack(fill="x")
        arriba = tk.Frame(t, bg=C["panel"])
        arriba.pack(fill="x", padx=14, pady=(12, 8))
        self.selector_tipo(arriba, self.tipo_alta, self.cambiar_tipo_alta).pack(side="left")
        fila = tk.Frame(t, bg=C["panel"])
        fila.pack(fill="x", padx=14, pady=(0, 12))
        self.boton(fila, "De Google Drive…", self.elegir_de_drive).pack(side="right", padx=(4, 0))
        self.boton(fila, "De la PC…", self.elegir_planilla).pack(side="right")
        tk.Label(fila, text="▤", bg=C["panel"], fg=C["ok"], font=("Segoe UI", 18)).pack(side="left")
        textos = tk.Frame(fila, bg=C["panel"])
        textos.pack(side="left", padx=ESP, fill="x", expand=True)
        self.nombre_planilla = tk.Label(textos, bg=C["panel"], font=F["negrita"], anchor="w")
        self.nombre_planilla.pack(fill="x")
        self.etiqueta_planilla = tk.Label(textos, bg=C["panel"], fg=C["suave"], font=F["chico"], anchor="w")
        self.etiqueta_planilla.pack(fill="x")

        numeros = ttk.Frame(v)
        numeros.pack(fill="x", pady=10)
        self.numeros = {}
        for clave, texto, color in (("filas", "filas en la planilla", C["texto"]), ("agregadas", "ya agregadas", C["ok"]),
                                    ("pendientes", "pendientes", C["acento"]), ("omitidas", "omitidas", C["aviso"])):
            c = tarjeta(numeros)
            c.pack(side="left", fill="x", expand=True, padx=(0, 0 if clave == "omitidas" else 8))
            n = tk.Label(c, text="–", bg=C["panel"], fg=color, font=F["numero"], anchor="w")
            n.pack(fill="x", padx=12, pady=(6, 0))
            tk.Label(c, text=texto, bg=C["panel"], fg=C["suave"], font=F["chico"], anchor="w").pack(
                fill="x", padx=12, pady=(0, 6))
            self.numeros[clave] = n

        acciones = ttk.Frame(v)
        acciones.pack(fill="x")
        self.boton_cargar = self.boton(acciones, "Cargar las pendientes", self.cargar_todas, style="Acento.TButton")
        self.boton_cargar.pack(side="right")
        self.cantidad = ttk.Spinbox(acciones, from_=1, to=500, width=4)
        self.cantidad.set(1)
        self.cantidad.pack(side="right", padx=(4, 12))
        self.boton(acciones, "Probar con", self.cargar_n).pack(side="right")
        self.boton(acciones, "Revisar planilla", lambda: self.correr(["agregar", self.tipo_alta.get(), "revisar"])
                   ).pack(side="left")
        self.boton(acciones, "Verificar en Mis cuentas", self.verificar).pack(side="left", padx=6)

        t = tarjeta(v)
        t.pack(fill="both", expand=True, pady=(10, 0))
        cab = tk.Frame(t, bg=C["panel"])
        cab.pack(fill="x", padx=12, pady=(8, 4))
        tk.Label(cab, text="Pendientes de cargar", bg=C["panel"], font=F["seccion"]).pack(side="left")
        enlace(cab, "verificación", lambda: abrir_ruta(self.datos_alta()["verificacion"])).pack(side="right")
        tk.Label(cab, text="·", bg=C["panel"], fg=C["suave"]).pack(side="right", padx=4)
        enlace(cab, "cuentas agregadas", lambda: abrir_ruta(self.datos_alta()["registro"])).pack(side="right")
        tk.Label(cab, text="·", bg=C["panel"], fg=C["suave"]).pack(side="right", padx=4)
        enlace(cab, "vista previa", lambda: abrir_ruta(self.datos_alta()["vista_previa"])).pack(side="right")
        tk.Label(cab, text="·", bg=C["panel"], fg=C["suave"]).pack(side="right", padx=4)
        enlace(cab, "explorar formulario", lambda: self.proceso or self.correr(
            ["agregar", self.tipo_alta.get(), "explorar"], "Solo captura el formulario; no guarda nada.")
        ).pack(side="right")
        marco = tk.Frame(t, bg=C["panel"])
        marco.pack(fill="both", expand=True, padx=1, pady=(0, 1))
        cols = (("fila", "Fila", 50, "e"), ("direccion", "Dirección", 280, "w"), ("padron", "Padrón", 80, "e"),
                ("cuenta", "Cuenta", 90, "e"), ("nota", "Nota", 300, "w"))
        self.tabla_pendientes = ttk.Treeview(marco, columns=[c[0] for c in cols], show="headings", height=6)
        for col, titulo, ancho, lado in cols:
            self.tabla_pendientes.heading(col, text=titulo, anchor=lado)
            self.tabla_pendientes.column(col, width=ancho, anchor=lado, stretch=col in ("direccion", "nota"))
        self.tabla_pendientes.tag_configure("previo", foreground=C["aviso"])
        barra = ttk.Scrollbar(marco, orient="vertical", command=self.tabla_pendientes.yview)
        self.tabla_pendientes.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.tabla_pendientes.pack(side="left", fill="both", expand=True)
        self.vacio_pendientes = tk.Label(marco, bg=C["panel"], fg=C["suave"], font=F["base"])
        self.mostrar_planilla()

    def vista_quitar(self):
        v = self.nueva_vista("quitar", "Quitar una cuenta", "Solo cuentas de la grilla «NO PAGAR o PAGAN LOS …»",
                             self.quitar)
        self.tipo_quitar = tk.StringVar(value=leer_config().get("quitar_tipo", "contribucion"))
        aviso = tk.Frame(v, bg=C["error_fondo"], highlightthickness=1, highlightbackground="#F3B8B2")
        aviso.pack(fill="x")
        tk.Label(aviso, text="La baja no se deshace y la Intendencia manda un correo por cada cuenta quitada.",
                 bg=C["error_fondo"], fg=C["error"], font=F["negrita"]).pack(anchor="w", padx=12, pady=(8, 0))
        texto = tk.Label(aviso, text="Solo se quita si la cuenta figura en la grilla «NO PAGAR o PAGAN LOS …» de la "
                 "planilla del tipo elegido y coincide el padrón. Antes de quitar se muestra qué cuenta es y se pide "
                 "confirmación. Para quitar varias a la vez se usa la línea de comandos.", bg=C["error_fondo"],
                 fg=C["texto"], font=F["base"], justify="left", anchor="w")
        ajustable(texto).pack(fill="x", padx=12, pady=(2, 8))
        t = tarjeta(v)
        t.pack(fill="x", pady=(10, 0))
        self.selector_tipo(t, self.tipo_quitar, lambda: guardar_config(quitar_tipo=self.tipo_quitar.get())).pack(
            anchor="w", padx=16, pady=(14, 0))
        fila = tk.Frame(t, bg=C["panel"])
        fila.pack(fill="x", padx=16, pady=14)
        ttk.Label(fila, text="Cuenta corriente", style="Panel.TLabel").pack(side="left")
        self.cuenta = ttk.Entry(fila, width=18)
        self.cuenta.pack(side="left", padx=ESP)
        self.cuenta.bind("<Return>", lambda _e: self.quitar())
        self.boton(fila, "Quitar cuenta…", self.quitar, style="PeligroLleno.TButton").pack(side="left")
        enlace(fila, "Abrir registro de bajas", lambda: abrir_ruta(eliminar_cuentas_migf.REGISTRO)).pack(side="right")

    def vista_pagos(self):
        v = self.nueva_vista("pagos", "Verificar pagos", "Estado de la última factura de cada cuenta de la planilla",
                             self.verificar_pagos)
        self.tipo_pagos = tk.StringVar(value=leer_config().get("pagos_tipo", "contribucion"))
        t = tarjeta(v)
        t.pack(fill="x")
        self.selector_tipo(t, self.tipo_pagos, self.mostrar_planilla_pagos).pack(anchor="w", padx=14, pady=(12, 8))
        fila = tk.Frame(t, bg=C["panel"])
        fila.pack(fill="x", padx=14, pady=(0, 12))
        self.boton(fila, "Elegir planilla…", self.elegir_planilla_pagos).pack(side="right")
        tk.Label(fila, text="▤", bg=C["panel"], fg=C["ok"], font=("Segoe UI", 18)).pack(side="left")
        textos = tk.Frame(fila, bg=C["panel"])
        textos.pack(side="left", padx=ESP, fill="x", expand=True)
        self.nombre_pagos = tk.Label(textos, bg=C["panel"], font=F["negrita"], anchor="w")
        self.nombre_pagos.pack(fill="x")
        self.etiqueta_pagos = tk.Label(textos, bg=C["panel"], fg=C["suave"], font=F["chico"], anchor="w")
        self.etiqueta_pagos.pack(fill="x")
        self.mostrar_planilla_pagos()

        acciones = ttk.Frame(v)
        acciones.pack(fill="x", pady=10)
        self.boton(acciones, "Abrir última planilla con pagos", lambda: abrir_ruta(
            leer_config().get("pagos_resultado") or "")).pack(side="left")
        self.boton(acciones, "Verificar pagos   F5", self.verificar_pagos, style="Acento.TButton").pack(side="right")

        t = tarjeta(v)
        t.pack(fill="x")
        tk.Label(t, text="Qué hace", bg=C["panel"], font=F["seccion"]).pack(anchor="w", padx=14, pady=(10, 2))
        texto = tk.Label(t, text="Recorre Mis cuentas, entra solo a las cuentas de la planilla y mira la primera fila del "
                 "histórico (la factura más reciente). Guarda una copia de la planilla con una columna «Pago» al "
                 "final; la original no se modifica. Nunca toca «Pagar factura» ni cambia nada en el sitio.",
                 bg=C["panel"], fg=C["texto"], justify="left", anchor="w")
        ajustable(texto).pack(fill="x", padx=14)
        leyenda = tk.Frame(t, bg=C["panel"])
        leyenda.pack(anchor="w", padx=14, pady=(8, 12))
        for texto, tipo in (("Pago en fecha", "ok"), ("Pago con atraso", "aviso"),
                            ("A vencer / no está / error", "error"), ("OJO: factura de otro tributo", "error")):
            chip(leyenda, texto, tipo).pack(side="left", padx=(0, 6))

    def vista_deuda(self):
        v = self.nueva_vista("deuda", "Consultar deuda", "Consulta de Deuda Web: cuentas con deuda de más de "
                             f"{consultar_deuda_migf.DIAS} días", self.consultar_deuda)
        config = leer_config()
        self.origen_deuda = tk.StringVar(value=config.get("deuda_origen", "planilla"))
        t = tarjeta(v)
        t.pack(fill="x")
        arriba = tk.Frame(t, bg=C["panel"])
        arriba.pack(fill="x", padx=14, pady=(12, 8))
        for valor, texto in (("planilla", "De una planilla"), ("cuentas", "Escribir cuentas")):
            r = ttk.Radiobutton(arriba, text=texto, value=valor, variable=self.origen_deuda,
                                command=self.mostrar_origen_deuda, style="Seg.Toolbutton")
            r.pack(side="left", padx=(0, 1))
            self.botones.append(r)
        self.caja_planilla_deuda = tk.Frame(t, bg=C["panel"])
        fila = self.caja_planilla_deuda
        self.boton(fila, "De Google Drive…", self.elegir_deuda_drive).pack(side="right", padx=(4, 0))
        self.boton(fila, "De la PC…", self.elegir_deuda_pc).pack(side="right")
        tk.Label(fila, text="▤", bg=C["panel"], fg=C["ok"], font=("Segoe UI", 18)).pack(side="left")
        textos = tk.Frame(fila, bg=C["panel"])
        textos.pack(side="left", padx=ESP, fill="x", expand=True)
        self.nombre_deuda = tk.Label(textos, bg=C["panel"], font=F["negrita"], anchor="w")
        self.nombre_deuda.pack(fill="x")
        self.etiqueta_deuda = tk.Label(textos, bg=C["panel"], fg=C["suave"], font=F["chico"], anchor="w")
        self.etiqueta_deuda.pack(fill="x")
        self.caja_cuentas_deuda = tk.Frame(t, bg=C["panel"])
        self.cuentas_deuda = tk.Text(self.caja_cuentas_deuda, height=3, font=F["mono"], relief="solid", bd=1,
                                     highlightthickness=0, wrap="word", padx=6, pady=4)
        self.cuentas_deuda.pack(fill="x")
        self.cuentas_deuda.insert("1.0", config.get("deuda_cuentas", ""))
        ttk.Label(self.caja_cuentas_deuda, text="Números de cuenta corriente separados por espacio, coma o renglón.",
                  style="Suave.TLabel").pack(anchor="w", pady=(4, 0))
        self.mostrar_planilla_deuda()
        self.mostrar_origen_deuda()

        acciones = ttk.Frame(v)
        acciones.pack(fill="x", pady=10)
        self.boton(acciones, "Abrir último resultado", lambda: abrir_ruta(
            leer_config().get("deuda_resultado") or "")).pack(side="left")
        self.boton(acciones, "Consultar deuda   F5", self.consultar_deuda, style="Acento.TButton").pack(side="right")

        t = tarjeta(v)
        t.pack(fill="x")
        tk.Label(t, text="Qué hace", bg=C["panel"], font=F["seccion"]).pack(anchor="w", padx=14, pady=(10, 2))
        texto = tk.Label(t, text="Entra a Consulta de Deuda Web y, cuenta por cuenta, acepta el consentimiento, elige "
                         "«Titular», escribe la cuenta, acepta los términos y lee la «Deuda por tributo». Escribe «Sin deuda» "
                         "o el importe, desde cuándo y los días (p. ej. «$6,671.15 desde 01/03/2026 (295 días)»). Con "
                         "una planilla guarda una copia con la columna «¿Pagó? / deuda» (o «Deuda» si no la tiene) y "
                         "una hoja «Detalle deuda»; los casos especiales van a «Observación» (la original no se modifica); con "
                         "cuentas escritas, una planilla nueva en «resultados». Solo consulta: no cambia nada en el sitio.",
                         bg=C["panel"], fg=C["texto"], justify="left", anchor="w")
        ajustable(texto).pack(fill="x", padx=14)
        leyenda = tk.Frame(t, bg=C["panel"])
        leyenda.pack(anchor="w", padx=14, pady=(8, 12))
        for texto, tipo in ((f"Deuda de más de {consultar_deuda_migf.DIAS} días", "error"),
                            (f"Deuda de menos de {consultar_deuda_migf.DIAS} días", "aviso"), ("Sin deuda", "ok"),
                            ("No se pudo consultar", "info")):
            chip(leyenda, texto, tipo).pack(side="left", padx=(0, 6))

    # ================================================================ resumen de Agregar y panel derecho
    def cambiar_tipo_alta(self):
        guardar_config(alta_tipo=self.tipo_alta.get())
        self.mostrar_planilla()

    def actualizar_resumen(self):
        clave = self.tipo_alta.get()
        datos = agregar_cuentas_migf.TIPOS[clave]

        def fecha(ruta):
            try:
                return Path(ruta).stat().st_mtime
            except OSError:
                return None

        llave = (clave, str(datos["planilla"]), fecha(datos["planilla"]), fecha(datos["registro"]))
        if llave not in self.resumenes:
            self.resumenes = {llave: resumen_planilla(clave)}  # solo se guarda el último
        r = self.resumenes[llave]
        tabla = self.tabla_pendientes
        tabla.delete(*tabla.get_children())
        if r["error"]:
            for n in self.numeros.values():
                n.config(text="–")
            self.mostrar_vacio_pendientes(r["error"] + " Elegila con «De la PC…» o «De Google Drive…».")
            self.boton_cargar.config(text="Cargar las pendientes")
            self.poner_insignia(0)
            return
        self.numeros["filas"].config(text=r["filas"])
        self.numeros["agregadas"].config(text=r["agregadas"])
        self.numeros["pendientes"].config(text=len(r["pendientes"]))
        self.numeros["omitidas"].config(text=r["omitidas"])
        for f in r["pendientes"]:
            nota = f["nota"]
            if f["previo"]:
                nota = f"antes: {f['previo']}" + (f" · {nota}" if nota else "")
            tabla.insert("", "end", values=(f["fila"], f["direccion"], f["padron"], f["cuenta"], nota),
                         tags=("previo",) if f["previo"] else ())
        n = len(r["pendientes"])
        self.boton_cargar.config(text=f"Cargar las {n} pendientes" if n != 1 else "Cargar la pendiente")
        self.poner_insignia(n)
        if n:
            self.vacio_pendientes.place_forget()
        else:
            self.mostrar_vacio_pendientes("No quedan cuentas pendientes: todo lo de la planilla ya está agregado.")

    def mostrar_vacio_pendientes(self, texto):
        self.vacio_pendientes.config(text=texto)
        self.vacio_pendientes.place(relx=0.5, rely=0.45, anchor="center")

    def poner_insignia(self, n):
        if n:
            self.insignia.config(text=str(n))
            self.insignia.pack(side="right", padx=(6, 0), before=self.items["agregar"][2])
        else:
            self.insignia.pack_forget()

    def anotar_actividad(self, codigo):
        args = self.corrida.get("args", [])
        if not args or args[0] == "drive":
            return
        nombres = {"facturas": "Descarga", "quitar": "Quitar cuenta", "pagos": "Pagos", "deuda": "Consulta de deuda"}
        if args[0] == "agregar":
            accion = {"revisar": "Revisar", "verificar": "Verificar", "explorar": "Explorar", "cargar": "Carga"}.get(
                args[2] if len(args) > 2 else "", "Agregar")
            texto = f"{accion} {agregar_cuentas_migf.TIPOS.get(args[1], {}).get('titulo', '')}".strip()
        elif args[0] == "pagos" and len(args) > 1:
            texto = f"Pagos {agregar_cuentas_migf.TIPOS.get(args[1], {}).get('titulo', '')}"
        else:
            texto = nombres.get(args[0], args[0])
        ok, mal = self.corrida.get("ok", 0), self.corrida.get("errores", 0)
        if ok or mal:
            texto += f": {ok} ok" + (f", {mal} con error" if mal else "")
        tipo = "error" if codigo else "aviso" if mal or self.corrida.get("detenido") else "ok"
        historial = [{"hora": datetime.now().strftime("%d/%m %H:%M"), "texto": texto, "tipo": tipo}]
        guardar_config(actividad=(historial + leer_config().get("actividad", []))[:5])

    def actualizar_recientes(self):
        for w in self.caja_actividad.winfo_children():
            w.destroy()
        actividad = leer_config().get("actividad", [])
        if not actividad:
            tk.Label(self.caja_actividad, text="Todavía no se corrió nada.", bg=C["panel"], fg=C["suave"],
                     font=F["chico"]).pack(anchor="w")
        for a in actividad:
            r = tk.Frame(self.caja_actividad, bg=C["panel"])
            r.pack(fill="x", pady=1)
            chip(r, "●", a.get("tipo", "info")).pack(side="left")
            tk.Label(r, text=a["texto"], bg=C["panel"], font=F["chico"], anchor="w", wraplength=180,
                     justify="left").pack(side="left", padx=6)
            tk.Label(r, text=a["hora"], bg=C["panel"], fg=C["suave"], font=F["chico"]).pack(side="right")
        for w in self.caja_recientes.winfo_children():
            w.destroy()
        datos = self.datos_alta()
        candidatos = [leer_config().get("deuda_resultado"), leer_config().get("pagos_resultado"), datos["registro"], datos["verificacion"],
                      datos["vista_previa"], eliminar_cuentas_migf.REGISTRO]
        existentes = sorted({Path(c) for c in candidatos if c and Path(c).exists()},
                            key=lambda p: p.stat().st_mtime, reverse=True)
        if not existentes:
            tk.Label(self.caja_recientes, text="Todavía no hay archivos.", bg=C["panel"], fg=C["suave"],
                     font=F["chico"]).pack(anchor="w")
        for ruta in existentes[:5]:
            nombre = ruta.name if len(ruta.name) <= 34 else ruta.name[:31] + "…"
            enlace(self.caja_recientes, "↗ " + nombre, lambda r=ruta: abrir_ruta(r)).pack(fill="x", pady=1)

    # ================================================================ acciones (igual que antes)
    def planilla_pagos(self):
        """Planilla elegida en esta pestaña para el tributo; si no se eligió, la de "Agregar cuentas"."""
        clave = self.tipo_pagos.get()
        return Path(leer_config().get(f"pagos_planilla_{clave}") or agregar_cuentas_migf.TIPOS[clave]["planilla"])

    def mostrar_planilla_pagos(self):
        guardar_config(pagos_tipo=self.tipo_pagos.get())
        ruta = self.planilla_pagos()
        self.nombre_pagos.config(text=ruta.name + ("" if ruta.exists() else "  (no se encuentra)"))
        self.etiqueta_pagos.config(text=str(ruta.parent))

    def elegir_planilla_pagos(self):
        actual = self.planilla_pagos()
        ruta = filedialog.askopenfilename(
            title=f"Planilla de {agregar_cuentas_migf.TIPOS[self.tipo_pagos.get()]['titulo']} a verificar",
            initialdir=str(actual.parent if actual.parent.exists() else BASE),
            filetypes=[("Planilla de Excel", "*.xlsx *.xlsm"), ("Todos", "*.*")])
        if ruta:
            guardar_config(**{f"pagos_planilla_{self.tipo_pagos.get()}": ruta})
            self.mostrar_planilla_pagos()

    def verificar_pagos(self):
        ruta = self.planilla_pagos()
        if not ruta.exists():
            messagebox.showwarning(TITULO, f"No se encuentra la planilla:\n{ruta}\n\nElegila con \"Elegir planilla…\".")
            return
        nombre = agregar_cuentas_migf.TIPOS[self.tipo_pagos.get()]["titulo"]
        if not messagebox.askokcancel(TITULO, f"Se revisa en el sitio la última factura de cada cuenta de "
                                      f"{nombre} de la planilla:\n{ruta.name}\n\nEntra cuenta por cuenta (puede "
                                      "tardar bastante). No se modifica nada en el sitio ni en la planilla original. "
                                      "¿Continuar?"):
            return

        def al_terminar(codigo, marcas):
            hechas = [m for m in marcas if m.get("_marca") == "PAGOS"]
            if hechas:
                guardar_config(pagos_resultado=hechas[-1]["ruta"])
                self.actualizar_recientes()
                if messagebox.askyesno(TITULO, f"Se guardó la planilla con la columna \"Pago\":\n"
                                       f"{hechas[-1]['ruta']}\n\n¿Abrirla?"):
                    abrir_ruta(hechas[-1]["ruta"])

        self.correr(["pagos", self.tipo_pagos.get(), str(ruta)], al_terminar=al_terminar)

    # ---------- Consultar deuda (consultar_deuda_migf.py)
    def mostrar_origen_deuda(self):
        guardar_config(deuda_origen=self.origen_deuda.get())
        if self.origen_deuda.get() == "planilla":
            self.caja_cuentas_deuda.pack_forget()
            self.caja_planilla_deuda.pack(fill="x", padx=14, pady=(0, 12))
        else:
            self.caja_planilla_deuda.pack_forget()
            self.caja_cuentas_deuda.pack(fill="x", padx=14, pady=(0, 12))
            self.cuentas_deuda.focus_set()

    def planilla_deuda(self):
        ruta = leer_config().get("deuda_planilla")
        return Path(ruta) if ruta else None

    def mostrar_planilla_deuda(self):
        ruta, drive = self.planilla_deuda(), leer_config().get("deuda_planilla_drive")
        if drive:
            self.nombre_deuda.config(text=drive["nombre"])
            self.etiqueta_deuda.config(text=f"Google Drive: {drive['nombre']}  (se baja la versión actual en cada uso)")
        elif ruta:
            self.nombre_deuda.config(text=ruta.name + ("" if ruta.exists() else "  (no se encuentra)"))
            self.etiqueta_deuda.config(text=str(ruta.parent))
        else:
            self.nombre_deuda.config(text="Ninguna planilla elegida")
            self.etiqueta_deuda.config(text="Se usa la columna CUENTA CORRIENTE de la primera hoja.")

    def elegir_deuda_pc(self):
        actual = self.planilla_deuda()
        ruta = filedialog.askopenfilename(
            title="Planilla con las cuentas a consultar",
            initialdir=str(actual.parent if actual and actual.parent.exists() else BASE / "Planillas"),
            filetypes=[("Planilla de Excel", "*.xlsx *.xlsm"), ("Todos", "*.*")])
        if ruta:
            guardar_config(deuda_planilla=ruta, deuda_planilla_drive=None)
            self.mostrar_planilla_deuda()

    def elegir_deuda_drive(self):
        if not messagebox.askokcancel(
                TITULO, "Se abre Google Drive en el navegador para elegir la planilla con las cuentas.\n\n"
                        "1. Si lo pide, iniciá sesión con tu cuenta de Google (solo la primera vez).\n"
                        "2. Navegá hasta la planilla y abrila con doble clic.\n\n"
                        "El asistente la toma sola y cierra el navegador."):
            return
        previa = leer_config().get("deuda_planilla_drive") or {}
        carpeta = previa.get("carpeta") or leer_config().get("drive_carpeta")

        def al_terminar(codigo, marcas):
            elegidas = [m for m in marcas if m.get("_marca") == "DRIVE"]
            if codigo or not elegidas:
                return
            e = elegidas[-1]
            if e.get("carpeta"):
                guardar_config(drive_carpeta=e["carpeta"])
            guardar_config(deuda_planilla=e["ruta"], deuda_planilla_drive={
                "id": e["id"], "nombre": e["nombre"], "carpeta": e.get("carpeta")})
            self.mostrar_planilla_deuda()

        self.correr(["drive", "elegir"] + ([carpeta] if carpeta else []), al_terminar=al_terminar)

    def consultar_deuda(self):
        if self.proceso:
            return

        def al_terminar(codigo, marcas):
            hechas = [m for m in marcas if m.get("_marca") == "DEUDA"]
            if hechas:
                guardar_config(deuda_resultado=hechas[-1]["ruta"])
                self.actualizar_recientes()
                if messagebox.askyesno(TITULO, f"Se guardó el resultado de la consulta de deuda:\n"
                                       f"{hechas[-1]['ruta']}\n\n¿Abrirlo?"):
                    abrir_ruta(hechas[-1]["ruta"])

        if self.origen_deuda.get() == "cuentas":
            texto = self.cuentas_deuda.get("1.0", "end").strip()
            guardar_config(deuda_cuentas=texto)
            cuentas = [c for c in re.split(r"[\s,;]+", texto) if c]
            malas = [c for c in cuentas if not c.isdigit()]
            if not cuentas or malas:
                messagebox.showwarning(TITULO, "Escribí los números de cuenta corriente (solo números)."
                                       + (f"\n\nNo válidas: {' '.join(malas[:10])}" if malas else ""))
                return
            if messagebox.askokcancel(TITULO, f"Se consulta la deuda de {len(cuentas)} cuenta(s) en Consulta de Deuda "
                                      "Web. Si pide iniciar sesión, hacelo en la ventana del navegador.\n\n¿Continuar?"):
                self.correr(["deuda", "cuentas", *cuentas], al_terminar=al_terminar)
            return

        ruta, drive = self.planilla_deuda(), leer_config().get("deuda_planilla_drive")
        if not drive and not (ruta and ruta.exists()):
            messagebox.showwarning(TITULO, "Elegí primero la planilla con «De la PC…» o «De Google Drive…».")
            return
        if not messagebox.askokcancel(TITULO, f"Se consulta la deuda de cada cuenta de la planilla:\n"
                                      f"{drive['nombre'] if drive else ruta.name}\n\nEntra cuenta por cuenta (puede "
                                      "tardar). No se modifica nada en el sitio ni en la planilla original. ¿Continuar?"):
            return

        def correr_con(ruta_):
            self.correr(["deuda", "planilla", str(ruta_)], al_terminar=al_terminar)

        if not drive:
            correr_con(ruta)
            return

        def bajada(codigo, marcas):
            nuevas = [m for m in marcas if m.get("_marca") == "DRIVE"]
            if not codigo and nuevas:
                guardar_config(deuda_planilla=nuevas[-1]["ruta"])
                self.mostrar_planilla_deuda()
                self.after(200, lambda: correr_con(nuevas[-1]["ruta"]))
            elif ruta and ruta.exists() and messagebox.askyesno(
                    TITULO, "No se pudo actualizar la planilla desde Google Drive (ver el registro). ¿Seguir con "
                            f"la última copia bajada?\n{ruta}"):
                self.after(200, lambda: correr_con(ruta))

        self.correr(["drive", "bajar", drive["id"], drive["nombre"]], al_terminar=bajada)

    def datos_alta(self):
        return agregar_cuentas_migf.TIPOS[self.tipo_alta.get()]

    def drive_de(self, clave):
        """Planilla de Google Drive elegida para ese tipo ({'id', 'nombre', ...}) o None si es de la PC."""
        return leer_config().get(CLAVE_CONFIG[clave] + "_drive")

    def mostrar_planilla(self):
        clave = self.tipo_alta.get()
        drive = self.drive_de(clave)
        ruta = agregar_cuentas_migf.TIPOS[clave]["planilla"]
        if drive:
            self.nombre_planilla.config(text=drive["nombre"])
            texto = f"Google Drive: {drive['nombre']}  (se baja la versión actual en cada uso)"
        else:
            self.nombre_planilla.config(text=ruta.name)
            texto = str(ruta)
        self.etiqueta_planilla.config(text=texto)
        if self.vista_actual_es("agregar"):
            self.after(50, self.actualizar_resumen)
        if hasattr(self, "caja_recientes"):
            self.actualizar_recientes()

    def vista_actual_es(self, clave):
        return getattr(self, "vista_actual", None) == clave

    def fijar_planilla(self, clave, ruta, drive=None):
        agregar_cuentas_migf.TIPOS[clave]["planilla"] = Path(ruta)
        agregar_cuentas_migf.usar_tipo("contribucion")
        guardar_config(**{CLAVE_CONFIG[clave]: str(ruta), CLAVE_CONFIG[clave] + "_drive": drive})
        self.mostrar_planilla()

    def elegir_planilla(self):
        datos = self.datos_alta()
        ruta = filedialog.askopenfilename(title=f"Elegir planilla de {datos['titulo']}",
                                          initialdir=datos["planilla"].parent,
                                          filetypes=[("Planilla de Excel", "*.xlsx *.xlsm"), ("Todos", "*.*")])
        if ruta:
            self.fijar_planilla(self.tipo_alta.get(), ruta)  # deja de usar Google Drive para este tipo

    # ---------- Google Drive (con el navegador del asistente: drive_migf.py)
    def elegir_de_drive(self):
        clave = self.tipo_alta.get()
        nombre = agregar_cuentas_migf.TIPOS[clave]["titulo"]
        if not messagebox.askokcancel(
                TITULO, f"Se abre Google Drive en el navegador para elegir la planilla de {nombre}.\n\n"
                        "1. Si lo pide, iniciá sesión con tu cuenta de Google (solo la primera vez).\n"
                        "2. Navegá hasta la planilla y abrila con doble clic.\n\n"
                        "El asistente la toma sola y cierra el navegador."):
            return
        previa = self.drive_de(clave) or {}
        carpeta = previa.get("carpeta") or leer_config().get("drive_carpeta")
        args = ["drive", "elegir"] + ([carpeta] if carpeta else [])

        def al_terminar(codigo, marcas):
            if codigo or not marcas:
                return  # el registro ya muestra qué pasó (cancelado, sin sesión, etc.)
            elegida = marcas[-1]
            if elegida.get("carpeta"):
                guardar_config(drive_carpeta=elegida["carpeta"])
            self.fijar_planilla(clave, elegida["ruta"], {"id": elegida["id"], "nombre": elegida["nombre"],
                                                         "carpeta": elegida.get("carpeta")})

        self.correr(args, al_terminar=al_terminar)

    def con_planillas_al_dia(self, claves, seguir):
        """Antes de usar las planillas de esos tipos, baja de Google Drive la versión actual de las que
        vienen de ahí. Si no se puede, ofrece seguir con la última copia bajada."""
        pendientes = [c for c in claves if self.drive_de(c)]
        if not pendientes:
            seguir()
            return
        clave, drive = pendientes[0], self.drive_de(pendientes[0])

        def al_terminar(codigo, marcas):
            if not codigo and marcas:
                self.fijar_planilla(clave, marcas[-1]["ruta"], drive)
            elif not messagebox.askyesno(
                    TITULO, "No se pudo actualizar la planilla desde Google Drive (ver el registro). ¿Seguir con "
                            f"la última copia bajada?\n{agregar_cuentas_migf.TIPOS[clave]['planilla']}"):
                return
            self.con_planillas_al_dia(pendientes[1:], seguir)

        self.correr(["drive", "bajar", drive["id"], drive["nombre"]], al_dia=True, al_terminar=al_terminar)

    def mostrar_salida(self):
        self.etiqueta_salida.state(["!readonly"])
        self.etiqueta_salida.delete(0, "end")
        self.etiqueta_salida.insert(0, str(self.salida_facturas))
        self.etiqueta_salida.state(["readonly"])

    def elegir_salida(self):
        actual = self.salida_facturas if self.salida_facturas.exists() else BASE
        ruta = filedialog.askdirectory(title="Carpeta donde guardar los recibos", initialdir=str(actual))
        if ruta:
            self.salida_facturas = Path(ruta)
            guardar_config(carpeta_facturas=str(self.salida_facturas))
            self.mostrar_salida()

    def verificar(self):
        if messagebox.askokcancel(TITULO, f"Se recorre Mis cuentas para controlar que estén las cuentas de "
                                  f"{self.datos_alta()['titulo']} de la planilla. No se modifica nada en el sitio "
                                  "(puede tardar varios minutos). ¿Continuar?"):
            self.correr(["agregar", self.tipo_alta.get(), "verificar"])

    def descargar(self):
        tipo = self.tipo.get().strip()
        args = ["facturas", "descargar"] + ([] if tipo in ("", TIPOS[0]) else [tipo])
        self.correr(args + [self.si_existe.get()])

    def descargar_cuentas(self):
        cuentas = self.cuenta_descarga.get().replace(",", " ").split()
        if not cuentas or not all(c.isdigit() for c in cuentas):
            messagebox.showwarning(TITULO, "Escribí la cuenta corriente (solo números); si son varias, "
                                   "separadas por espacio.")
            return
        self.correr(["facturas", "descargar", "cuenta", *cuentas, self.si_existe.get()])

    def cargar_n(self):
        try:
            n = int(self.cantidad.get())
            assert n > 0
        except (ValueError, AssertionError):
            messagebox.showwarning(TITULO, "Indicá una cantidad válida (1 o más).")
            return
        nombre = self.datos_alta()["titulo"]
        if messagebox.askokcancel(TITULO, f"Se agregarán hasta {n} cuentas pendientes de {nombre} a Mis cuentas. "
                                  "¿Continuar?"):
            self.correr(["agregar", self.tipo_alta.get(), "cargar", str(n)])

    def cargar_todas(self):
        datos = self.datos_alta()
        if messagebox.askokcancel(TITULO, f"Se agregarán TODAS las cuentas pendientes de {datos['titulo']} "
                                  f"(planilla {datos['planilla'].name}) a Mis cuentas. Conviene haber probado "
                                  "antes con pocas. ¿Continuar?"):
            self.correr(["agregar", self.tipo_alta.get(), "cargar", "todas"])

    def quitar(self):
        if self.proceso:
            return
        cuenta = self.cuenta.get().strip()
        if not cuenta.isdigit():
            messagebox.showwarning(TITULO, "Escribí la cuenta corriente (solo números).")
            return
        clave = self.tipo_quitar.get()
        self.con_planillas_al_dia([clave], lambda: self.quitar_cuenta(cuenta, clave))

    def quitar_cuenta(self, cuenta, clave="contribucion"):
        self.estado.config(text="Consultando la planilla…")
        self.update_idletasks()
        titulo = agregar_cuentas_migf.TIPOS[clave]["titulo"]
        try:
            agregar_cuentas_migf.usar_tipo(clave)
            try:
                a_quitar, _ = eliminar_cuentas_migf.objetivos()
            finally:
                agregar_cuentas_migf.usar_tipo("contribucion")
        except SystemExit as e:  # leer_planilla termina el programa si algo falta
            messagebox.showerror(TITULO, f"No se pudo leer la planilla:\n{e}")
            self.estado.config(text="Listo.")
            return
        except Exception as e:
            messagebox.showerror(TITULO, f"No se pudo leer la planilla:\n{e}")
            self.estado.config(text="Listo.")
            return
        self.estado.config(text="Listo.")
        datos = a_quitar.get(cuenta)
        if not datos:
            messagebox.showwarning(TITULO, f"La cuenta {cuenta} no está en la grilla \"NO PAGAR o PAGAN LOS ...\" "
                                   f"de la planilla de {titulo} (o no se puede identificar), así que no se quita.")
            return
        if messagebox.askokcancel(
                TITULO, f"Se va a QUITAR de Mis cuentas ({titulo}):\n\nCuenta corriente: {cuenta}\nPadrón: {datos['padron']}\n"
                        f"Dirección: {datos['direccion']}\n\nNo se puede deshacer y llegará un correo. ¿Continuar?",
                icon="warning"):
            self.correr(["quitar", clave, "eliminar", cuenta], al_dia=True)  # la planilla se acaba de actualizar

    # ================================================================ ejecución
    def comando(self, args):
        if getattr(sys, "frozen", False):
            return [sys.executable, *args]
        return [sys.executable, str(Path(__file__).with_name("migf.py")), *args]

    def correr(self, args, nota=None, al_dia=False, al_terminar=None):
        """Corre un programa en un proceso aparte. al_terminar(codigo, marcas) se llama al final con las
        líneas "@@DRIVE {...}" / "@@PAGOS {...}" que haya informado."""
        if self.proceso:
            return
        if not al_dia and args[0] in ("agregar", "quitar") and "explorar" not in args:
            claves = [args[1]] if args[1] in agregar_cuentas_migf.TIPOS else ["contribucion"]
            self.con_planillas_al_dia(claves, lambda: self.correr(args, nota, al_dia=True, al_terminar=al_terminar))
            return
        self.al_terminar, self.marcas = al_terminar, []
        DETENER.unlink(missing_ok=True)
        entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
                   "MIGF_SALIDA": str(self.salida_facturas),
                   **{d["variable"]: str(d["planilla"]) for d in agregar_cuentas_migf.TIPOS.values()}}
        if self.registro.tag_ranges("vacio"):
            self.registro.delete("1.0", "end")
        self.escribir(f"\n=== {' '.join(args)} ===\n", "titulo")
        if nota:
            self.escribir(nota + "\n", "info")
        try:
            self.proceso = subprocess.Popen(
                self.comando(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                env=entorno, cwd=str(BASE), text=True, encoding="utf-8", errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            self.escribir(f"!! No se pudo iniciar: {e}\n", "aviso")
            return
        self.corrida = {"args": args, "inicio": time.time(), "ok": 0, "errores": 0, "total": None}
        self.mostrar_contadores()
        for b in self.botones:
            b.state(["disabled"])
        self.detener.config(state="normal")
        self.estado.config(text="En curso… " + " ".join(a if len(a) < 40 else "…" + a[-30:] for a in args))
        self.progreso.config(mode="indeterminate", value=0)
        self.progreso.start(12)
        threading.Thread(target=self.leer, args=(self.proceso,), daemon=True).start()

    def leer(self, proceso):
        for linea in proceso.stdout:
            self.salida.put(linea)
        proceso.wait()
        self.salida.put(None)

    def drenar(self):
        try:
            while True:
                linea = self.salida.get_nowait()
                if linea is None:
                    self.terminar()
                elif linea.startswith(("@@DRIVE ", "@@PAGOS ", "@@DEUDA ")):  # resultados para la ventana, no se muestran
                    marca, _, datos = linea[2:].partition(" ")
                    try:
                        self.marcas.append({**json.loads(datos), "_marca": marca})
                    except ValueError:
                        pass
                else:
                    self.seguir_linea(linea)
                    self.escribir(linea, self.etiqueta_de(linea))
        except queue.Empty:
            pass
        self.after(100, self.drenar)

    @staticmethod
    def etiqueta_de(linea):
        if "!!" in linea or "Traceback" in linea:
            return "aviso"
        if re.match(r"\s+(OK\s|AGREGADA|ELIMINADA)", linea) or re.match(r"\s+\d+: Pago en fecha", linea):
            return "ok"
        if linea.startswith(">>"):
            return "info"
        return None

    def seguir_linea(self, linea):
        """Contadores y progreso a partir de lo que informa el programa."""
        etiqueta = self.etiqueta_de(linea)
        if etiqueta == "ok" or re.match(r"\s+\d+: Pago ", linea):
            self.corrida["ok"] = self.corrida.get("ok", 0) + 1
        elif etiqueta == "aviso" or re.match(r"\s+(ERROR|RECHAZADA)", linea):
            self.corrida["errores"] = self.corrida.get("errores", 0) + 1
        hecho = PROGRESO.match(linea.strip("\n"))
        faltan = FALTAN.search(linea)
        if hecho:
            self.fijar_progreso(int(hecho.group(1)) - 1, int(hecho.group(2)),
                                f"Cuenta {hecho.group(1)} de {hecho.group(2)}")
        elif faltan:
            total = self.corrida.get("total") or int(faltan.group(1))
            self.corrida["total"] = total
            self.fijar_progreso(total - int(faltan.group(1)), total,
                                f"Revisadas {total - int(faltan.group(1))} de {total}")
        elif linea.startswith(">> Página "):
            self.estado.config(text="En curso · " + linea[3:].strip()[:70])
        self.mostrar_contadores()

    def fijar_progreso(self, hecho, total, texto):
        self.progreso.stop()
        self.progreso.config(mode="determinate", maximum=max(total, 1), value=hecho)
        self.estado.config(text=texto)

    def mostrar_contadores(self):
        for c, n, simbolo in ((self.chip_ok, self.corrida.get("ok", 0), "✓"),
                              (self.chip_error, self.corrida.get("errores", 0), "✗")):
            if n:
                c.config(text=f"{simbolo} {n}")
                c.pack(side="left", padx=(8, 0))
            else:
                c.pack_forget()

    def reloj(self):
        if self.proceso and self.corrida.get("inicio"):
            s = int(time.time() - self.corrida["inicio"])
            self.tiempo.config(text=f"{s // 60:02d}:{s % 60:02d} transcurrido")
        self.after(1000, self.reloj)

    def terminar(self):
        codigo = self.proceso.returncode if self.proceso else None
        self.proceso = None
        DETENER.unlink(missing_ok=True)
        self.progreso.stop()
        self.progreso.config(mode="determinate", value=0)
        for b in self.botones:
            b.state(["!disabled"])
        self.detener.config(state="disabled")
        s = int(time.time() - self.corrida.get("inicio", time.time()))
        self.tiempo.config(text=f"duró {s // 60:02d}:{s % 60:02d}" if s else "")
        resumen = ", ".join(t for t in (f"{self.corrida.get('ok', 0)} ok" if self.corrida.get("ok") else "",
                                        f"{self.corrida.get('errores', 0)} con error" if self.corrida.get("errores")
                                        else "") if t)
        self.estado.config(text=("Listo." if not codigo else f"Terminó con errores (código {codigo}).")
                           + (f"  {resumen}." if resumen else ""))
        self.escribir("=== fin ===\n" if not codigo else f"=== fin (código {codigo}) ===\n", "titulo")
        self.anotar_actividad(codigo)
        self.actualizar_recientes()
        if self.vista_actual_es("agregar"):
            self.actualizar_resumen()
        al_terminar, self.al_terminar = self.al_terminar, None
        if al_terminar:
            al_terminar(codigo, self.marcas)

    def pedir_detener(self):
        DETENER.write_text("detener", encoding="utf-8")
        self.corrida["detenido"] = True
        self.detener.config(state="disabled")
        self.estado.config(text="Deteniendo: termina la cuenta en curso y se frena.")

    def escribir(self, texto, etiqueta=None):
        self.registro.insert("end", texto, etiqueta or ())
        self.registro.see("end")

    def cerrar(self):
        if self.proceso and not messagebox.askyesno(
                TITULO, "Hay un programa en curso. Si cerrás la ventana se corta de golpe. ¿Cerrar igual?"):
            return
        if self.proceso:
            self.proceso.terminate()
        DETENER.unlink(missing_ok=True)
        self.destroy()


def abrir_ventana():
    try:  # nitidez en pantallas con escala mayor a 100 %
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    Ventana().mainloop()


if __name__ == "__main__":
    abrir_ventana()
