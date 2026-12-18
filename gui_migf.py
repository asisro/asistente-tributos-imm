"""Ventana gráfica de "Asistente de Tributos Intendencia Montevideo".

No reimplementa nada: cada botón corre el mismo programa que la línea de comandos (en un proceso
aparte) y muestra su salida en el panel de registro.
"""
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

import agregar_cuentas_migf
import descargar_facturas_migf
import eliminar_cuentas_migf
from descargar_facturas_migf import BASE, DETENER

TITULO = "Asistente de Tributos Intendencia Montevideo"
CONFIG = BASE / "configuracion.json"
TIPOS = ["(todos)", "TRIBUTOS DOMICILIARIOS", "ADICIONAL MERCANTIL", "CONTRIBUCION INMOBILIARIA"]
CLAVE_CONFIG = {"contribucion": "planilla", "tributos": "planilla_tributos", "mercantil": "planilla_mercantil"}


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


class Ventana(tk.Tk):
    def __init__(self):
        super().__init__()
        try:  # version.txt lo escribe armar_actualizador.py junto al exe
            version = (BASE / "version.txt").read_text(encoding="utf-8").strip()
        except OSError:
            version = ""
        self.title(f"{TITULO} — versión {version}" if version else TITULO)
        self.geometry("900x700")
        self.minsize(760, 560)
        self.proceso = None
        self.salida = queue.Queue()
        self.botones = []  # se deshabilitan mientras corre un programa
        self.al_terminar, self.marcas = None, []
        # Una planilla por tipo de cuenta, recordada en configuracion.json ("planilla" = Contribución)
        config = leer_config()
        self.tipo_alta = tk.StringVar(value="contribucion")
        for clave in agregar_cuentas_migf.TIPOS:
            guardada = config.get(CLAVE_CONFIG[clave])
            if guardada:
                agregar_cuentas_migf.TIPOS[clave]["planilla"] = Path(guardada)
        agregar_cuentas_migf.usar_tipo("contribucion")  # la pestaña Quitar trabaja con la de Contribución

        ttk.Label(self, text=TITULO, font=("Segoe UI", 15, "bold")).pack(anchor="w", padx=12, pady=(10, 0))
        ttk.Label(self, text="Mi gestión de facturas · mi.montevideo.gub.uy. El inicio de sesión se hace en "
                             "la ventana del navegador que se abre.", foreground="#555").pack(anchor="w", padx=12)

        libro = ttk.Notebook(self)
        libro.pack(fill="x", padx=12, pady=10)
        self.pestana_facturas(libro)
        self.pestana_agregar(libro)
        self.pestana_quitar(libro)
        self.pestana_pagos(libro)

        barra = ttk.Frame(self)
        barra.pack(fill="x", padx=12)
        self.estado = ttk.Label(barra, text="Listo.")
        self.estado.pack(side="left")
        self.detener = ttk.Button(barra, text="Detener", command=self.pedir_detener, state="disabled")
        self.detener.pack(side="right")
        ttk.Button(barra, text="Limpiar registro", command=lambda: self.registro.delete("1.0", "end")
                   ).pack(side="right", padx=6)
        self.progreso = ttk.Progressbar(self, mode="indeterminate")
        self.progreso.pack(fill="x", padx=12, pady=6)

        self.registro = scrolledtext.ScrolledText(self, height=16, font=("Consolas", 10), wrap="word")
        self.registro.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.registro.tag_config("aviso", foreground="#b00020")
        self.registro.tag_config("info", foreground="#0b5ed7")
        self.registro.tag_config("titulo", font=("Consolas", 10, "bold"))
        self.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.after(100, self.drenar)

    # ---------- pestañas
    def boton(self, padre, texto, comando, **kw):
        b = ttk.Button(padre, text=texto, command=comando, **kw)
        self.botones.append(b)
        return b

    def pestana_facturas(self, libro):
        f = ttk.Frame(libro, padding=12)
        libro.add(f, text="Descargar facturas")
        ttk.Label(f, wraplength=820, text="Descarga la última factura de cada cuenta (recorre todas las páginas). "
                  "Los PDF quedan en la carpeta de destino, una subcarpeta por tipo de cuenta.").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        ttk.Label(f, text="Carpeta de destino:").grid(row=1, column=0, sticky="w", pady=(0, 6))
        self.etiqueta_salida = ttk.Label(f, foreground="#0b5ed7", wraplength=480)
        self.etiqueta_salida.grid(row=1, column=1, sticky="w", padx=6, pady=(0, 6))
        self.boton(f, "Elegir carpeta…", self.elegir_salida).grid(row=1, column=2, padx=6, pady=(0, 6))
        self.boton(f, "Abrir carpeta de PDF", lambda: abrir_ruta(self.salida_facturas)).grid(
            row=1, column=3, pady=(0, 6))
        ttk.Label(f, text="Si el recibo ya existe:").grid(row=2, column=0, sticky="w", pady=(0, 8))
        self.si_existe = tk.StringVar(value=leer_config().get("si_existe", "saltear"))
        opciones = ttk.Frame(f)
        opciones.grid(row=2, column=1, columnspan=3, sticky="w", padx=6, pady=(0, 8))
        for valor, texto in (("saltear", "Saltearlo (no se baja de nuevo)"), ("sobrescribir", "Sobrescribirlo")):
            r = ttk.Radiobutton(opciones, text=texto, value=valor, variable=self.si_existe,
                                command=lambda: guardar_config(si_existe=self.si_existe.get()))
            r.pack(side="left", padx=(0, 16))
            self.botones.append(r)
        self.salida_facturas = Path(leer_config().get("carpeta_facturas") or descargar_facturas_migf.SALIDA)
        self.mostrar_salida()
        ttk.Label(f, text="Tipo de cuenta:").grid(row=3, column=0, sticky="w")
        self.tipo = ttk.Combobox(f, values=TIPOS, width=34)
        self.tipo.set(TIPOS[0])
        self.tipo.grid(row=3, column=1, sticky="w", padx=6)
        self.boton(f, "Descargar", self.descargar).grid(row=3, column=2, padx=6)
        ttk.Label(f, text="Cuenta corriente:").grid(row=4, column=0, sticky="w", pady=(8, 0))
        self.cuenta_descarga = ttk.Entry(f, width=36)
        self.cuenta_descarga.grid(row=4, column=1, sticky="w", padx=6, pady=(8, 0))
        self.cuenta_descarga.bind("<Return>", lambda _e: self.descargar_cuentas())
        self.boton(f, "Descargar esa cuenta", self.descargar_cuentas).grid(row=4, column=2, columnspan=2,
                                                                           sticky="w", padx=6, pady=(8, 0))
        ttk.Label(f, foreground="#555", text="(varias cuentas: separadas por espacio)").grid(
            row=5, column=1, sticky="w", padx=6)
        ttk.Separator(f).grid(row=6, column=0, columnspan=4, sticky="ew", pady=10)
        self.boton(f, "Abrir Mis cuentas para navegar a mano", lambda: self.correr(
            ["facturas", "abrir"], "Navegador abierto. Se cierra al cerrar su ventana.")
        ).grid(row=7, column=0, columnspan=2, sticky="w")
        ttk.Label(f, foreground="#555", text="No hace nada más: queda la sesión abierta para usarla "
                  "a mano.").grid(row=7, column=2, columnspan=2, sticky="w")

    def pestana_agregar(self, libro):
        f = ttk.Frame(libro, padding=12)
        libro.add(f, text="Agregar cuentas")
        ttk.Label(f, wraplength=820, text="Carga en Mis cuentas las cuentas del tipo elegido, leyendo su planilla "
                  "(solo la grilla de arriba, \"PAGAMOS NOSOTROS\", de la primera hoja). Si una fila falla, se "
                  "anota la causa y sigue. Lo ya agregado no se repite.").grid(
            row=0, column=0, columnspan=5, sticky="w", pady=(0, 8))
        ttk.Label(f, text="Tipo de cuenta:").grid(row=1, column=0, sticky="w")
        tipos = ttk.Frame(f)
        tipos.grid(row=1, column=1, columnspan=4, sticky="w", padx=6)
        for clave, datos in agregar_cuentas_migf.TIPOS.items():
            r = ttk.Radiobutton(tipos, text=datos["titulo"], value=clave, variable=self.tipo_alta,
                                command=self.mostrar_planilla)
            r.pack(side="left", padx=(0, 16))
            self.botones.append(r)
        ttk.Label(f, text="Planilla:").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.etiqueta_planilla = ttk.Label(f, foreground="#0b5ed7", wraplength=520)
        self.etiqueta_planilla.grid(row=2, column=1, columnspan=2, sticky="w", padx=6, pady=(6, 0))
        origen = ttk.Frame(f)
        origen.grid(row=2, column=3, columnspan=2, sticky="e", pady=(6, 0))
        self.boton(origen, "Elegir de la PC…", self.elegir_planilla).pack(side="left")
        self.boton(origen, "Elegir de Google Drive…", self.elegir_de_drive).pack(side="left", padx=(6, 0))
        self.mostrar_planilla()
        self.boton(f, "1. Revisar (sin navegador)", lambda: self.correr(["agregar", self.tipo_alta.get(), "revisar"])
                   ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.boton(f, "Explorar formulario", lambda: self.correr(["agregar", self.tipo_alta.get(), "explorar"],
                   "Solo captura el formulario; no guarda nada.")).grid(row=3, column=2, pady=(10, 0))
        ttk.Label(f, text="2. Cargar solo las primeras").grid(row=4, column=0, sticky="w", pady=(8, 0))
        self.cantidad = tk.Spinbox(f, from_=1, to=500, width=5)
        self.cantidad.delete(0, "end")
        self.cantidad.insert(0, "1")
        self.cantidad.grid(row=4, column=1, sticky="w", pady=(8, 0))
        self.boton(f, "Cargar esa cantidad", self.cargar_n).grid(row=4, column=2, pady=(8, 0))
        self.boton(f, "3. Cargar todas las pendientes", self.cargar_todas).grid(row=4, column=3, columnspan=2,
                                                                                pady=(8, 0))
        self.boton(f, "Abrir vista previa", lambda: abrir_ruta(self.datos_alta()["vista_previa"])
                   ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.boton(f, "Abrir registro de cuentas agregadas", lambda: abrir_ruta(self.datos_alta()["registro"])
                   ).grid(row=5, column=2, columnspan=2, pady=(10, 0))
        ttk.Separator(f).grid(row=6, column=0, columnspan=5, sticky="ew", pady=10)
        self.boton(f, "Verificar en Mis cuentas", self.verificar).grid(row=7, column=0, columnspan=2, sticky="w")
        self.boton(f, "Abrir verificación", lambda: abrir_ruta(self.datos_alta()["verificacion"])
                   ).grid(row=7, column=2, columnspan=2)
        ttk.Label(f, foreground="#555", wraplength=820, text="Verificar recorre Mis cuentas y controla que cada "
                  "cuenta a cargar de la planilla esté en el sitio. No modifica nada; las que falten quedan "
                  "pendientes y \"Cargar\" las vuelve a intentar.").grid(row=8, column=0, columnspan=5,
                                                                         sticky="w", pady=(6, 0))

    def pestana_quitar(self, libro):
        f = ttk.Frame(libro, padding=12)
        libro.add(f, text="Quitar una cuenta")
        ttk.Label(f, wraplength=820, text="Quita de Mis cuentas UNA cuenta, indicando su cuenta corriente. Solo "
                  "se quita si figura en la grilla \"NO PAGAR o PAGAN LOS PROP.\" de la planilla y coincide el "
                  "padrón. La baja no se deshace y llega un correo por cada una. Para quitar varias a la vez "
                  "se usa la línea de comandos.").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        ttk.Label(f, text="Cuenta corriente:").grid(row=1, column=0, sticky="w")
        self.cuenta = ttk.Entry(f, width=18)
        self.cuenta.grid(row=1, column=1, sticky="w", padx=6)
        self.cuenta.bind("<Return>", lambda _e: self.quitar())
        self.boton(f, "Quitar cuenta", self.quitar).grid(row=1, column=2, padx=6)
        self.boton(f, "Abrir registro de bajas", lambda: abrir_ruta(eliminar_cuentas_migf.REGISTRO)
                   ).grid(row=1, column=3)

    def pestana_pagos(self, libro):
        f = ttk.Frame(libro, padding=12)
        libro.add(f, text="Verificador de pagos")
        ttk.Label(f, wraplength=820, text="Revisa en el sitio el estado de la última factura de cada cuenta de la "
                  "planilla (Pago en fecha, Pago con atraso, A vencer…) y lo anota en una columna \"Pago\" al final "
                  "de la tabla. La planilla elegida no se modifica: se guarda una copia con la columna en la misma "
                  "carpeta. No se modifica nada en el sitio.").grid(row=0, column=0, columnspan=4, sticky="w",
                                                                      pady=(0, 8))
        ttk.Label(f, text="Tributo:").grid(row=1, column=0, sticky="w")
        self.tipo_pagos = tk.StringVar(value=leer_config().get("pagos_tipo", "contribucion"))
        tipos = ttk.Frame(f)
        tipos.grid(row=1, column=1, columnspan=3, sticky="w", padx=6)
        for clave, datos in agregar_cuentas_migf.TIPOS.items():
            r = ttk.Radiobutton(tipos, text=datos["titulo"], value=clave, variable=self.tipo_pagos,
                                command=self.mostrar_planilla_pagos)
            r.pack(side="left", padx=(0, 16))
            self.botones.append(r)
        ttk.Label(f, text="Planilla:").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.etiqueta_pagos = ttk.Label(f, foreground="#0b5ed7", wraplength=560)
        self.etiqueta_pagos.grid(row=2, column=1, columnspan=2, sticky="w", padx=6, pady=(6, 0))
        self.boton(f, "Elegir planilla…", self.elegir_planilla_pagos).grid(row=2, column=3, sticky="e", pady=(6, 0))
        self.mostrar_planilla_pagos()
        self.boton(f, "Verificar pagos", self.verificar_pagos).grid(row=3, column=0, columnspan=2, sticky="w",
                                                                    pady=(10, 0))
        self.boton(f, "Abrir última planilla con pagos", lambda: abrir_ruta(
            leer_config().get("pagos_resultado") or "")).grid(row=3, column=2, columnspan=2, sticky="e",
                                                              pady=(10, 0))

    # ---------- acciones
    def planilla_pagos(self):
        """Planilla elegida en esta pestaña para el tributo; si no se eligió, la de "Agregar cuentas"."""
        clave = self.tipo_pagos.get()
        return Path(leer_config().get(f"pagos_planilla_{clave}") or agregar_cuentas_migf.TIPOS[clave]["planilla"])

    def mostrar_planilla_pagos(self):
        guardar_config(pagos_tipo=self.tipo_pagos.get())
        self.etiqueta_pagos.config(text=str(self.planilla_pagos()))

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
                if messagebox.askyesno(TITULO, f"Se guardó la planilla con la columna \"Pago\":\n"
                                       f"{hechas[-1]['ruta']}\n\n¿Abrirla?"):
                    abrir_ruta(hechas[-1]["ruta"])

        self.correr(["pagos", self.tipo_pagos.get(), str(ruta)], al_terminar=al_terminar)

    def datos_alta(self):
        return agregar_cuentas_migf.TIPOS[self.tipo_alta.get()]

    def drive_de(self, clave):
        """Planilla de Google Drive elegida para ese tipo ({'id', 'nombre', ...}) o None si es de la PC."""
        return leer_config().get(CLAVE_CONFIG[clave] + "_drive")

    def mostrar_planilla(self):
        clave = self.tipo_alta.get()
        drive = self.drive_de(clave)
        texto = (f"Google Drive: {drive['nombre']}  (se baja la versión actual en cada uso)" if drive
                 else str(agregar_cuentas_migf.TIPOS[clave]["planilla"]))
        self.etiqueta_planilla.config(text=texto)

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
        self.etiqueta_salida.config(text=str(self.salida_facturas))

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
        self.con_planillas_al_dia(["contribucion"], lambda: self.quitar_cuenta(cuenta))

    def quitar_cuenta(self, cuenta):
        self.estado.config(text="Consultando la planilla…")
        self.update_idletasks()
        try:
            a_quitar, _ = eliminar_cuentas_migf.objetivos()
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
            messagebox.showwarning(TITULO, f"La cuenta {cuenta} no está en la grilla \"NO PAGAR o PAGAN LOS "
                                   "PROP.\" de la planilla (o no se puede identificar), así que no se quita.")
            return
        if messagebox.askokcancel(
                TITULO, f"Se va a QUITAR de Mis cuentas:\n\nCuenta corriente: {cuenta}\nPadrón: {datos['padron']}\n"
                        f"Dirección: {datos['direccion']}\n\nNo se puede deshacer y llegará un correo. ¿Continuar?",
                icon="warning"):
            self.correr(["quitar", "eliminar", cuenta], al_dia=True)  # la planilla se acaba de actualizar

    # ---------- ejecución
    def comando(self, args):
        if getattr(sys, "frozen", False):
            return [sys.executable, *args]
        return [sys.executable, str(Path(__file__).with_name("migf.py")), *args]

    def correr(self, args, nota=None, al_dia=False, al_terminar=None):
        """Corre un programa en un proceso aparte. al_terminar(codigo, marcas) se llama al final con las
        líneas "@@DRIVE {...}" que haya informado (resultado de drive_migf)."""
        if self.proceso:
            return
        if not al_dia and args[0] in ("agregar", "quitar") and "explorar" not in args:
            claves = [args[1]] if args[0] == "agregar" and args[1] in agregar_cuentas_migf.TIPOS else ["contribucion"]
            self.con_planillas_al_dia(claves, lambda: self.correr(args, nota, al_dia=True, al_terminar=al_terminar))
            return
        self.al_terminar, self.marcas = al_terminar, []
        DETENER.unlink(missing_ok=True)
        entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
                   "MIGF_SALIDA": str(self.salida_facturas),
                   **{d["variable"]: str(d["planilla"]) for d in agregar_cuentas_migf.TIPOS.values()}}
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
        for b in self.botones:
            b.state(["disabled"])
        self.detener.config(state="normal")
        self.estado.config(text="En curso… " + " ".join(args))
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
                elif linea.startswith(("@@DRIVE ", "@@PAGOS ")):  # resultados para la ventana, no se muestran
                    marca, _, datos = linea[2:].partition(" ")
                    try:
                        self.marcas.append({**json.loads(datos), "_marca": marca})
                    except ValueError:
                        pass
                else:
                    self.escribir(linea, "aviso" if "!!" in linea or "Traceback" in linea
                                  else "info" if linea.startswith(">>") else None)
        except queue.Empty:
            pass
        self.after(100, self.drenar)

    def terminar(self):
        codigo = self.proceso.returncode if self.proceso else None
        self.proceso = None
        DETENER.unlink(missing_ok=True)
        self.progreso.stop()
        for b in self.botones:
            b.state(["!disabled"])
        self.detener.config(state="disabled")
        self.estado.config(text="Listo." if not codigo else f"Terminó con errores (código {codigo}).")
        self.escribir("=== fin ===\n" if not codigo else f"=== fin (código {codigo}) ===\n", "titulo")
        al_terminar, self.al_terminar = self.al_terminar, None
        if al_terminar:
            al_terminar(codigo, self.marcas)

    def pedir_detener(self):
        DETENER.write_text("detener", encoding="utf-8")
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
