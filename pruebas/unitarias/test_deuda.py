"""Consultar deuda: cómo se interpreta la pantalla "Datos de la cuenta" y qué se escribe en la planilla."""
from datetime import date, datetime, timedelta

import openpyxl
import pytest

import consultar_deuda_migf as cd
from conftest import crear_planilla

HOY = date(2026, 12, 29)


def hace(dias):
    return (HOY - timedelta(days=dias)).strftime("%d/%m/%Y")


def pantalla(*tablas, tipo="TRIBUTOS DOMICILIARIOS"):
    """Lo que devuelve LEER_RESULTADO: campos de la cuenta y las tablas de "Deuda por tributo".
    Cada tabla: (rótulo, [(desde, hasta, total), ...])."""
    return {
        "campos": {"Nº de cuenta": "844562", "Tipo de cuenta": tipo, "Descripción de la cuenta": "Rivera 1"},
        "calculado": HOY.strftime("%d/%m/%Y"),
        "tablas": [{"rotulo": rotulo, "titulos": ["Desde", "Hasta", "Deuda", "Multas", "Recargos", "TOTAL"],
                    "filas": [[d, h, t, "$0.00", "$0.00", t] for d, h, t in filas]}
                   for rotulo, filas in tablas],
    }


def interpretar(datos):
    return cd.interpretar("844562", datos, hoy=HOY)


# ------------------------------------------------------------------ números y fechas
@pytest.mark.parametrize("texto, valor", [
    ("$5,788.39", 5788.39), ("$50.00", 50.0), ("5.788,39", 5788.39), ("$ 1,234,567.10", 1234567.10),
    ("-$10.00", -10.0), ("", None), (None, None), ("abc", None),
])
def test_importe(texto, valor):
    assert cd.importe(texto) == (pytest.approx(valor) if valor is not None else None)


@pytest.mark.parametrize("texto, valor", [
    ("01/03/2026", date(2026, 3, 1)), ("Desde 1/3/2026", date(2026, 3, 1)), ("", None), (None, None),
    ("2026-03-01", None),
])
def test_fecha(texto, valor):
    assert cd.fecha(texto) == valor


# ------------------------------------------------------------------ texto de la columna
def test_sin_tablas_es_sin_deuda():
    assert interpretar(pantalla())[:2] == ("Sin deuda", "sin deuda")


def test_deuda_vieja():
    resumen, clase, detalle = interpretar(pantalla(("VENCIDA", [(hace(303), hace(250), "$6,671.15")])))
    assert resumen == f"$6,671.15 desde {hace(303)} (303 días)"
    assert clase == "atrasada" and len(detalle) == 1 and detalle[0]["tipo"] == "TRIBUTOS DOMICILIARIOS"


def test_deuda_reciente():
    resumen, clase, _ = interpretar(pantalla(("VENCIDA", [(hace(20), hace(1), "$1,000.00")])))
    assert resumen == f"$1,000.00 desde {hace(20)} (20 días)" and clase == "reciente"


@pytest.mark.parametrize("dias, clase", [(cd.DIAS, "reciente"), (cd.DIAS + 1, "atrasada")])
def test_limite_de_dias(dias, clase):
    assert interpretar(pantalla(("VENCIDA", [(hace(dias), hace(1), "$1.00")])))[1] == clase


def test_varias_filas_suma_y_toma_la_mas_vieja():
    datos = pantalla(("VENCIDA", [(hace(30), hace(1), "$100.50"), (hace(120), hace(60), "$244.50")]))
    resumen, clase, _ = interpretar(datos)
    assert resumen == f"$345.00 desde {hace(120)} (120 días)" and clase == "atrasada"


def test_lo_a_vencer_no_cuenta():
    datos = pantalla(("A VENCER", [(hace(-5), hace(-60), "$900.00")]))
    assert interpretar(datos)[:2] == ("Sin deuda", "sin deuda")
    assert cd.observacion(interpretar(datos)) == ""   # es lo normal: sin nota


def test_vencida_mas_a_vencer():
    datos = pantalla(("VENCIDA", [(hace(10), hace(1), "$10.00")]), ("A VENCER", [(hace(-5), hace(-60), "$900.00")]))
    resumen, clase, detalle = interpretar(datos)
    assert resumen == f"$10.00 desde {hace(10)} (10 días)" and clase == "reciente" and len(detalle) == 2


def test_vencida_sin_fecha():
    """Caso real (cuenta 5159798): VENCIDA con Desde y Hasta vacíos."""
    resultado = interpretar(pantalla(("VENCIDA", [("", "", "$50.00")])))
    assert resultado[:2] == ("$50.00", "reciente")
    assert "sin fecha" in cd.observacion(resultado)


def test_fila_de_mensaje_se_ignora():
    datos = pantalla(("VENCIDA", []))
    datos["tablas"][0]["filas"] = [["No hay registros"]]
    assert interpretar(datos)[:2] == ("Sin deuda", "sin deuda")


def test_tabla_sin_columna_desde_se_ignora():
    datos = pantalla()
    datos["tablas"] = [{"rotulo": "", "titulos": ["Concepto", "Importe"], "filas": [["X", "$5.00"]]}]
    assert interpretar(datos)[:2] == ("Sin deuda", "sin deuda")


