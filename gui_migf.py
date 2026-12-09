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
TIPOS = ["(todos)", "TRIBUTOS DOMICILIARIOS", "CONTRIBUCION INMOBILIARIA"]


def leer_config():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def abrir_ruta(ruta):
    ruta = Path(ruta)
    if not ruta.exists():
        messagebox.showinfo(TITULO, f"Todavía no existe:\n{ruta}")
        return
    os.startfile(ruta)


class Ventana(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(TITULO)
        self.geometry("900x700")
        self.minsize(760, 560)
        self.proceso = None
        self.salida = queue.Queue()
        self.botones = []  # se deshabilitan mientras corre un programa
        self.planilla = Path(leer_config().get("planilla") or agregar_cuentas_migf.PLANILLA)
        self.fijar_planilla(self.planilla, guardar=False)

        ttk.Label(self, text=TITULO, font=("Segoe UI", 15, "bold")).pack(anchor="w", padx=12, pady=(10, 0))
        ttk.Label(self, text="Mi gestión de facturas · mi.montevideo.gub.uy. El inicio de sesión se hace en "
                             "la ventana del navegador que se abre.", foreground="#555").pack(anchor="w", padx=12)

        libro = ttk.Notebook(self)
        libro.pack(fill="x", padx=12, pady=10)
        self.pestana_facturas(libro)
        self.pestana_agregar(libro)
        self.pestana_quitar(libro)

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
                  "Los PDF quedan en facturas_descargadas, una carpeta por tipo de cuenta.").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        ttk.Label(f, text="Tipo de cuenta:").grid(row=1, column=0, sticky="w")
        self.tipo = ttk.Combobox(f, values=TIPOS, width=34)
        self.tipo.set(TIPOS[0])
        self.tipo.grid(row=1, column=1, sticky="w", padx=6)
        self.boton(f, "Descargar", self.descargar).grid(row=1, column=2, padx=6)
        self.boton(f, "Abrir carpeta de PDF", lambda: abrir_ruta(descargar_facturas_migf.SALIDA)).grid(row=1, column=3)
        ttk.Separator(f).grid(row=2, column=0, columnspan=4, sticky="ew", pady=10)
        self.boton(f, "Abrir Mis cuentas para navegar a mano", lambda: self.correr(
            ["facturas", "abrir"], "Navegador abierto. Se cierra al cerrar su ventana.")
        ).grid(row=3, column=0, columnspan=2, sticky="w")
        ttk.Label(f, foreground="#555", text="No hace nada más: queda la sesión abierta para usarla "
                  "a mano.").grid(row=3, column=2, columnspan=2, sticky="w")

    def pestana_agregar(self, libro):
        f = ttk.Frame(libro, padding=12)
        libro.add(f, text="Agregar cuentas")
        ttk.Label(f, wraplength=820, text="Carga en Mis cuentas las de Contribución Inmobiliaria de la planilla "
                  "(solo la grilla de arriba de la primera hoja). Si una fila falla, se anota la causa y sigue. "
                  "Lo ya agregado no se repite.").grid(row=0, column=0, columnspan=5, sticky="w", pady=(0, 8))
        ttk.Label(f, text="Planilla:").grid(row=1, column=0, sticky="w")
        self.etiqueta_planilla = ttk.Label(f, text=str(self.planilla), foreground="#0b5ed7")
        self.etiqueta_planilla.grid(row=1, column=1, columnspan=3, sticky="w", padx=6)
        self.boton(f, "Elegir planilla…", self.elegir_planilla).grid(row=1, column=4)
        self.boton(f, "1. Revisar (sin navegador)", lambda: self.correr(["agregar", "revisar"])
                   ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.boton(f, "Explorar formulario", lambda: self.correr(["agregar", "explorar"],
                   "Solo captura el formulario; no guarda nada.")).grid(row=2, column=2, pady=(10, 0))
        ttk.Label(f, text="2. Cargar solo las primeras").grid(row=3, column=0, sticky="w", pady=(8, 0))
        self.cantidad = tk.Spinbox(f, from_=1, to=500, width=5)
        self.cantidad.delete(0, "end")
        self.cantidad.insert(0, "1")
        self.cantidad.grid(row=3, column=1, sticky="w", pady=(8, 0))
        self.boton(f, "Cargar esa cantidad", self.cargar_n).grid(row=3, column=2, pady=(8, 0))
        self.boton(f, "3. Cargar todas las pendientes", self.cargar_todas).grid(row=3, column=3, columnspan=2,
                                                                                pady=(8, 0))
        self.boton(f, "Abrir vista previa", lambda: abrir_ruta(agregar_cuentas_migf.VISTA_PREVIA)
                   ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.boton(f, "Abrir registro de cuentas agregadas", lambda: abrir_ruta(agregar_cuentas_migf.REGISTRO)
                   ).grid(row=4, column=2, columnspan=2, pady=(10, 0))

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

    # ---------- acciones
    def fijar_planilla(self, ruta, guardar=True):
        self.planilla = Path(ruta)
        agregar_cuentas_migf.PLANILLA = self.planilla
        if guardar:
            CONFIG.write_text(json.dumps({"planilla": str(self.planilla)}, ensure_ascii=False), encoding="utf-8")
            self.etiqueta_planilla.config(text=str(self.planilla))

    def elegir_planilla(self):
        ruta = filedialog.askopenfilename(title="Elegir planilla", initialdir=self.planilla.parent,
                                          filetypes=[("Planilla de Excel", "*.xlsx *.xlsm"), ("Todos", "*.*")])
        if ruta:
            self.fijar_planilla(ruta)

    def descargar(self):
        tipo = self.tipo.get().strip()
        args = ["facturas", "descargar"] + ([] if tipo in ("", TIPOS[0]) else [tipo])
        self.correr(args)

    def cargar_n(self):
        try:
            n = int(self.cantidad.get())
            assert n > 0
        except (ValueError, AssertionError):
            messagebox.showwarning(TITULO, "Indicá una cantidad válida (1 o más).")
            return
        if messagebox.askokcancel(TITULO, f"Se agregarán hasta {n} cuentas pendientes a Mis cuentas. ¿Continuar?"):
            self.correr(["agregar", "cargar", str(n)])

    def cargar_todas(self):
        if messagebox.askokcancel(TITULO, "Se agregarán TODAS las cuentas pendientes de la planilla a Mis "
                                  "cuentas. Conviene haber probado antes con pocas. ¿Continuar?"):
            self.correr(["agregar", "cargar", "todas"])

    def quitar(self):
        if self.proceso:
            return
        cuenta = self.cuenta.get().strip()
        if not cuenta.isdigit():
            messagebox.showwarning(TITULO, "Escribí la cuenta corriente (solo números).")
            return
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
            self.correr(["quitar", "eliminar", cuenta])

    # ---------- ejecución
    def comando(self, args):
        if getattr(sys, "frozen", False):
            return [sys.executable, *args]
        return [sys.executable, str(Path(__file__).with_name("migf.py")), *args]

    def correr(self, args, nota=None):
        if self.proceso:
            return
        DETENER.unlink(missing_ok=True)
        entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
                   "MIGF_PLANILLA": str(self.planilla)}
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
