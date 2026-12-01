"""Excel exportado: estructura, formato y contenido."""

import io

import pytest
from conftest import hacer_caso
from openpyxl import load_workbook

from exportar import a_excel


@pytest.fixture
def libro(resultado_basico):
    casos = [hacer_caso("CP-001", prioridad="alta"), hacer_caso("CP-002", "negativo", prioridad="media", complejidad="media", tiempo_estimado_min=30),
             hacer_caso("CP-003", "limite", prioridad="baja", complejidad="compleja", tiempo_estimado_min=60, pasos=["uno", "dos"])]
    return load_workbook(io.BytesIO(a_excel(resultado_basico, casos, "historia_demo")))


def test_tiene_las_cuatro_hojas(libro):
    assert libro.sheetnames == ["Resumen", "Casos", "Ambigüedades", "Supuestos"]


def test_la_hoja_de_casos_tiene_un_caso_por_fila_y_encabezado_con_formato(libro):
    h = libro["Casos"]
    assert [c.value for c in h[1]][:3] == ["ID", "Título", "Tipo"]
    assert h["A1"].font.bold and h.freeze_panes == "A2" and h.auto_filter.ref.startswith("A1:")
    assert [h.cell(r, 1).value for r in (2, 3, 4)] == ["CP-001", "CP-002", "CP-003"]


def test_la_prioridad_se_colorea(libro):
    h = libro["Casos"]
    col = [c.value for c in h[1]].index("Prioridad") + 1
    colores = {h.cell(r, col).value: h.cell(r, col).fill.fgColor.rgb for r in (2, 3, 4)}
    assert len(set(colores.values())) == 3  # alta, media y baja con colores distintos


def test_los_pasos_salen_numerados(libro):
    h = libro["Casos"]
    col = [c.value for c in h[1]].index("Pasos") + 1
    assert h.cell(4, col).value == "1. uno\n2. dos"


def test_el_tiempo_sale_como_rango_numerico_con_un_total_por_formula_para_cada_extremo(libro):
    h = libro["Casos"]
    encabezado = [c.value for c in h[1]]
    for nombre, esperado in (("Tiempo mín (min)", [15, 35, 60]), ("Tiempo máx (min)", [20, 40, 60])):    # fácil, media y compleja
        col = encabezado.index(nombre) + 1
        letra = h.cell(1, col).column_letter
        assert [h.cell(r, col).value for r in (2, 3, 4)] == esperado
        assert h.cell(h.max_row, col).value == f"=SUM({letra}2:{letra}4)"


def test_los_casos_de_plantilla_cuestan_menos_en_el_excel(resultado_basico):
    libro = load_workbook(io.BytesIO(a_excel(resultado_basico, [hacer_caso("CG-001", origen="plantilla", complejidad="facil")], "x")))
    h = libro["Casos"]
    encabezado = [c.value for c in h[1]]
    assert (h.cell(2, encabezado.index("Tiempo mín (min)") + 1).value, h.cell(2, encabezado.index("Tiempo máx (min)") + 1).value) == (5, 10)


def test_el_resumen_trae_el_tiempo_total_y_el_margen(libro):
    filas = {libro["Resumen"].cell(r, 1).value: libro["Resumen"].cell(r, 2).value for r in range(1, 15)}
    assert filas["Casos incluidos"] == 3
    assert filas["Tiempo estimado de ejecución"].startswith("1 h 50 min – 2 h (110–120 min)")
    assert "PROVISIONAL" in filas["Tiempo estimado de ejecución"] and "fácil 15–20 min" in filas["Tiempo estimado de ejecución"]
    assert "Con margen del 25 %" in filas and filas["Con margen del 25 %"].startswith("2 h 18 min – 2 h 30 min")


def test_ambiguedades_y_supuestos_se_exportan(libro):
    assert libro["Ambigüedades"]["A2"].value == "¿Qué pasa si...?"
    assert libro["Supuestos"]["A2"].value == "Supuesto 1"


def test_exportar_sin_casos_no_falla(resultado_basico):
    libro = load_workbook(io.BytesIO(a_excel(resultado_basico, [], "vacia")))
    assert libro["Casos"].max_row == 1


def test_un_caso_sin_tiempo_no_rompe_la_exportacion(resultado_basico):
    caso = hacer_caso()
    del caso["tiempo_estimado_min"]
    libro = load_workbook(io.BytesIO(a_excel(resultado_basico, [caso], "antigua")))
    assert libro["Casos"].max_row >= 2
