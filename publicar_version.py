"""Crea un Release de GitHub para un tag ya subido y le adjunta archivos (normalmente el actualizador).
Uso: .venv\\Scripts\\python.exe publicar_version.py vX.Y.Z "Versión X.Y.Z" notas.md "dist\\Actualizar Asistente de Tributos.exe"
El token se toma de las credenciales de git (git credential fill) y no se muestra. No hace falta tener gh instalado.
Si el release ya existe, solo sube los archivos que falten."""
import json, subprocess, sys, urllib.request, urllib.parse
from pathlib import Path

REPO = "asisro/asistente-tributos-imm"
tag, titulo, notas, *archivos = sys.argv[1:]

cred = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                      capture_output=True, text=True, check=True).stdout
token = dict(l.split("=", 1) for l in cred.splitlines() if "=" in l)["password"]
cab = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
       "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "release-script"}


def pedir(url, datos=None, metodo="GET", tipo="application/json"):
    req = urllib.request.Request(url, data=datos, method=metodo, headers={**cab, "Content-Type": tipo})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read() or b"{}")


try:
    rel = pedir(f"https://api.github.com/repos/{REPO}/releases/tags/{tag}")
    print("Ya existía el release", rel["html_url"])
except urllib.error.HTTPError as e:
    if e.code != 404:
        raise
    cuerpo = json.dumps({"tag_name": tag, "name": titulo, "body": Path(notas).read_text(encoding="utf-8"),
                         "draft": False, "prerelease": False, "make_latest": "true"}).encode()
    rel = pedir(f"https://api.github.com/repos/{REPO}/releases", cuerpo, "POST")
    print("Release creado:", rel["html_url"])

existentes = {a["name"] for a in rel.get("assets", [])}
base = rel["upload_url"].split("{")[0]
for a in archivos:
    p = Path(a)
    nombre = p.name.replace(" ", ".")
    if nombre in existentes:
        print("ya estaba:", nombre)
        continue
    r = pedir(f"{base}?name={urllib.parse.quote(nombre)}", p.read_bytes(), "POST", "application/octet-stream")
    print("subido:", r["name"], r["size"], "bytes")
