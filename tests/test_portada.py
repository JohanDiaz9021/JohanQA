"""Portada y página «Generar historias»: navegación, paso de texto entre páginas y que no se pierda trabajo al navegar."""

import copy
import json

import pytest
from conftest import RAIZ, abrir_pagina
from streamlit.testing.v1 import AppTest
from test_interfaz import RESULTADO

import generador_historias as G
import qa_agent as q

PORTADA, CASOS, HISTORIAS = "app_pages/portada.py", "app_pages/casos.py", "app_pages/historias.py"
CONTEXTO = "Sistema de costos: login, asignar un proyecto y registrar horas de trabajo."


def boton(at, etiqueta):
    return next(b for b in at.button if b.label == etiqueta)


def titulo(at):
    return [t.value for t in at.title]


@pytest.fixture(autouse=True)
def agente_simulado(monkeypatch):
    monkeypatch.setattr(q, "crear_cliente", lambda proveedor: (object(), (Exception,)))
    monkeypatch.setattr(q, "analizar_historia", lambda c, h, p, m, **k: json.loads(json.dumps(RESULTADO)))


@pytest.fixture
def sin_claves(monkeypatch):
    for variable in q.CLAVES.values():
        monkeypatch.delenv(variable, raising=False)


def historia(**extra):
    h = {"titulo": "Registrar horas", "rol": "colaborador", "quiero": "registrar mis horas", "para": "conocer el costo",
         "capa": "web", "prioridad": "media", "criterios": ["Se guardan las horas.", "Si el dato no es válido, no se guarda."]}
    h.update(extra)
    return h


def propuesta(*historias, preguntas=({"pregunta": "¿Cuántas horas por día?", "impacto": "Sin límite no se prueba"},)):
    return G.preparar({"resumen": "Entendí un sistema de costos", "preguntas": list(preguntas), "supuestos": ["Hay un supervisor"],
                       "historias": list(historias) or [historia()]})


@pytest.fixture
def generador(monkeypatch):
    monkeypatch.setattr(G, "generar_historias", lambda c, p, ctx, usar_cache=False: copy.deepcopy(
        propuesta(historia(), historia(titulo="Asignar proyecto"))))


# ----------------------------------------------------------------------------- portada
def test_la_portada_es_la_pagina_de_inicio_y_arranca_sin_errores():
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    assert not at.exception and titulo(at) == ["¿Qué quieres probar hoy?"]
    assert [b.label for b in at.button] == ["Historia → casos", "Generar historias", "Revisar y exportar", "Agente de pruebas", "Ver una demo"]


def test_el_agente_de_pruebas_aparece_deshabilitado_y_no_finge_funcionar():
    at = abrir_pagina(PORTADA)
    assert boton(at, "Agente de pruebas").disabled


def test_revisar_y_exportar_solo_se_habilita_cuando_hay_casos_generados():
    at = abrir_pagina(PORTADA)
    assert boton(at, "Revisar y exportar").disabled
    at = abrir_pagina(CASOS)
    at.text_area[0].set_value("Como usuario quiero algo").run()
    at.button[0].click().run()
    at.switch_page(PORTADA).run()
    assert not boton(at, "Revisar y exportar").disabled
    boton(at, "Revisar y exportar").click().run()
    assert titulo(at) == ["De una historia a sus casos de prueba"] and at.session_state["resultado"]


def test_el_texto_de_la_portada_llega_a_la_pagina_de_casos_como_historia_nueva():
    at = abrir_pagina(PORTADA)
    at.text_area(key="portada_texto").set_value("Como visitante quiero crear una cuenta").run()
    boton(at, "Historia → casos").click().run()
    assert titulo(at) == ["De una historia a sus casos de prueba"] and not at.exception
    assert at.text_area[0].value == "Como visitante quiero crear una cuenta"
    assert not at.button[0].disabled                      # ya se puede generar


def test_sin_texto_la_portada_lleva_a_casos_sin_historia():
    at = abrir_pagina(PORTADA)
    boton(at, "Historia → casos").click().run()
    assert titulo(at) == ["De una historia a sus casos de prueba"] and at.text_area[0].value == ""


