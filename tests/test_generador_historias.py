"""Generador de historias: validaciones en código, formato para el agente QA y caché (todo con modelos falsos)."""

import copy

import pytest

import generador_historias as G
import qa_agent as q

CONTEXTO = "Sistema de costos: la persona hace login, se le asigna un proyecto y registra horas de trabajo. Máximo 8 horas por día."


def historia(**extra):
    h = {"titulo": "Registrar horas", "rol": "colaborador", "quiero": "registrar mis horas de trabajo",
         "para": "que el proyecto conozca su costo", "capa": "web", "prioridad": "media",
         "criterios": ["Se guardan las horas del día en el proyecto elegido.", "Si el dato no es válido, no se guarda y se informa."]}
    h.update(extra)
    return h


def resultado(*historias, preguntas=({"pregunta": "¿Cuántas horas por día?", "impacto": "Sin límite no se prueba"},)):
    return G.preparar({"resumen": "r", "preguntas": list(preguntas), "supuestos": [], "historias": list(historias) or [historia()]})


# ----------------------------------------------------------------------------- preparar
def test_el_codigo_asigna_los_ids_y_marca_todo_como_propuesta():
    r = resultado(historia(), historia(titulo="Otra"))
    assert [h["id"] for h in r["historias"]] == ["HU-001", "HU-002"]
    assert {h["estado"] for h in r["historias"]} == {"propuesta"}


def test_los_ids_que_invente_el_modelo_se_ignoran():
    assert resultado(historia(id="X-9"))["historias"][0]["id"] == "HU-001"


# ----------------------------------------------------------------------------- validar_historias
def test_un_resultado_sano_no_da_avisos():
    assert G.validar_historias(resultado(), CONTEXTO) == []


def test_avisa_si_no_hay_historias():
    assert any("ninguna historia" in a for a in G.validar_historias({"historias": [], "preguntas": []}))


@pytest.mark.parametrize("campo", ["titulo", "rol", "quiero", "para"])
def test_avisa_si_falta_una_parte_de_la_historia(campo):
    assert any(campo in a for a in G.validar_historias(resultado(historia(**{campo: "  "})), CONTEXTO))


def test_avisa_de_pocos_criterios():
    assert any("1 criterio" in a for a in G.validar_historias(resultado(historia(criterios=["Uno solo."])), CONTEXTO))


def test_avisa_de_demasiados_criterios():
    r = resultado(historia(criterios=[f"Criterio {i}" for i in range(G.MAX_CRITERIOS + 1)]))
    assert any("varias historias" in a for a in G.validar_historias(r, CONTEXTO))


def test_avisa_de_criterios_poco_verificables():
    r = resultado(historia(criterios=["El sistema funciona correctamente.", "Se guarda el dato."]))
    assert any("poco verificable" in a for a in G.validar_historias(r, CONTEXTO))


def test_avisa_de_titulos_repetidos_aunque_cambien_acentos_o_mayusculas():
    r = resultado(historia(titulo="Registrar horas"), historia(titulo="REGISTRÁR HORAS"))
    assert any("mismo título" in a for a in G.validar_historias(r, CONTEXTO))


def test_avisa_si_el_modelo_no_pregunto_nada():
    assert any("ninguna pregunta" in a for a in G.validar_historias(resultado(preguntas=()), CONTEXTO))


def test_avisa_de_los_datos_por_definir_para_resolverlos_antes_de_probar():
    r = resultado(historia(criterios=["No se pueden registrar más de [POR DEFINIR: máximo diario] horas.", "Se guarda."]))
    assert any("por definir" in a for a in G.validar_historias(r, CONTEXTO))


# ----------------------------------------------------------------------------- datos inventados
@pytest.mark.parametrize("criterio", [
    "El nombre tiene máximo 100 caracteres.", "Se descarga reporte_costos.xlsx.", "Llama a POST /api/horas.", "Responde en 3 segundos.",
])
def test_detecta_datos_que_la_descripcion_no_menciona(criterio):
    avisos = G.datos_inventados(resultado(historia(criterios=[criterio, "Se guarda."])), CONTEXTO)
    assert len(avisos) == 1 and "HU-001" in avisos[0]


@pytest.mark.parametrize("criterio", [
    "No se admiten más de 8 horas por día.",                                # la cifra viene del contexto
    "No se admiten más de 12 horas [POR DEFINIR: confirmar el límite].",    # cifra propuesta, declarada como pendiente
    "Se guardan las horas del día.",
])
def test_no_marca_lo_que_viene_del_contexto_ni_lo_declarado_por_definir(criterio):
    assert G.datos_inventados(resultado(historia(criterios=[criterio, "Se guarda."])), CONTEXTO) == []


