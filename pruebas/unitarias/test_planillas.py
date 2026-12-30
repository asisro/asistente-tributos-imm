"""Lectura de planillas: qué filas se cargan, cuáles se omiten y por qué; la grilla "NO PAGAR o PAGAN";
la unidad que se saca de la dirección; el registro de lo ya agregado; qué se quitaría."""
import csv

import pytest

import eliminar_cuentas_migf as baja
import verificar_pagos_migf as pagos
from conftest import ENCABEZADO_TRIBUTOS, crear_planilla
from agregar_cuentas_migf import extraer_unidad, texto


# ------------------------------------------------------------------ unidad desde la dirección
@pytest.mark.parametrize("direccion, unidad", [
    ("18 de Julio 1018 loc 047", "047"),
    ("Av. Ejemplo 1234 ap 501", "501"),
    ("Colonia 1755 ap 2", "2"),
    ("Rambla Modelo 10 unidad 002", "002"),
    ("Calle Ficticia 99 local 3", "3"),
    ("Blandengues 1950 ap 101 (004)", "101"),        # lo de entre paréntesis no cuenta
    ("Calle 5 apto 3B", "3B"),
    ("Calle 5 ap 3 b", "3B"),
    ("Calle 9 garaje EP 12", "EP12"),
    ("Calle 9 local 4 SS", "4"),
    ("Calle 9 apartamento N° 7", "7"),
    ("Justicia 2375, 2377 y 2379 unidad 001", "001"),
])
def test_unidad_leida(direccion, unidad):
    assert extraer_unidad(direccion) == (unidad, "")


@pytest.mark.parametrize("direccion", ["Arenal Grande 2198", "Juan Carlos Patrón 1804 bis", "Defensa 2331"])
def test_sin_unidad(direccion):
    assert extraer_unidad(direccion) == ("", "")


def test_unidad_ilegible():
    assert extraer_unidad("Sarandi 490 piso 1") == ("", "no se pudo leer la unidad")


def test_mas_de_una_unidad():
    assert extraer_unidad("Rivera 100 ap 1 + ap 2") == ("", "la dirección menciona más de una unidad")


@pytest.mark.parametrize("valor, esperado", [(None, ""), (17360.0, "17360"), (" 123 ", "123"), (5.5, "5.5"), (42, "42")])
def test_texto_de_celda(valor, esperado):
    assert texto(valor) == esperado


# ------------------------------------------------------------------ planilla formato Tributos / Saneamiento
def planilla_saneamiento(tmp_path):
    """Como la real de Saneamiento: fila 2 "PAGAMOS NOSOTROS", celdas de cuenta combinadas, filas sin cuenta
    ("hay que crear un saneamiento") y la grilla de abajo, que no se carga."""
    filas = [
        ENCABEZADO_TRIBUTOS,
        ["PAGAMOS NOSOTROS"],
        ["8 de octubre 3834 local 4", "67607", "2927491"],                       # 3
        ["Arenal Grande 2198", "17360", None, None, None, "hay que crear un saneamiento"],  # 4: sin cuenta
        ["Colonia 1755 ap 1", "1234", "2800001"],                                  # 5: celda C5:C7 combinada
        ["Colonia 1755 ap 2", None, None],                                       # 6
        ["Colonia 1755 ap 3", None, None],                                       # 7
        ["Sarandi 490 piso 1", "5000", "2800002"],                               # 8: unidad ilegible
        ["Bauza 3635", 28611.0, 2771103.0],                                      # 9: números como float
        ["Bauza 3637", "28611", "2771103"],                                      # 10: cuenta repetida
        ["Yaro 1299", "15506", "2800003", None, None, "no administramos más"],   # 11: aviso
        [None],                                                                  # 12: vacía
        ["NO PAGAR o PAGAN LOS INQUILINOS"],                                     # 13: corte
        ["Rivera 1", "111", "2900001"],                                          # 14
        ["Rivera 2", "222", "abc"],                                              # 15
    ]
    return crear_planilla(tmp_path / "Saneamiento.xlsx", filas, combinar=["C5:C7"], otras_hojas=["Noviembre 2026"])


