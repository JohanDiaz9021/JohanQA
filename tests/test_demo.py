"""Modo demo: la app se puede probar sin clave de API, con resultados reales guardados."""

import json

import pytest
from conftest import RAIZ
from streamlit.testing.v1 import AppTest

import demo
import qa_agent as q


@pytest.fixture
def sin_claves(monkeypatch):
    """Entorno de un visitante que acaba de clonar el repositorio: ninguna clave y ninguna API disponible."""
    for variable in q.CLAVES.values():
        monkeypatch.delenv(variable, raising=False)

    def prohibido(*args, **kwargs):
        raise AssertionError("El modo demo no debe llamar a ninguna API")

    monkeypatch.setattr(q, "crear_cliente", prohibido)
    monkeypatch.setattr(q, "analizar_historia", prohibido)


def abrir():
    return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()


# ----------------------------------------------------------------------------- los datos de la demo
def test_hay_resultados_de_demo_y_cada_uno_tiene_su_historia():
    nombres = demo.listar()
    assert len(nombres) >= 3
    for nombre in nombres:
        historia, resultado = demo.cargar(nombre)
        assert historia.strip() and resultado["casos"] and resultado["ambiguedades"]


def test_los_resultados_de_demo_estan_completos_y_con_el_formato_actual():
    for nombre in demo.listar():
        _, resultado = demo.cargar(nombre)
        assert all("complejidad" in c and c["tiempo_estimado_min"] for c in resultado["casos"]), nombre
        assert {c["origen"] for c in resultado["casos"]} <= {"ia", "plantilla"}
        assert not q.texto_corrupto(resultado), f"{nombre}: texto dañado"


def test_la_historia_de_la_demo_es_la_misma_del_conjunto_de_evaluacion():
    for nombre in demo.listar():
        original = (RAIZ / "evaluacion" / "historias" / f"{nombre}.md").read_text(encoding="utf-8")
        assert demo.cargar(nombre)[0] == original


def test_los_archivos_de_demo_no_contienen_claves():
    for ruta in (RAIZ / "demo").rglob("*"):
        if ruta.is_file():
            texto = ruta.read_text(encoding="utf-8")
            assert "AIza" not in texto and "sk-ant" not in texto and "AQ." not in texto, ruta.name


def test_cargar_una_demo_inexistente_da_un_error_claro():
    with pytest.raises(FileNotFoundError):
        demo.cargar("no_existe")


# ----------------------------------------------------------------------------- la app en modo demo
def test_sin_claves_la_app_arranca_en_modo_demo(sin_claves):
    at = abrir()
    assert not at.exception
    assert at.toggle(key="modo_demo").value is True
    assert at.text_area[0].disabled                       # el texto es el de la demo, no se edita
    assert any("Modo demo" in i.value for i in at.sidebar.info)


def test_en_modo_demo_se_puede_generar_revisar_y_descargar_sin_llamar_a_ninguna_api(sin_claves):
    at = abrir()
    at.selectbox(key="origen_demo").select_index(0).run()
    at.button[0].click().run()
    assert not at.exception and not at.error
    metricas = {m.label: m.value for m in at.metric}
    assert int(metricas["Casos propuestos"]) > 10 and metricas["Tiempo estimado"] != "—"
    assert any("modo demo" in c.value.lower() for c in at.caption)      # avisa que es un resultado guardado
    at.checkbox[0].check().run()
    assert len(at.get("download_button")) == 4 and not at.exception  # Excel, Gherkin, Jira y Xray


def test_en_modo_demo_las_validaciones_se_ejecutan_de_verdad(sin_claves):
    at = abrir()
    nombre = "E04_foto_perfil"
    at.selectbox(key="origen_demo").select(nombre).run()
    at.button[0].click().run()
    esperados = q.validar(demo.cargar(nombre)[1], demo.cargar(nombre)[0])
    assert len(at.warning) == len(esperados)


def test_se_puede_cambiar_entre_las_historias_de_la_demo(sin_claves):
    at = abrir()
    primeras = None
    for nombre in demo.listar()[:2]:
        at.selectbox(key="origen_demo").select(nombre).run()
        at.button[0].click().run()
        assert not at.exception
        casos = int({m.label: m.value for m in at.metric}["Casos propuestos"])
        assert casos == len(demo.cargar(nombre)[1]["casos"])
        assert casos != primeras
        primeras = casos


def test_con_una_clave_la_app_arranca_en_modo_normal(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "falsa")
    at = abrir()
    assert at.toggle(key="modo_demo").value is False
    assert "origen_historia" in {s.key for s in at.selectbox}


def test_se_puede_apagar_el_modo_demo_y_sin_clave_avisa_que_falta(sin_claves):
    at = abrir()
    at.toggle(key="modo_demo").set_value(False).run()
    assert not at.exception
    assert any("Falta la variable" in e.value for e in at.sidebar.error)
