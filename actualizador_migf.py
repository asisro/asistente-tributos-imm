#!/usr/bin/env python3
"""
Actualizador del "Asistente de Tributos Intendencia Montevideo".

Se empaqueta como UN solo .exe ("Actualizar Asistente de Tributos.exe") que lleva adentro la versión nueva
(programa.zip, armado por armar_actualizador.py). Al correrlo en otra PC:
  - busca dónde está instalado el asistente (carpeta anotada por el exe, la carpeta del actualizador o la que se elija);
  - reemplaza SOLO los archivos del programa (el .exe, _internal, INSTRUCCIONES.md, version.txt);
  - NO toca los datos: configuracion.json, Planillas, resultados, facturas_descargadas, exploracion
    (la sesión de ID Uruguay está en otra carpeta y tampoco se toca);
  - si en la carpeta elegida no hay asistente, lo instala ahí.

Línea de comandos (para pruebas):  actualizador --carpeta "RUTA" --sin-preguntar [--acceso-directo]
"""
import os
import shutil
import subprocess
import sys
import tkinter as tk
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

NOMBRE = "Asistente de Tributos Intendencia Montevideo"
EXE = NOMBRE + ".exe"
TITULO = "Actualizar " + NOMBRE
DATOS_LOCALES = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / NOMBRE
UBICACION = DATOS_LOCALES / "ubicacion.txt"
ANTERIOR = "_version_anterior"
NUEVA = "_version_nueva"