def test_el_texto_de_la_portada_llega_a_generar_historias():
    at = abrir_pagina(PORTADA)
    at.text_area(key="portada_texto").set_value(CONTEXTO).run()
    boton(at, "Generar historias").click().run()
    assert titulo(at) == ["Generar historias"] and at.text_area(key="contexto_historias").value == CONTEXTO


def test_ver_una_demo_activa_el_modo_demo_y_abre_los_ejemplos(sin_claves):
    at = abrir_pagina(PORTADA)
    boton(at, "Ver una demo").click().run()
    assert titulo(at) == ["De una historia a sus casos de prueba"] and at.session_state["modo_demo"] is True
    assert at.selectbox(key="origen_demo").options


def test_en_modo_demo_la_portada_avisa_y_generar_historias_no_esta_disponible(sin_claves):
    at = abrir_pagina(PORTADA)
    assert any("Modo demo" in i.value for i in at.info)
    assert boton(at, "Generar historias").disabled


def test_en_modo_demo_el_texto_escrito_no_se_manda_a_la_pagina_de_casos(sin_claves):
    """En modo demo se usan los ejemplos guardados: mandar el texto crearía la falsa impresión de que se analizó."""
    at = abrir_pagina(PORTADA)
    at.text_area(key="portada_texto").set_value("Mi historia").run()
    boton(at, "Historia → casos").click().run()
    assert "_historia_pendiente" not in at.session_state


# ----------------------------------------------------------------------------- no se pierde trabajo al navegar
def test_las_ediciones_de_la_tabla_sobreviven_a_pasar_por_la_portada_y_volver():
    at = abrir_pagina(CASOS)
    at.text_area[0].set_value("Como usuario quiero algo").run()
    at.button[0].click().run()
    clave = f"editor_{at.session_state['generacion']}_0"
    at.session_state[clave] = {"edited_rows": {0: {"titulo": "TÍTULO EDITADO"}}, "added_rows": [], "deleted_rows": []}
    at.run()
    at.switch_page(PORTADA).run()
    assert clave not in at.session_state                  # Streamlit borró el estado del editor al salir...
    at.switch_page(CASOS).run()
    assert not at.exception
    assert at.data_editor[0].value.iloc[0]["titulo"] == "TÍTULO EDITADO"   # ...pero la edición se conservó


def test_volver_dos_veces_tampoco_pierde_las_ediciones():
    at = abrir_pagina(CASOS)
    at.text_area[0].set_value("Como usuario quiero algo").run()
    at.button[0].click().run()
    at.session_state[f"editor_{at.session_state['generacion']}_0"] = {
        "edited_rows": {1: {"titulo": "EDITADO"}}, "added_rows": [], "deleted_rows": []}
    at.run()
    for _ in range(2):
        at.switch_page(PORTADA).run()
        at.switch_page(CASOS).run()
    assert at.data_editor[0].value.iloc[1]["titulo"] == "EDITADO" and not at.exception


def test_un_analisis_nuevo_descarta_las_ediciones_de_la_historia_anterior():
    at = abrir_pagina(CASOS)
    at.text_area[0].set_value("Como usuario quiero algo").run()
    at.button[0].click().run()
    at.session_state[f"editor_{at.session_state['generacion']}_0"] = {
        "edited_rows": {0: {"titulo": "EDITADO"}}, "added_rows": [], "deleted_rows": []}
    at.run()
    at.button[0].click().run()                            # generar de nuevo
    assert at.data_editor[0].value.iloc[0]["titulo"] != "EDITADO"


def test_el_modelo_elegido_se_conserva_al_pasar_por_la_portada():
    at = abrir_pagina(CASOS)
    at.selectbox(key="proveedor").select("claude").run()
    at.switch_page(PORTADA).run()
    at.switch_page(CASOS).run()
    assert at.selectbox(key="proveedor").value == "claude"


def test_la_historia_escrita_se_conserva_al_pasar_por_la_portada():
    at = abrir_pagina(CASOS)
    at.text_area[0].set_value("Mi historia a medias").run()
    at.switch_page(PORTADA).run()
    at.switch_page(CASOS).run()
    assert at.text_area[0].value == "Mi historia a medias"


