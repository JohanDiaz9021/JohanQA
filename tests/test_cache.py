"""Caché de respuestas del modelo: la misma consulta no vuelve a llamar a la API (todo con modelos falsos)."""

import json

import pytest

import cache_resultados as C
import qa_agent as q


class ModeloFalso:
    """Cuenta las llamadas y devuelve una respuesta cruda como la de Gemini."""

    def __init__(self, **extra):
        self.llamadas, self.extra = 0, extra

    def __call__(self, cliente, historia, modo="completo"):
        self.llamadas += 1
        return {"resumen": "R", "capa": "api", "ambiguedades": [], "supuestos": [], "campos": [],
                "casos": [{"id": "CP-001", "titulo": "t", "complejidad": "media"}], "_uso_tokens": {"entrada": 1, "salida": 9},
                **self.extra}


@pytest.fixture
def modelo(monkeypatch):
    falso = ModeloFalso()
    monkeypatch.setattr(q, "analizar_historia_gemini", falso)
    return falso


def analizar(historia="Como X quiero Y", proveedor="gemini", modo="completo", usar_cache=True):
    return q.analizar_historia(object(), historia, proveedor, modo, usar_cache=usar_cache)


def test_la_segunda_consulta_identica_no_llama_al_modelo(modelo):
    primera, segunda = analizar(), analizar()
    assert modelo.llamadas == 1
    assert not primera.get("_de_cache") and segunda["_de_cache"] is True
    assert segunda["casos"][0]["titulo"] == "t"


def test_un_resultado_reutilizado_no_declara_tokens_gastados(modelo):
    analizar()
    assert "_uso_tokens" not in analizar()


def test_sin_pedir_cache_siempre_llama_al_modelo(modelo):
    """Es lo que usa el evaluador: repetir la misma consulta a propósito para medir variabilidad."""
    analizar(usar_cache=False), analizar(usar_cache=False)
    assert modelo.llamadas == 2


def test_por_defecto_la_funcion_no_usa_cache(modelo):
    q.analizar_historia(object(), "h", "gemini", "completo")
    q.analizar_historia(object(), "h", "gemini", "completo")
    assert modelo.llamadas == 2


@pytest.mark.parametrize("cambio", [
    {"historia": "Como X quiero Z"}, {"modo": "hibrido"},
])
def test_si_cambia_la_historia_o_el_modo_se_vuelve_a_llamar(modelo, cambio):
    analizar()
    analizar(**cambio)
    assert modelo.llamadas == 2


def test_si_cambia_el_pensamiento_se_vuelve_a_llamar(modelo, monkeypatch):
    monkeypatch.setenv("GEMINI_THINKING", "1024")
    analizar()
    monkeypatch.setenv("GEMINI_THINKING", "0")
    analizar()
    assert modelo.llamadas == 2


def test_si_cambia_la_variante_del_prompt_se_vuelve_a_llamar(modelo, monkeypatch):
    """Un experimento con --extras no debe recibir lo guardado por el prompt base."""
    monkeypatch.delenv("QA_EXTRAS", raising=False)
    analizar()
    monkeypatch.setenv("QA_EXTRAS", "ambiguedades_borde")
    analizar()
    assert modelo.llamadas == 2


def test_si_cambia_el_texto_del_prompt_se_vuelve_a_llamar(modelo, monkeypatch):
    analizar()
    monkeypatch.setattr(q, "prompt_sistema", lambda modo: "otro prompt")
    analizar()
    assert modelo.llamadas == 2


def test_espacios_al_final_de_linea_y_saltos_de_windows_no_cambian_la_consulta(modelo):
    analizar("Como X quiero Y   \nPara Z")
    analizar("  Como X quiero Y\r\nPara Z\n")
    assert modelo.llamadas == 1


def test_un_resultado_con_texto_danado_no_se_guarda(monkeypatch):
    falso = ModeloFalso(_texto_corrupto=True)
    monkeypatch.setattr(q, "analizar_historia_gemini", falso)
    monkeypatch.setattr(q, "texto_corrupto", lambda r: True)
    monkeypatch.setattr(q, "INTENTOS_TEXTO_LIMPIO", 1)
    analizar(), analizar()
    assert falso.llamadas == 2


def test_se_guarda_la_respuesta_cruda_y_las_plantillas_y_tiempos_se_recalculan(modelo, monkeypatch):
    """Si cambia la escala de tiempos, lo guardado no debe devolver minutos viejos."""
    analizar()
    guardado = json.loads(next(C.carpeta().glob("*.json")).read_text(encoding="utf-8"))
    assert "origen" not in guardado["casos"][0] and "tiempo_min" not in guardado["casos"][0]
    monkeypatch.setitem(q.RANGO_POR_COMPLEJIDAD, "media", (50, 55))
    monkeypatch.setattr(q, "tiempos_de_caso", lambda caso: {"tiempo_min": 50, "tiempo_max": 55, "tiempo_estimado_min": 53})
    assert analizar()["casos"][0]["tiempo_min"] == 50


def test_un_archivo_de_cache_danado_se_ignora_y_se_vuelve_a_llamar(modelo):
    analizar()
    next(C.carpeta().glob("*.json")).write_text("{ esto no es json", encoding="utf-8")
    assert analizar()["casos"] and modelo.llamadas == 2


def test_el_proveedor_forma_parte_de_la_clave(monkeypatch):
    gemini, claude = ModeloFalso(), ModeloFalso()
    monkeypatch.setattr(q, "_respuesta_del_modelo", lambda c, h, p, m: (gemini if p == "gemini" else claude)(c, h, m))
    analizar(proveedor="gemini")
    analizar(proveedor="claude")
    assert (gemini.llamadas, claude.llamadas) == (1, 1)


def test_tambien_funciona_con_claude(monkeypatch):
    claude = ModeloFalso()
    monkeypatch.setattr(q, "_respuesta_del_modelo", lambda c, h, p, m: claude(c, h, m))
    analizar(proveedor="claude"), analizar(proveedor="claude")
    assert claude.llamadas == 1


def test_vaciar_borra_lo_guardado(modelo):
    analizar()
    assert C.vaciar() == 1 and C.vaciar() == 0
    analizar()
    assert modelo.llamadas == 2


def test_el_evaluador_no_usa_la_cache():
    """El evaluador repite consultas a propósito: no debe activar la caché."""
    import evaluar
    from pathlib import Path
    assert "usar_cache" not in Path(evaluar.__file__).read_text(encoding="utf-8")
