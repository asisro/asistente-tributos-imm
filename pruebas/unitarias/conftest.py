"""Configuración común de los unit tests (pytest).

No abren el navegador ni entran a ningún sitio: prueban la lógica (leer planillas, interpretar la deuda, leer
PDF...). Todo lo que escriben va a una carpeta temporal: nunca se tocan Planillas/ ni resultados/ del proyecto.
"""
import sys
from pathlib import Path

import openpyxl
import pytest

PROYECTO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROYECTO))
sys.dont_write_bytecode = True

import agregar_cuentas_migf as alta  # noqa: E402


def crear_planilla(ruta, filas, combinar=(), hoja="DICIEMBRE 2026", otras_hojas=()):
    """Escribe un .xlsx con las filas dadas (listas de valores) en la primera hoja.
    combinar: rangos a combinar, p. ej. "C3:C5" (como las celdas de cuenta compartidas de Saneamiento)."""
    libro = openpyxl.Workbook()
    h = libro.active
    h.title = hoja
    for fila in filas:
        h.append(list(fila))
    for rango in combinar:
        h.merge_cells(rango)
    for nombre in otras_hojas:
        libro.create_sheet(nombre).append(["no se lee"])
    libro.save(ruta)
    return Path(ruta)


ENCABEZADO_TRIBUTOS = ["DIRECCIÓN", "PADRÓN", "CUENTA CORRIENTE", "MONTO", "VENCIMIENTO", "COMENTARIOS", "FACTURA"]


@pytest.fixture
def tipo(tmp_path, monkeypatch):
    """usar(clave, planilla): fija el tipo de cuenta de agregar_cuentas_migf con la planilla dada y los
    registros en tmp_path. Al terminar el test vuelve todo como estaba (tipo contribucion y rutas reales)."""
    def usar(clave, planilla=None):
        datos = alta.TIPOS[clave]
        if planilla is not None:
            monkeypatch.setitem(datos, "planilla", Path(planilla))
        for nombre in ("vista_previa", "registro", "verificacion"):
            monkeypatch.setitem(datos, nombre, tmp_path / f"{nombre}_{clave}.csv")
        monkeypatch.setattr(alta, "RESULTADOS", tmp_path)
        alta.usar_tipo(clave)
        return alta
    yield usar
    monkeypatch.undo()
    alta.usar_tipo("contribucion")