def por_fila(filas):
    return {f["fila"]: f for f in filas}


def test_saneamiento_que_se_carga(tmp_path, tipo):
    a = tipo("saneamiento", planilla_saneamiento(tmp_path))
    hoja, filas = a.leer_planilla()
    assert hoja == "DICIEMBRE 2026"  # solo la primera hoja
    f = por_fila(filas)
    assert 2 not in f                                  # "PAGAMOS NOSOTROS" es título, no una fila
    assert max(f) == 11                                # no pasa de la fila "NO PAGAR o PAGAN"
    assert [n for n, x in f.items() if x["estado"] == "cargar"] == [3, 5, 8, 9, 11]
    assert f[3]["cuenta"] == "2927491" and f[3]["unidad"] == "4"
    assert f[9]["cuenta"] == "2771103" and f[9]["padron"] == "28611"   # sin ".0"
    # Saneamiento no exige unidad: la ilegible se carga igual, con aviso
    assert f[8]["estado"] == "cargar" and "no se pudo leer la unidad" in f[8]["nota"]
    assert "OJO" in f[11]["nota"]


def test_saneamiento_omitidas_y_motivos(tmp_path, tipo):
    a = tipo("saneamiento", planilla_saneamiento(tmp_path))
    f = por_fila(a.leer_planilla()[1])
    assert "cuenta corriente vacía" in f[4]["nota"] and f[4]["estado"] == "omitir"
    # filas de una celda combinada: la cuenta queda solo en la primera
    assert f[6]["estado"] == f[7]["estado"] == "omitir"
    assert f[10]["estado"] == "omitir" and f[10]["nota"].startswith("cuenta repetida")


def test_grilla_no_pagar(tmp_path, tipo):
    a = tipo("saneamiento", planilla_saneamiento(tmp_path))
    f = por_fila(a.leer_planilla(no_pagar=True)[1])
    assert sorted(f) == [14, 15]
    assert f[14]["estado"] == "cargar" and f[15]["estado"] == "omitir"


def test_contribucion_exige_unidad(tmp_path, tipo):
    filas = [ENCABEZADO_TRIBUTOS, ["Sarandi 490 piso 1", "5000", "2800002"], ["Rivera 3 ap 4", "6", "7"],
             ["NO PAGAR o PAGAN LOS PROP."]]
    a = tipo("contribucion", crear_planilla(tmp_path / "c.xlsx", filas))
    f = por_fila(a.leer_planilla()[1])
    assert f[2]["estado"] == "omitir" and "no se pudo leer la unidad" in f[2]["nota"]
    assert f[3]["estado"] == "cargar" and f[3]["unidad"] == "4"


def test_sin_fila_de_corte_no_hace_nada(tmp_path, tipo):
    a = tipo("tributos", crear_planilla(tmp_path / "t.xlsx", [ENCABEZADO_TRIBUTOS, ["Rivera 1", "1", "2"]]))
    with pytest.raises(SystemExit, match="NO PAGAR"):
        a.leer_planilla()


def test_la_planilla_original_no_cambia(tmp_path, tipo):
    ruta = planilla_saneamiento(tmp_path)
    antes = ruta.read_bytes()
    tipo("saneamiento", ruta).leer_planilla()
    assert ruta.read_bytes() == antes


# ------------------------------------------------------------------ registro de cuentas agregadas
def escribir_registro(ruta, filas):
    with ruta.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["fila", "direccion", "padron", "cuenta", "unidad", "estado", "nota"])
        for cuenta, estado in filas:
            w.writerow(["1", "x", "5", cuenta, "", estado, ""])


def test_vale_la_ultima_linea_del_registro(tmp_path, tipo):
    a = tipo("tributos")
    escribir_registro(a.REGISTRO, [("100", "agregada"), ("100", "no figura"), ("200", "rechazada"),
                                   ("200", "agregada"), ("300", "agregada"), ("300", "omitida"), ("", "omitida")])
    assert a.ultimo_estado() == {"100": "no figura", "200": "agregada", "300": "agregada"}
    assert a.ya_agregadas() == {"200", "300"}