def test_error():
    resultado = interpretar({"error": "La cuenta 9999 no existe"})
    assert resultado == ("No se pudo consultar: La cuenta 9999 no existe", "error", [])
    assert cd.observacion(resultado) == "La cuenta 9999 no existe"


# ------------------------------------------------------------------ planilla de salida
ENCABEZADO_REAL = ["Dirección", "Padrón", "CUENTA CORRIENTE", "Inquilino", "Fecha de control", "Observación",
                   "Responsable", "¿Pagó? / deuda", "Notas"]


@pytest.fixture
def resultados():
    return {
        "844562": interpretar(pantalla(("VENCIDA", [(hace(303), hace(250), "$6,671.15")]))),
        "1001": interpretar(pantalla()),
        "1005": interpretar(pantalla(("VENCIDA", [("", "", "$50.00")]))),
        "9999": interpretar({"error": "La cuenta 9999 no existe"}),
    }


def guardar(ruta, resultados):
    libro, hoja, encabezado, cuentas = cd.leer_planilla(ruta)
    destino = cd.guardar_planilla(ruta, libro, hoja, encabezado, cuentas, resultados)
    return destino, openpyxl.load_workbook(destino)


def test_planilla_con_las_columnas_del_estudio(tmp_path, resultados):
    filas = [ENCABEZADO_REAL,
             ["Rivera 1", 1, "0844562", None, None, None, None, None, None],
             ["Rivera 2", 2, "1001", None, None, "comentario viejo", None, None, None],
             ["Rivera 3", 3, "1005"],
             ["Rivera 4", 4, "9999", None, None, "nota previa"],
             ["Rivera 5", 5, "7777"]]                  # no se llegó a consultar
    ruta = crear_planilla(tmp_path / "Tributos a revisar.xlsx", filas, hoja="A controlar",
                          otras_hojas=["Ya paga el inquilino"])
    antes = ruta.read_bytes()
    destino, libro = guardar(ruta, resultados)
    assert ruta.read_bytes() == antes, "la planilla original no se toca"
    assert destino.parent == ruta.parent and destino.name.startswith("Tributos a revisar - deuda ")
    h = libro["A controlar"]
    col = {c.value: c.column for c in h[1]}
    assert h.max_column == len(ENCABEZADO_REAL), "no agrega columnas si ya tiene ¿Pagó? / deuda"
    deuda, obs, control = col["¿Pagó? / deuda"], col["Observación"], col["Fecha de control"]
    assert h.cell(2, deuda).value == f"$6,671.15 desde {hace(303)} (303 días)"
    assert h.cell(3, deuda).value == "Sin deuda" and h.cell(3, obs).value == "comentario viejo"
    assert h.cell(4, deuda).value == "$50.00" and "sin fecha" in h.cell(4, obs).value
    assert h.cell(5, deuda).value == "No se pudo consultar"
    assert h.cell(5, obs).value == "nota previa · La cuenta 9999 no existe"
    assert h.cell(6, deuda).value.startswith("Sin consultar")
    hoy = datetime.now().date()
    assert h.cell(2, control).value.date() == hoy and h.cell(3, control).value.date() == hoy
    assert h.cell(5, control).value is None, "si no se pudo consultar, no se anota la fecha"
    assert h.cell(2, deuda).fill.fgColor.rgb.endswith(cd.COLORES["atrasada"])
    assert h.cell(3, deuda).fill.fgColor.rgb.endswith(cd.COLORES["sin deuda"])
    assert libro.sheetnames == ["A controlar", "Ya paga el inquilino", "Detalle deuda"]


def test_planilla_sin_esas_columnas_agrega_deuda(tmp_path, resultados):
    filas = [["DIRECCIÓN", "CUENTA CORRIENTE"], ["Rivera 1", "844562"], ["Rivera 3", "1005"], ["Rivera 4", "9999"]]
    ruta = crear_planilla(tmp_path / "p.xlsx", filas)
    destino, libro = guardar(ruta, resultados)
    h = libro.worksheets[0]
    assert h.cell(1, 3).value == "Deuda" and h.cell(1, 3).comment.text.startswith(cd.MARCA)
    assert h.cell(3, 3).value.startswith("$50.00 (Deuda vencida sin fecha")   # la nota va entre paréntesis
    assert h.cell(4, 3).value.startswith("No se pudo consultar: La cuenta 9999")
    # una segunda corrida sobre la copia usa la misma columna (la reconoce por el comentario)
    _, libro2 = guardar(destino, resultados)
    assert libro2.worksheets[0].max_column == 3


def test_detalle_deuda(tmp_path, resultados):
    ruta = crear_planilla(tmp_path / "p.xlsx", [["CUENTA CORRIENTE"], ["844562"], ["1001"]])
    _, libro = guardar(ruta, resultados)
    filas = list(libro["Detalle deuda"].iter_rows(values_only=True))
    assert filas[0][:4] == ("Cuenta", "Tipo de cuenta", "Descripción", "Estado")
    assert any(f[0] in ("844562", 844562) and f[3] == "VENCIDA" for f in filas[1:])
