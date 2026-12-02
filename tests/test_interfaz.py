"""La interfaz de Streamlit, con la herramienta de pruebas de Streamlit y un agente simulado."""

import json

import pytest
from conftest import abrir_pagina, hacer_caso
from streamlit.testing.v1 import AppTest

import qa_agent as q

CASOS_IA = [hacer_caso("CP-001", "happy_path", complejidad="facil", tiempo_estimado_min=15),
            hacer_caso("CP-002", "negativo", complejidad="media", tiempo_estimado_min=30),
            hacer_caso("CP-003", "seguridad", complejidad="compleja", tiempo_estimado_min=60,
                       resultado_esperado="Responde en 99 segundos")]  # dato inventado: debe generar un aviso
RESULTADO = {"resumen": "Resumen de la funcionalidad", "capa": "web", "supuestos": ["Supuesto"], "campos": [],
             "ambiguedades": [{"pregunta": "¿Primera pregunta?", "impacto": "Riesgo A"}, {"pregunta": "¿Segunda pregunta?", "impacto": "Riesgo B"}],
             "casos": CASOS_IA, "_uso_tokens": {"entrada": 100, "salida": 4000}}


def abrir_app(monkeypatch, resultado):
    monkeypatch.setattr(q, "crear_cliente", lambda proveedor: (object(), (Exception,)))
    monkeypatch.setattr(q, "analizar_historia", lambda c, h, p, m, **k: json.loads(json.dumps(resultado)))
    return abrir_pagina()


def generar(at, historia="E01_registro_usuario"):
    at.text_area[0].set_value("Como usuario quiero algo").run()
    at.button[0].click().run()
    return at


def test_la_app_carga_sin_errores_y_el_boton_espera_una_historia(monkeypatch):
    at = abrir_app(monkeypatch, RESULTADO)
    assert not at.exception
    assert at.button[0].disabled  # sin texto de historia no se puede generar


def test_genera_y_muestra_resumen_metricas_ambiguedades_y_avisos(monkeypatch):
    at = generar(abrir_app(monkeypatch, RESULTADO))
    assert not at.exception and not at.error
    metricas = {m.label: m.value for m in at.metric}
    assert metricas["Casos propuestos"] == "3" and metricas["Ambigüedades"] == "2"
    assert metricas["Tiempo estimado"] == "50 min – 1 h"
    assert any("posible dato inventado" in w.value for w in at.warning)          # el caso con "99 segundos"
    textos = " ".join(m.value for m in at.markdown)
    assert "¿Primera pregunta?" in textos and "¿Segunda pregunta?" in textos


def test_la_descarga_exige_marcar_que_se_reviso(monkeypatch):
    at = generar(abrir_app(monkeypatch, RESULTADO))
    assert len(at.get("download_button")) == 0
    at.checkbox[0].check().run()
    assert len(at.get("download_button")) == 4 and not at.exception  # Excel, Gherkin, Jira y Xray


def test_el_panel_de_caso_completo_muestra_el_caso_elegido(monkeypatch):
    at = generar(abrir_app(monkeypatch, RESULTADO))
    selector = next(s for s in at.selectbox if s.key and s.key.startswith("detalle_"))
    selector.select_index(2).run()
    textos = " ".join(m.value for m in at.markdown)
    assert "#### CP-003" in textos and "**Resultado esperado**" in textos


def test_un_resultado_antiguo_sin_complejidad_no_rompe_la_app(monkeypatch):
    antiguo = json.loads(json.dumps(RESULTADO))
    for c in antiguo["casos"]:
        c.pop("complejidad"), c.pop("tiempo_estimado_min")
    at = generar(abrir_app(monkeypatch, antiguo))
    assert not at.exception
    assert {m.label: m.value for m in at.metric}["Tiempo estimado"] == "—"


def test_un_error_del_agente_se_muestra_sin_tumbar_la_app(monkeypatch):
    monkeypatch.setattr(q, "crear_cliente", lambda proveedor: (object(), (Exception,)))

    def falla(*a, **k):
        raise q.CuotaDiariaAgotada("Se agotó la cuota diaria de Gemini")

    monkeypatch.setattr(q, "analizar_historia", falla)
    at = abrir_pagina()
    at.text_area[0].set_value("historia").run()
    at.button[0].click().run()
    assert not at.exception and any("cuota diaria" in e.value for e in at.error)


def test_sin_demo_solo_hay_un_cuadro_de_texto_y_los_ejemplos_son_botones(monkeypatch):
    at = abrir_app(monkeypatch, RESULTADO)
    assert "origen_historia" not in {s.key for s in at.selectbox}
    assert "ejemplo_historia" in {p.key for p in at.pills}


def test_elegir_un_ejemplo_rellena_el_texto_sin_llamar_a_la_api(monkeypatch):
    at = abrir_app(monkeypatch, RESULTADO)
    ejemplo = at.pills(key="ejemplo_historia").options[0]
    at.pills(key="ejemplo_historia").set_value(ejemplo).run()
    assert not at.exception
    assert len(at.text_area(key="historia_texto").value) > 50
    assert not at.button[0].disabled
    assert "resultado" not in at.session_state or not at.session_state["resultado"]
