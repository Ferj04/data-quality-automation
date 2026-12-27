"""Pruebas de la serie diaria GMML, con el texto de un reporte real (10/02/2026)."""
import datetime as dt
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
import gmml  # noqa: E402

TEXTO = (RAIZ / "tests" / "fixtures" / "reporte_gmml_20260210.txt").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def filas():
    _, lista, _ = gmml.parsear_reporte(TEXTO, "prueba", None)
    return {f["producto"]: f for f in lista}


def test_fecha_del_reporte():
    assert gmml.fecha_del_texto(TEXTO) == dt.date(2026, 2, 10)


def test_cuenta_los_productos(filas):
    assert len(filas) == 72


def test_dato_faltante_queda_en_none(filas):
    acelga = filas["Acelga"]
    assert acelga["masa_ayer_t"] is None
    assert acelga["masa_hoy_t"] == 2.0
    assert acelga["precio_hoy_s"] == 4.50


def test_nota_de_variedad_se_separa_del_nombre(filas):
    assert filas["Papa Canchan"]["nota_pie"] == "2"
    assert filas["Papa Yungay"]["nota_pie"] == "1"
    assert "2/" not in filas["Papa Canchan"]["producto"]


def test_dos_puntos_pegados_no_cambian_la_masa(filas):
    macre = filas["Zapallo Macre"]
    assert macre["masa_ayer_t"] == 39.0
    assert macre["masa_prom4martes_t"] == 125.8
    assert macre["precio_hoy_s"] == 1.28


def test_precio_por_kilo(filas):
    rocoto = filas["Aji Rocoto"]
    assert rocoto["unidad"] == "Cajon"
    assert rocoto["equiv_kg"] == 18.0
    assert rocoto["precio_kg_hoy_s"] == round(55.00 / 18, 4)


def test_fecha_esperada_distinta_falla():
    with pytest.raises(ValueError):
        gmml.parsear_reporte(TEXTO, "prueba", dt.date(2026, 1, 1))


def test_alerta_por_cambio_fuerte():
    filas = [{"producto": "X", "precio_hoy_s": 10.0, "precio_kg_hoy_s": 10.0}]
    informe = gmml.calidad(filas + [{"producto": f"P{i}", "precio_hoy_s": 1.0,
                                     "precio_kg_hoy_s": 1.0} for i in range(60)],
                           {"X": 1.0}, dt.date(2026, 2, 10))
    assert any("Cambio mayor a 50 %" in a and ": X" in a for a in informe["alertas"])


def test_guardar_dos_veces_no_duplica(tmp_path, monkeypatch, filas):
    monkeypatch.chdir(tmp_path)
    lista = list(filas.values())
    gmml.guardar_fecha(lista, dt.date(2026, 2, 10))
    gmml.guardar_fecha(lista, dt.date(2026, 2, 10))
    assert len(gmml.leer_serie()) == 72
    assert gmml.ultima_fecha() == dt.date(2026, 2, 10)


def test_pdfs_del_mes_desde_html():
    html = ('<a href="https://cdn.www.gob.pe/uploads/document/file/11106373/'
            '8885675-reporte-de-ingreso-y-precios-en-el-gran-mercado-mayorista-de-lima-11-12-2026.pdf">')
    assert gmml.pdfs_del_mes(html) == {
        dt.date(2026, 12, 11): "https://cdn.www.gob.pe/uploads/document/file/11106373/"
                               "8885675-reporte-de-ingreso-y-precios-en-el-gran-mercado-mayorista-de-lima-11-12-2026.pdf"
    }


def test_meses_disponibles_desde_coleccion():
    html = ('<a href="/institucion/midagri/informes-publicaciones/8885675-reporte-de-ingreso-y-precios-'
            'en-el-gran-mercado-mayorista-de-lima-gmml-diciembre-2026">x</a>'
            '<a href="/institucion/midagri/informes-publicaciones/8540865-reporte-de-ingreso-y-precios-'
            'en-el-gran-mercado-mayorista-de-lima-gmml-setiembre-2026">y</a>')
    meses = gmml.meses_disponibles(html)
    assert meses[(2026, 12)].endswith("gmml-diciembre-2026")
    assert meses[(2026, 9)].endswith("gmml-setiembre-2026")
