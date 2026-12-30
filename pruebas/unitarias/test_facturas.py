"""Facturas y pagos: texto del PDF sin librerías, Tributos vs Adicional mercantil, carpetas de salida,
texto de la columna "Pago", y que la ventana y la línea de comandos conozcan todos los tipos."""
import zlib

import pytest

import descargar_facturas_migf as d
import verificar_pagos_migf as pagos


def pdf(*cadenas, comprimir=True):
    """Un PDF mínimo como las facturas de la Intendencia: un contenido de página con cadenas (...) Tj."""
    contenido = b"BT /F1 9 Tf " + b" ".join(b"(" + c + b") Tj" for c in cadenas) + b" ET"
    if comprimir:
        contenido = zlib.compress(contenido)
    return (b"%PDF-1.4\n1 0 obj\n<< /Length " + str(len(contenido)).encode() + b" >>\nstream\n" + contenido
            + b"\nendstream\nendobj\n%%EOF")


# ------------------------------------------------------------------ texto del PDF
def test_texto_pdf_comprimido():
    assert d.texto_pdf(pdf(b"CONCEPTOS", b"TASA GENERAL")) == "CONCEPTOS TASA GENERAL"


def test_texto_pdf_sin_comprimir():
    assert d.texto_pdf(pdf(b"ADICIONAL MERCANTIL", comprimir=False)) == "ADICIONAL MERCANTIL"


def test_texto_pdf_escapes():
    # \( \) \\ y octal (\323 = Ó en cp1252)
    assert d.texto_pdf(pdf(rb"ADIC.ILUMINACI\323N \(x\) a\\b")) == "ADIC.ILUMINACIÓN (x) a\\b"


def test_texto_pdf_ignora_imagenes():
    imagen = b"%PDF-1.4\nstream\n" + zlib.compress(b"\x89PNG datos binarios") + b"\nendstream\n"
    assert d.texto_pdf(imagen + pdf(b"HOLA")) == "HOLA"


def test_texto_pdf_no_es_pdf():
    assert d.texto_pdf(b"<html>no es un pdf</html>") == ""


# ------------------------------------------------------------------ Tributos o Adicional mercantil
@pytest.mark.parametrize("cadenas, clase", [
    ([b"CONCEPTOS", b"ADICIONAL MERCANTIL", b"$ 1.000"], "mercantil"),
    ([b"ADIC. MERCANTIL"], "mercantil"),
    ([b"TASA GENERAL", b"ADIC.ILUMINACI\\323N"], "tributos"),   # iluminación no es mercantil
    ([b"Tasa  General"], "tributos"),
    ([b"CONTRIBUCION INMOBILIARIA"], None),
])
def test_clase_factura(cadenas, clase):
    assert d.clase_factura(pdf(*cadenas)) == clase


def test_clasificacion_recordada(tmp_path, monkeypatch):
    monkeypatch.setattr(d, "CLASIFICACION", tmp_path / "clasificacion.json")
    assert d.leer_clasificacion() == {}
    d.anotar_clasificacion("6063397", "mercantil")
    d.anotar_clasificacion("660171", "tributos")
    d.anotar_clasificacion("1", None)  # sin clase: no se anota
    assert d.leer_clasificacion() == {"6063397": "mercantil", "660171": "tributos"}


# ------------------------------------------------------------------ nombres y carpetas
@pytest.mark.parametrize("texto, esperado", [
    ("Contribución  Inmobiliaria", "contribucion inmobiliaria"), ("  SANEAMIENTO ", "saneamiento"),
    ("Número de cuenta", "numero de cuenta"), ("¿Pagó? / deuda", "pago? / deuda"),
])
def test_normalizar(texto, esperado):
    assert d.normalizar(texto) == esperado


@pytest.mark.parametrize("tipo, carpeta", [
    ("TRIBUTOS DOMICILIARIOS", "TRIBUTOS DOMICILIARIOS"), ("TARIFA DE SANEAMIENTO", "TARIFA DE SANEAMIENTO"),
    ('A/B: "x"?', "A-B- -x-"), ("  ", "SIN TIPO"), ("fin.", "fin"),
])
def test_carpeta_por_tipo(tipo, carpeta, tmp_path, monkeypatch):
    monkeypatch.setattr(d, "SALIDA", tmp_path)
    assert d.ruta_tipo(tipo) == tmp_path / carpeta


def test_es_tributos():
    assert d.es_tributos("TRIBUTOS DOMICILIARIOS") and not d.es_tributos("TARIFA DE SANEAMIENTO")


# ------------------------------------------------------------------ columna "Pago" del verificador
def fila(estado, fecha_pago="", vence="10/12/2026"):
    return {"titulos": ["Nro. de documento", "Vencimiento", "Importe", "Estado", "Fecha de pago"],
            "valores": ["02-1", vence, "$1.00", estado, fecha_pago]}


@pytest.mark.parametrize("datos, esperado", [
    (fila("Pago en fecha", "05/12/2026"), ("Pago en fecha 05/12/2026", "en fecha")),
    (fila("Pago con atraso", "15/12/2026"), ("Pago con atraso 15/12/2026", "atraso")),
    (fila("Pendiente de pago"), ("Pendiente de pago (vence 10/12/2026)", "otro")),
    (fila("", vence=""), ("Sin estado", "otro")),
    (None, ("Sin facturas en el histórico", "otro")),
    ({"titulos": [], "valores": []}, ("Sin facturas en el histórico", "otro")),
])
def test_describir_pago(datos, esperado):
    assert pagos.describir(datos) == esperado


# ------------------------------------------------------------------ todos los tipos en todos lados
def test_la_ventana_conoce_todos_los_tipos():
    import agregar_cuentas_migf as a
    import gui_migf
    lista = [d.normalizar(t) for t in gui_migf.TIPOS]
    for clave, datos in a.TIPOS.items():
        assert clave in gui_migf.CLAVE_CONFIG, f"falta {clave} en CLAVE_CONFIG"
        buscado = d.normalizar(datos.get("buscar", datos["titulo"]))
        assert any(buscado in t for t in lista), f"falta {clave} en la lista de Descargar"


def test_la_ayuda_menciona_todos_los_tipos():
    import agregar_cuentas_migf as a
    import eliminar_cuentas_migf as e
    from conftest import PROYECTO
    textos = {"agregar": a.AYUDA, "quitar": e.AYUDA, "migf": (PROYECTO / "migf.py").read_text(encoding="utf-8")}
    for clave in a.TIPOS:
        for donde, texto in textos.items():
            if clave == "contribucion" and donde != "agregar":
                continue  # es el tipo por defecto: no hace falta nombrarlo
            assert clave in texto, f"la ayuda de {donde} no menciona {clave}"
