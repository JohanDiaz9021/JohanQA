"""Comportamiento ante errores del proveedor: cuota diaria, límite por minuto, red caída y JSON inválido."""

import json
import time

import pytest
from google.genai import errors, types

import qa_agent as q

DIARIO = {"error": {"code": 429, "message": "Quota exceeded ... Generate content requests per day limit exceeded on Free Tier.\n"
                                            "Please retry in 15h22m51.7s.",
                    "details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}
POR_MINUTO = {"error": {"code": 429, "message": "Quota exceeded ... PerMinute ... Please retry in 26.3s."}}
SATURADO = {"error": {"code": 503, "message": "The model is overloaded."}}


class Respuesta:
    def __init__(self, texto=None):
        self.text = texto if texto is not None else json.dumps({"resumen": "x", "capa": "web", "ambiguedades": [], "supuestos": [], "casos": []})
        self.usage_metadata = types.GenerateContentResponseUsageMetadata(prompt_token_count=10, candidates_token_count=20, thoughts_token_count=5)


def cliente_con(*secuencia):
    cola = list(secuencia)

    class Modelos:
        def generate_content(self, **kwargs):
            siguiente = cola.pop(0)
            if isinstance(siguiente, Exception):
                raise siguiente
            return siguiente

    cliente = type("ClienteFalso", (), {})()
    cliente.models = Modelos()
    return cliente


@pytest.fixture
def esperas(monkeypatch):
    registro = []
    monkeypatch.setattr(time, "sleep", lambda s: registro.append(s))
    return registro


def test_la_cuota_diaria_corta_de_inmediato_sin_esperar(esperas):
    with pytest.raises(q.CuotaDiariaAgotada) as e:
        q.analizar_historia_gemini(cliente_con(errors.ClientError(429, DIARIO)), "historia")
    assert esperas == [] and "15h22m51.7s" in str(e.value) and "20 solicitudes" in str(e.value)


def test_el_limite_por_minuto_espera_lo_que_pide_el_servidor(esperas):
    q.analizar_historia_gemini(cliente_con(errors.ClientError(429, POR_MINUTO), Respuesta()), "historia")
    assert esperas == [27]


def test_un_servicio_saturado_se_reintenta_con_esperas_crecientes(esperas):
    q.analizar_historia_gemini(cliente_con(errors.ServerError(503, SATURADO), errors.ServerError(503, SATURADO), Respuesta()), "historia")
    assert esperas == [5, 15]


def test_tras_agotar_los_reintentos_el_error_se_propaga(esperas):
    with pytest.raises(errors.ServerError):
        q.analizar_historia_gemini(cliente_con(*[errors.ServerError(503, SATURADO)] * 4), "historia")
    assert esperas == [5, 15, 40]


def test_una_caida_de_red_se_reintenta(esperas):
    q.analizar_historia_gemini(cliente_con(OSError("[Errno 11001] getaddrinfo failed"), Respuesta()), "historia")
    assert esperas == [5]


def test_un_error_de_cliente_que_no_es_temporal_no_se_reintenta(esperas):
    with pytest.raises(errors.ClientError):
        q.analizar_historia_gemini(cliente_con(errors.ClientError(400, {"error": {"code": 400, "message": "petición inválida"}})), "historia")
    assert esperas == []


def test_los_tokens_incluyen_el_pensamiento_de_gemini():
    resultado = q.analizar_historia_gemini(cliente_con(Respuesta()), "historia")
    assert resultado["_uso_tokens"] == {"entrada": 10, "salida": 25}


def test_una_respuesta_que_no_es_json_da_un_error_claro():
    with pytest.raises(RuntimeError, match="JSON válido"):
        q.analizar_historia_gemini(cliente_con(Respuesta("esto no es json")), "historia")


def test_el_presupuesto_de_pensamiento_se_toma_del_entorno(monkeypatch):
    capturado = {}

    class Modelos:
        def generate_content(self, **kwargs):
            capturado["config"] = kwargs["config"]
            return Respuesta()

    cliente = type("C", (), {})()
    cliente.models = Modelos()
    monkeypatch.setenv("GEMINI_THINKING", "1024")
    q.analizar_historia_gemini(cliente, "historia")
    assert capturado["config"].thinking_config.thinking_budget == 1024


def test_un_texto_danado_se_reintenta_sin_pensamiento_de_mas(monkeypatch):
    danado = Respuesta(json.dumps({"resumen": "Sesi\nn", "capa": "web", "ambiguedades": [], "supuestos": [], "casos": []}))
    sano = Respuesta()
    llamadas = []

    def falso(cliente, historia, modo):
        llamadas.append(1)
        return json.loads((danado, danado, sano)[len(llamadas) - 1].text)

    monkeypatch.setattr(q, "analizar_historia_gemini", falso)
    resultado = q.analizar_historia(None, "historia", "gemini", "completo")
    assert len(llamadas) == 3 and resultado["_texto_corrupto"] is False