def test_una_cifra_cercana_a_la_del_contexto_tambien_es_un_invento():
    """A diferencia de un caso de prueba, en una historia 9 horas cuando el contexto dice 8 no es análisis de límites."""
    assert G.datos_inventados(resultado(historia(criterios=["Máximo 9 horas por día.", "Se guarda."])), CONTEXTO)


# ----------------------------------------------------------------------------- salida para el agente QA
def test_la_historia_sale_en_el_formato_de_las_historias_del_proyecto():
    md = G.historia_a_markdown(historia(criterios=["1. Se guarda.", "2) Se informa."]))
    assert md.splitlines() == [
        "# Registrar horas", "", "**Como** colaborador", "**quiero** registrar mis horas de trabajo",
        "**para** que el proyecto conozca su costo.", "", "## Criterios de aceptación", "1. Se guarda.", "2. Se informa."]


def test_la_historia_generada_es_una_entrada_valida_para_el_agente_qa():
    """El texto que sale del generador es el que lee analizar_historia: debe construirse como cualquier historia."""
    peticion = q.construir_peticion(G.historia_a_markdown(historia()), "completo")
    assert "Registrar horas" in str(peticion["messages"]) and "## Criterios de aceptación" in str(peticion["messages"])


# ----------------------------------------------------------------------------- generación, esquema y caché
class ModeloFalso:
    def __init__(self):
        self.llamadas = 0

    def __call__(self, cliente, proveedor, sistema, contenido, esquema, max_salida=None):
        self.llamadas += 1
        assert esquema is G.ESQUEMA_HISTORIAS and CONTEXTO in contenido and "No inventes datos" in sistema
        return copy.deepcopy({"resumen": "r", "preguntas": [], "supuestos": [], "historias": [historia()], "_uso_tokens": {"salida": 5}})


@pytest.fixture
def modelo(monkeypatch):
    falso = ModeloFalso()
    monkeypatch.setattr(q, "llamar_json", falso)
    return falso


def test_genera_historias_y_les_pone_id_y_estado(modelo):
    r = G.generar_historias(object(), "gemini", CONTEXTO)
    assert r["historias"][0]["id"] == "HU-001" and r["historias"][0]["estado"] == "propuesta"


def test_con_cache_la_misma_descripcion_no_vuelve_a_llamar(modelo):
    primera = G.generar_historias(object(), "gemini", CONTEXTO, usar_cache=True)
    segunda = G.generar_historias(object(), "gemini", CONTEXTO, usar_cache=True)
    assert modelo.llamadas == 1 and segunda["_de_cache"] is True and not primera.get("_de_cache")
    assert "_uso_tokens" not in segunda


def test_sin_cache_siempre_llama(modelo):
    G.generar_historias(object(), "gemini", CONTEXTO)
    G.generar_historias(object(), "gemini", CONTEXTO)
    assert modelo.llamadas == 2


def test_la_cache_de_historias_no_se_mezcla_con_la_del_agente_qa():
    """Mismo texto, otra tarea: la clave incluye la tarea, el prompt y el esquema."""
    k_qa = G.cache_resultados.clave(CONTEXTO, "gemini", q.MODELOS["gemini"], "completo", q.prompt_sistema("completo"), {})
    k_hu = G.cache_resultados.clave(CONTEXTO, "gemini", q.MODELOS["gemini"], "historias", G.prompt_sistema(), G.ESQUEMA_HISTORIAS)
    assert k_qa != k_hu


def test_el_esquema_obliga_a_los_campos_y_a_los_valores_de_capa_y_prioridad():
    item = G.ESQUEMA_HISTORIAS["properties"]["historias"]["items"]
    assert set(item["required"]) == {"titulo", "rol", "quiero", "para", "capa", "prioridad", "criterios"}
    assert item["properties"]["capa"]["enum"] == ["web", "api", "ambas"]
    assert G.ESQUEMA_HISTORIAS["required"] == ["resumen", "preguntas", "supuestos", "historias"]


def test_el_prompt_prohibe_inventar_y_manda_a_preguntar():
    prompt = G.prompt_sistema()
    assert "No inventes datos" in prompt and "[POR DEFINIR" in prompt and "preguntas" in prompt