def paquete():
    """programa.zip: dentro del exe (onefile) o en build\\actualizador al probar desde Python."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent / "build" / "actualizador"))
    return base / "programa.zip"


def version_del_paquete():
    try:
        with zipfile.ZipFile(paquete()) as z:
            return z.read("version.txt").decode("utf-8").strip()
    except (OSError, KeyError, zipfile.BadZipFile):
        return "desconocida"


def version_instalada(carpeta):
    if not (Path(carpeta) / EXE).exists():
        return None
    try:
        return (Path(carpeta) / "version.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return "anterior (sin número de versión)"


def carpeta_propuesta():
    """Dónde está instalado: lo anotado por el exe, o la carpeta del actualizador (o una subcarpeta con el nombre)."""
    candidatas = []
    try:
        candidatas.append(Path(UBICACION.read_text(encoding="utf-8").strip()))
    except OSError:
        pass
    aqui = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    candidatas += [aqui, aqui / NOMBRE]
    for c in candidatas:
        if (c / EXE).exists():
            return c
    return None


def nombres_del_paquete():
    """Elementos de primer nivel que trae el paquete (p. ej. el exe, _internal, INSTRUCCIONES.md, version.txt)."""
    with zipfile.ZipFile(paquete()) as z:
        return sorted({n.split("/")[0] for n in z.namelist() if n.strip("/")})


def borrar(ruta):
    ruta = Path(ruta)
    if ruta.is_dir():
        shutil.rmtree(ruta, ignore_errors=True)
    elif ruta.exists():
        try:
            ruta.unlink()
        except OSError:
            pass


def asistente_abierto(carpeta):
    """¿Corre un asistente DESDE `carpeta`? (Windows deja mover el exe en uso, así que hay que preguntarlo.)
    Solo cuentan los de esa carpeta: en un servidor, el asistente abierto por otro usuario es otra instalación
    (antes se usaba tasklist, que lista los procesos de todos los usuarios, y bloqueaba sin motivo)."""
    destino = os.path.normcase(os.path.abspath(Path(carpeta) / EXE))
    orden = (f"Get-CimInstance Win32_Process -Filter \"Name='{EXE}'\" | "
             "ForEach-Object { $_.ExecutablePath }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", orden], capture_output=True,
                           text=True, errors="replace", timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return False
    # Los procesos de otros usuarios pueden venir sin ruta (sin permisos para verla): se ignoran
    rutas = [os.path.normcase(os.path.abspath(l.strip())) for l in r.stdout.splitlines() if l.strip()]
    return destino in rutas


def actualizar(carpeta, avisar=print):
    """Reemplaza los archivos del programa en `carpeta`. Si algo falla, deja la versión que estaba."""
    carpeta = Path(carpeta)
    if asistente_abierto(carpeta):
        raise RuntimeError(f"El asistente de esta carpeta está abierto:\n{carpeta}\n\nCerralo (también si está "
                           "descargando o agregando cuentas) y volvé a ejecutar el actualizador. No se cambió nada.")
    carpeta.mkdir(parents=True, exist_ok=True)
    nueva, anterior = carpeta / NUEVA, carpeta / ANTERIOR
    borrar(nueva)
    borrar(anterior)  # restos de una actualización anterior que no pudo limpiar

    avisar("Descomprimiendo la versión nueva…")
    with zipfile.ZipFile(paquete()) as z:
        z.extractall(nueva)
    elementos = nombres_del_paquete()

    # 1) Apartar los archivos del programa viejo. Si el asistente está abierto, Windows no deja moverlos.
    avisar("Apartando la versión anterior…")
    anterior.mkdir()
    movidos = []
    try:
        for nombre in elementos:
            if (carpeta / nombre).exists():
                shutil.move(str(carpeta / nombre), str(anterior / nombre))
                movidos.append(nombre)
    except OSError:
        for nombre in movidos:  # deshacer: todo queda como estaba
            shutil.move(str(anterior / nombre), str(carpeta / nombre))
        borrar(anterior)
        borrar(nueva)
        raise RuntimeError("El asistente está abierto (o algún archivo suyo está en uso). Cerralo y volvé a "
                           "ejecutar el actualizador. No se cambió nada.")

    # 2) Poner la versión nueva
    avisar("Copiando la versión nueva…")
    try:
        for nombre in elementos:
            shutil.move(str(nueva / nombre), str(carpeta / nombre))
    except OSError as e:
        for nombre in elementos:  # volver a la versión anterior
            borrar(carpeta / nombre)
        for nombre in movidos:
            shutil.move(str(anterior / nombre), str(carpeta / nombre))
        borrar(nueva)
        borrar(anterior)
        raise RuntimeError(f"No se pudo copiar la versión nueva ({e}). Se dejó la versión anterior.")

    borrar(nueva)
    borrar(anterior)
    (carpeta / "Planillas").mkdir(exist_ok=True)
    try:
        DATOS_LOCALES.mkdir(parents=True, exist_ok=True)
        UBICACION.write_text(str(carpeta), encoding="utf-8")
    except OSError:
        pass
    avisar("Listo.")


def crear_acceso_directo(carpeta):
    """Acceso directo en el Escritorio (con PowerShell: respeta el Escritorio de OneDrive)."""
    exe = str(Path(carpeta) / EXE).replace("'", "''")
    dir_ = str(Path(carpeta)).replace("'", "''")
    orden = ("$e=[Environment]::GetFolderPath('Desktop');"
             f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $e '{NOMBRE}.lnk'));"
             f"$s.TargetPath='{exe}';$s.WorkingDirectory='{dir_}';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", orden],
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False, timeout=60)


class Ventana(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(TITULO)
        self.resizable(False, False)
        self.carpeta = carpeta_propuesta()
        marco = ttk.Frame(self, padding=16)
        marco.pack(fill="both", expand=True)
        ttk.Label(marco, text=TITULO, font=("Segoe UI", 13, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(marco, text=f"Versión que trae este actualizador: {version_del_paquete()}").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.etiqueta = ttk.Label(marco, wraplength=520, justify="left")
        self.etiqueta.grid(row=2, column=0, sticky="w", pady=8)
        ttk.Button(marco, text="Cambiar carpeta…", command=self.elegir).grid(row=2, column=1, sticky="e", padx=(12, 0))
        ttk.Label(marco, text="Se reemplaza solo el programa. La configuración, las planillas, los registros, las "
                              "facturas descargadas y la sesión de ID Uruguay se conservan.",
                  foreground="#555", wraplength=620, justify="left").grid(row=3, column=0, columnspan=2, sticky="w")
        self.acceso = tk.BooleanVar(value=True)
        ttk.Checkbutton(marco, text="Crear acceso directo en el Escritorio", variable=self.acceso).grid(
            row=4, column=0, sticky="w", pady=(8, 0))
        self.estado = ttk.Label(marco, text="", foreground="#0a5")
        self.estado.grid(row=5, column=0, columnspan=2, sticky="w", pady=(8, 0))
        botones = ttk.Frame(marco)
        botones.grid(row=6, column=0, columnspan=2, sticky="e", pady=(12, 0))
        self.boton = ttk.Button(botones, text="Actualizar", command=self.actualizar)
        self.boton.pack(side="left", padx=4)
        ttk.Button(botones, text="Cerrar", command=self.destroy).pack(side="left", padx=4)
        self.mostrar()

    def mostrar(self):
        if self.carpeta is None:
            self.etiqueta.config(text="No se encontró el asistente en esta PC. Elegí con \"Cambiar carpeta…\" "
                                      "dónde está (o dónde instalarlo).")
            self.boton.config(state="disabled")
            return
        instalada = version_instalada(self.carpeta)
        if instalada:
            texto = f"Se actualiza el asistente de:\n{self.carpeta}\n(versión instalada: {instalada})"
            self.boton.config(text="Actualizar", state="normal")
        else:
            texto = f"No hay un asistente en esa carpeta. Se instala en:\n{self.carpeta}"
            self.boton.config(text="Instalar", state="normal")
        self.etiqueta.config(text=texto)

    def elegir(self):
        elegida = filedialog.askdirectory(title="Carpeta del asistente (donde está el .exe)",
                                          initialdir=str(self.carpeta or Path.home()))
        if not elegida:
            return
        elegida = Path(elegida)
        # Si eligió una carpeta sin el asistente, se instala en una subcarpeta con su nombre
        self.carpeta = elegida if (elegida / EXE).exists() or elegida.name == NOMBRE else elegida / NOMBRE
        self.mostrar()

    def avisar(self, texto):
        self.estado.config(text=texto)
        self.update()

    def actualizar(self):
        self.boton.config(state="disabled")
        try:
            actualizar(self.carpeta, self.avisar)
            if self.acceso.get():
                crear_acceso_directo(self.carpeta)
        except Exception as e:
            self.avisar("")
            messagebox.showerror(TITULO, str(e))
            self.mostrar()
            return
        if messagebox.askyesno(TITULO, f"Listo: el asistente quedó en la versión {version_del_paquete()}.\n\n"
                                       "¿Abrirlo ahora?"):
            os.startfile(self.carpeta / EXE)
        self.destroy()


def main():
    args = sys.argv[1:]
    if sys.stdout is None:  # empaquetado sin consola
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if "--carpeta" in args:  # modo sin ventana (pruebas)
        carpeta = Path(args[args.index("--carpeta") + 1])
        print("Versión del paquete:", version_del_paquete())
        print("Instalada:", version_instalada(carpeta))
        if "--sin-preguntar" not in args:
            print("Falta --sin-preguntar")
            return 1
        try:
            actualizar(carpeta)
            if "--acceso-directo" in args:
                crear_acceso_directo(carpeta)
        except RuntimeError as e:
            print("ERROR:", e)
            return 1
        print("Instalada ahora:", version_instalada(carpeta))
        return 0
    Ventana().mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