def test_sin_registro(tmp_path, tipo):
    a = tipo("saneamiento")
    assert a.ultimo_estado() == {} and a.ya_agregadas() == set()


def test_escribir_csv_agrega_sin_repetir_encabezado(tmp_path, tipo):
    a = tipo("tributos")
    fila = {"fila": 1, "cuenta": "9"}
    a.escribir_csv(a.REGISTRO, [fila])
    a.escribir_csv(a.REGISTRO, [{**fila, "cuenta": "10"}], modo="a")
    lineas = a.REGISTRO.read_text(encoding="utf-8-sig").splitlines()
    assert lineas == ["fila;cuenta", "1;9", "1;10"]


# ------------------------------------------------------------------ tipos de cuenta
def test_usar_tipo_cambia_todo(tipo):
    a = tipo("saneamiento")
    assert (a.TIPO, a.TITULO, a.TIPO_CLAVE) == ("Tarifa de saneamiento", "Saneamiento", "saneamiento")
    assert a.REGISTRO.name == "registro_saneamiento.csv"


def test_tipos_completos_y_sin_archivos_compartidos():
    import agregar_cuentas_migf as a
    claves = {"nombre", "titulo", "variable", "planilla", "vista_previa", "registro", "verificacion",
              "unidad_obligatoria"}
    for clave, datos in a.TIPOS.items():
        assert claves <= set(datos), clave
    for campo in ("variable", "vista_previa", "registro", "verificacion", "titulo"):
        valores = [d[campo] for d in a.TIPOS.values()]
        assert len(set(valores)) == len(valores), f"dos tipos comparten {campo}"


# ------------------------------------------------------------------ quitar cuentas (sin tocar el sitio)
def test_objetivos_de_quitar(tmp_path, tipo):
    filas = [ENCABEZADO_TRIBUTOS, ["PAGAMOS NOSOTROS"], ["Rivera 1", "10", "1000"],
             ["NO PAGAR o PAGAN LOS INQUILINOS"],
             ["Rivera 2", "20", "2000"],      # se quita
             ["Rivera 3", "30", "1000"],      # está también arriba: no se quita
             ["Rivera 4", None, "4000"],      # sin padrón: no se puede verificar
             ["Rivera 5", "50", None]]        # sin cuenta
    tipo("saneamiento", crear_planilla(tmp_path / "s.xlsx", filas))
    a_quitar, descartadas = baja.objetivos()
    assert list(a_quitar) == ["2000"] and a_quitar["2000"]["padron"] == "20"
    motivos = {d["fila"]: d["nota"] for d in descartadas}
    assert motivos == {6: "la cuenta también está en la grilla principal", 7: "sin padrón para verificar",
                       8: "sin cuenta corriente numérica"}


# ------------------------------------------------------------------ planilla del verificador / deuda
def test_planilla_de_pagos_y_deuda(tmp_path):
    filas = [["Planilla de control"], [], ["N°", "DIRECCIÓN", "CUENTA CORRIENTE", "PAGO"],
             [1, "Rivera 1", "0844562"], [2, "Rivera 2", None], [3, "Rivera 3", 1001.0],
             [None, "NO PAGAR o PAGAN LOS PROP."], [4, "Rivera 4", "9999"]]
    ruta = crear_planilla(tmp_path / "p.xlsx", filas)
    _, hoja, encabezado, cuentas = pagos.leer_planilla(ruta)
    assert encabezado == 3
    assert cuentas == {4: "0844562", 6: "1001"}


def test_planilla_sin_cuenta_corriente(tmp_path):
    ruta = crear_planilla(tmp_path / "p.xlsx", [["DIRECCIÓN", "CUENTA"], ["x", "1"]])
    with pytest.raises(SystemExit, match="CUENTA CORRIENTE"):
        pagos.leer_planilla(ruta)


@pytest.mark.parametrize("cuenta, esperado", [("0844562", "844562"), ("000", "0"), ("123", "123")])
def test_sin_ceros(cuenta, esperado):
    import agregar_cuentas_migf as a
    assert pagos.sin_ceros(cuenta) == esperado == a.sin_ceros(cuenta)