# ----------------------------------------------------------------------------- Generar historias
def test_genera_y_muestra_resumen_preguntas_supuestos_e_historias(generador):
    at = abrir_pagina(HISTORIAS)
    at.text_area(key="contexto_historias").set_value(CONTEXTO).run()
    boton(at, "Proponer historias").click().run()
    assert not at.exception
    assert any("sistema de costos" in i.value for i in at.info)
    etiquetas = [e.label for e in at.expander]
    assert any(e.startswith("Preguntas para el equipo (1)") for e in etiquetas)
    assert any("HU-001 · Registrar horas" in e and "propuesta, sin revisar" in e for e in etiquetas)
    assert any("HU-002 · Asignar proyecto" in e for e in etiquetas)


def test_sin_descripcion_no_se_puede_proponer():
    assert boton(abrir_pagina(HISTORIAS), "Proponer historias").disabled


def test_una_historia_no_pasa_al_agente_qa_hasta_que_una_persona_la_aprueba(generador):
    at = abrir_pagina(HISTORIAS)
    at.text_area(key="contexto_historias").set_value(CONTEXTO).run()
    boton(at, "Proponer historias").click().run()
    assert boton(at, "Generar casos de esta historia").disabled
    assert "0** de 2 historias aprobadas" in at.markdown[-1].value or any("0** de 2" in m.value for m in at.markdown)
    at.checkbox(key="hu_1_0_ok").check().run()
    assert not boton(at, "Generar casos de esta historia").disabled
    assert at.session_state["hist_resultado"]["historias"][0]["estado"] == "aprobada"


def test_la_historia_aprobada_llega_al_agente_qa_en_su_formato(generador):
    at = abrir_pagina(HISTORIAS)
    at.text_area(key="contexto_historias").set_value(CONTEXTO).run()
    boton(at, "Proponer historias").click().run()
    at.text_area(key="hu_1_0_criterios").set_value("Se guardan las horas.\n2. Se informa si falla.").run()
    at.checkbox(key="hu_1_0_ok").check().run()
    boton(at, "Generar casos de esta historia").click().run()
    assert titulo(at) == ["De una historia a sus casos de prueba"] and not at.exception
    texto = at.text_area[0].value
    assert texto.startswith("# Registrar horas") and "**Como** colaborador" in texto
    assert "1. Se guardan las horas." in texto and "2. Se informa si falla." in texto    # numeración limpia, sin «2. 2.»


def test_las_ediciones_y_la_aprobacion_de_las_historias_sobreviven_a_navegar(generador):
    at = abrir_pagina(HISTORIAS)
    at.text_area(key="contexto_historias").set_value(CONTEXTO).run()
    boton(at, "Proponer historias").click().run()
    at.text_input(key="hu_1_0_titulo").set_value("Registrar horas del día").run()
    at.checkbox(key="hu_1_0_ok").check().run()
    at.switch_page(PORTADA).run()
    at.switch_page(HISTORIAS).run()
    assert not at.exception
    assert at.text_input(key="hu_1_0_titulo").value == "Registrar horas del día"
    assert at.checkbox(key="hu_1_0_ok").value is True


def test_los_avisos_del_codigo_se_muestran_junto_a_las_historias(monkeypatch):
    monkeypatch.setattr(G, "generar_historias", lambda c, p, ctx, usar_cache=False: propuesta(
        historia(criterios=["El archivo reporte_costos.xlsx se descarga.", "Se guarda."])))
    at = abrir_pagina(HISTORIAS)
    at.text_area(key="contexto_historias").set_value(CONTEXTO).run()
    boton(at, "Proponer historias").click().run()
    assert any("posible dato inventado" in w.value for w in at.warning)


def test_un_error_del_modelo_se_muestra_sin_tumbar_la_app(monkeypatch):
    def falla(*a, **k):
        raise q.CuotaDiariaAgotada("Se agotó la cuota diaria de Gemini")

    monkeypatch.setattr(G, "generar_historias", falla)
    at = abrir_pagina(HISTORIAS)
    at.text_area(key="contexto_historias").set_value(CONTEXTO).run()
    boton(at, "Proponer historias").click().run()
    assert not at.exception and any("cuota diaria" in e.value for e in at.error)


def test_la_pagina_de_historias_pide_clave_en_modo_demo(sin_claves):
    at = abrir_pagina(HISTORIAS)
    assert not at.exception and any("necesita una clave" in i.value for i in at.info)
