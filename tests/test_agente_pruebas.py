"""El agente de pruebas: revisión del código generado, ejecución aislada, detector objetivo, generación e informe."""

import json
from pathlib import Path

import pytest
from conftest import RAIZ

import agente_pruebas as A
import qa_agent as q

REFERENCIAS = RAIZ / "tests" / "referencias"


def referencia(nombre: str) -> str:
    return (REFERENCIAS / f"{nombre}.py").read_text(encoding="utf-8")


def escribir_archivo(tmp_path: Path, codigo: str, nombre: str = "pruebas.py") -> Path:
    ruta = tmp_path / nombre
    ruta.write_text(A.armar_archivo(codigo), encoding="utf-8")
    return ruta


# ----------------------------------------------------------------------------- revisión estática
CODIGO_BUENO = "def test_cp_001_x(api):\n    assert api.get('/api/cuentas/ACC-001', headers=AUTH_ANA).status_code == 200\n"


def test_un_codigo_correcto_pasa_la_revision():
    assert A.revisar_codigo(CODIGO_BUENO) == []
    assert A.revisar_codigo(referencia("ref_completa")) == []


def test_un_error_de_sintaxis_se_informa_con_la_linea():
    assert "línea 1" in A.revisar_codigo("def test_x(:\n    pass")[0]


@pytest.mark.parametrize("codigo, fragmento", [
    ("import os\ndef test_a(api): pass", "Import no permitido: os"),
    ("import subprocess\ndef test_a(api): pass", "subprocess"),
    ("from requests import get\ndef test_a(api): pass", "requests"),
    ("from . import algo\ndef test_a(api): pass", "Import no permitido"),
    ("def test_a(api):\n    open('x')", "open"),
    ("def test_a(api):\n    eval('1+1')", "eval"),
    ("def test_a(api):\n    exec('pass')", "exec"),
    ("def test_a(api):\n    __import__('os')", "__import__"),
    ("def test_a(api):\n    x = ().__class__", "__class__"),
    ("def test_a(api):\n    api.os.system('x')", "system"),
])
def test_rechaza_codigo_peligroso(codigo, fragmento):
    problemas = A.revisar_codigo(codigo)
    assert problemas and any(fragmento in p for p in problemas), problemas


@pytest.mark.parametrize("codigo", ["import math\ndef test_a(api):\n    assert math.floor(1.5) == 1", "import json, re\ndef test_a(api): pass"])
def test_los_imports_seguros_estan_permitidos(codigo):
    assert A.revisar_codigo(codigo) == []


def test_rechaza_nombres_de_prueba_repetidos_porque_la_segunda_pisa_a_la_primera():
    problemas = A.revisar_codigo("def test_a(api): pass\ndef test_a(api): pass")
    assert any("repetido" in p for p in problemas)


def test_rechaza_un_archivo_sin_pruebas_y_la_redefinicion_de_fixtures():
    assert any("ninguna función test_" in p for p in A.revisar_codigo("def ayuda(): pass"))
    assert any("fixture" in p for p in A.revisar_codigo("@pytest.fixture\ndef otra(): pass\ndef test_a(api): pass"))
    assert any("api" in p for p in A.revisar_codigo("def api(): pass\ndef test_a(api): pass"))


def test_las_funciones_auxiliares_sin_prefijo_test_estan_permitidas():
    assert A.revisar_codigo("def preparar():\n    return 1\n\ndef test_a(api):\n    assert preparar() == 1") == []


# ----------------------------------------------------------------------------- utilidades
def test_quita_el_bloque_de_markdown_que_algunos_modelos_agregan():
    assert A.limpiar_codigo("```python\ndef test_a(api): pass\n```") == "def test_a(api): pass"
    assert A.limpiar_codigo("```\ndef test_a(api): pass\n```") == "def test_a(api): pass"
    assert A.limpiar_codigo("def test_a(api): pass") == "def test_a(api): pass"


def test_el_archivo_armado_trae_la_cabecera_fija_y_el_codigo_del_modelo():
    archivo = A.armar_archivo(CODIGO_BUENO)
    assert archivo.startswith("# Archivo generado") and "def api():" in archivo and "AUTH_ANA" in archivo and CODIGO_BUENO.strip() in archivo
    compile(archivo, "pruebas.py", "exec")                                       # el archivo completo es Python válido


@pytest.mark.parametrize("nombre, esperado", [("test_cp_003_monto_minimo", "CP-003"), ("test_cg_011_x", "CG-011"), ("test_otra_cosa", None)])
def test_el_id_del_caso_se_deduce_del_nombre_de_la_prueba(nombre, esperado):
    assert A.id_de_caso(nombre) == esperado


def test_seleccionar_casos_toma_solo_api_por_prioridad_y_con_tope():
    resultado = {"casos": [
        {"id": "CP-1", "capa": "web", "prioridad": "alta"}, {"id": "CG-1", "capa": "api", "prioridad": "baja", "origen": "plantilla"},
        {"id": "CP-2", "capa": "api", "prioridad": "media", "origen": "ia"}, {"id": "CP-3", "capa": "api", "prioridad": "alta", "origen": "ia"},
        {"id": "CG-2", "capa": "api", "prioridad": "alta", "origen": "plantilla"}]}
    assert [c["id"] for c in A.seleccionar_casos(resultado)] == ["CP-3", "CG-2", "CP-2", "CG-1"]   # sin la web; alta primero; IA antes que plantilla
    assert [c["id"] for c in A.seleccionar_casos(resultado, maximo=2)] == ["CP-3", "CG-2"]


def test_los_casos_guardados_de_la_demo_contienen_casos_de_api():
    casos = A.seleccionar_casos(json.loads(A.CASOS_POR_DEFECTO.read_text(encoding="utf-8")))
    assert len(casos) > 10 and all(c["capa"] == "api" for c in casos)


# ----------------------------------------------------------------------------- ejecución aislada
def test_ejecutar_distingue_pasa_falla_omite_y_error(tmp_path):
    codigo = ("def test_pasa(api):\n    assert True\n\n"
              "def test_falla(api):\n    assert 1 == 2, 'mensaje propio'\n\n"
              "def test_omitida(api):\n    pytest.skip('no aplica')\n\n"
              "def test_con_error(fixture_que_no_existe):\n    pass\n")
    pruebas = A.ejecutar(escribir_archivo(tmp_path, codigo))["pruebas"]
    assert {n: r["estado"] for n, r in pruebas.items()} == {"test_pasa": "ok", "test_falla": "fallo", "test_omitida": "omitida", "test_con_error": "error"}
    assert "mensaje propio" in pruebas["test_falla"]["mensaje"] and "no aplica" in pruebas["test_omitida"]["mensaje"]


def test_el_subproceso_no_recibe_las_claves_del_entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-secreta-123")
    monkeypatch.setenv("MI_PASSWORD", "otra-secreta")
    codigo = ("def test_sin_claves(api):\n"
              "    assert os.environ.get('GEMINI_API_KEY') is None\n"
              "    assert os.environ.get('MI_PASSWORD') is None\n")
    assert A.ejecutar(escribir_archivo(tmp_path, codigo))["pruebas"]["test_sin_claves"]["estado"] == "ok"


def test_los_errores_a_activar_llegan_al_subproceso(tmp_path):
    codigo = "def test_errores(api):\n    assert os.environ['DEMO_ERRORES'] == 'B1,B2'\n"
    assert A.ejecutar(escribir_archivo(tmp_path, codigo), {"B2", "B1"})["pruebas"]["test_errores"]["estado"] == "ok"


def test_un_bucle_infinito_se_corta_por_tiempo_limite(tmp_path):
    with pytest.raises(RuntimeError, match="tiempo límite"):
        A.ejecutar(escribir_archivo(tmp_path, "def test_cuelga(api):\n    while True:\n        pass\n"), tiempo_limite=3)


def test_un_archivo_que_no_se_puede_importar_da_un_error_claro(tmp_path):
    ruta = tmp_path / "roto.py"
    ruta.write_text("import modulo_que_no_existe\n\ndef test_a(): pass\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="ninguna prueba ejecutable.*modulo_que_no_existe"):
        A.evaluar_errores(ruta)


# ----------------------------------------------------------------------------- el detector objetivo (calibración del banco de pruebas)
@pytest.fixture(scope="module")
def evaluaciones(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("referencias")
    return {n: A.evaluar_errores(escribir_archivo(tmp, referencia(n), f"{n}.py")) for n in ("ref_completa", "ref_debil", "ref_media_con_invalida")}


def test_una_suite_completa_detecta_los_cinco_errores_cada_uno_con_su_prueba(evaluaciones):
    e = evaluaciones["ref_completa"]
    assert e["resumen"]["errores_detectados"] == 5 and e["resumen"]["invalidas"] == 0 and e["resumen"]["validas"] == 16
    assert {k: sorted(v["detectores"]) for k, v in e["por_error"].items()} == {
        "B1": ["test_cp_003_monto_minimo_exacto"],
        "B2": ["test_cp_009_limite_diario_acumulado", "test_cp_010_limite_diario_exacto"],
        "B3": ["test_cp_011_cuenta_de_origen_ajena"],
        "B4": ["test_cp_008_transferir_todo_el_saldo"],
        "B5": ["test_cp_006_monto_negativo"],
    }


def test_una_suite_debil_que_solo_prueba_lo_obvio_no_detecta_ninguno(evaluaciones):
    e = evaluaciones["ref_debil"]
    assert e["resumen"]["errores_detectados"] == 0 and e["fallas_build_completa"] == {}


def test_el_detector_distingue_niveles_intermedios_y_excluye_las_pruebas_invalidas(evaluaciones):
    e = evaluaciones["ref_media_con_invalida"]
    assert e["resumen"]["errores_detectados"] == 2
    assert [k for k, v in e["por_error"].items() if v["detectado"]] == ["B3", "B5"]
    assert list(e["invalidas"]) == ["test_cp_004_monto_cero_esperando_400"]
    assert all("test_cp_004_monto_cero_esperando_400" not in v["detectores"] for v in e["por_error"].values())


def test_en_la_version_con_todos_los_errores_se_ve_el_enmascaramiento(evaluaciones):
    """cp_010 detecta B2 por separado, pero con B1 activo el segundo envío de 1.00 se rechaza y la prueba 'pasa' por casualidad."""
    fallas = evaluaciones["ref_completa"]["fallas_build_completa"]
    assert "test_cp_009_limite_diario_acumulado" in fallas and "test_cp_010_limite_diario_exacto" not in fallas
    assert all("assert" in mensaje.lower() or "esperaba" in mensaje for mensaje in fallas.values())


# ----------------------------------------------------------------------------- generación con el modelo
class ModeloFalso:
    """Reemplaza a q.llamar_json: entrega respuestas preparadas y guarda lo que se le pidió."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.pedidos = []

    def __call__(self, cliente, proveedor, sistema, contenido, esquema, max_salida=None):
        self.pedidos.append({"sistema": sistema, "contenido": contenido, "esquema": esquema})
        respuesta = self.respuestas.pop(0)
        if isinstance(respuesta, Exception):
            raise respuesta
        return respuesta


def salida(codigo, notas=(), entrada=100, salida_tokens=500):
    return {"codigo": codigo, "notas": list(notas), "_uso_tokens": {"entrada": entrada, "salida": salida_tokens}}


CASOS = [{"id": "CP-001", "titulo": "Transferencia exitosa", "prioridad": "alta", "precondiciones": "", "pasos": ["Enviar"], "datos_prueba": "", "resultado_esperado": "201"}]


def test_acepta_la_primera_respuesta_valida_y_suma_los_tokens(monkeypatch):
    modelo = ModeloFalso(salida(CODIGO_BUENO, ["Se omitió CP-009"]))
    monkeypatch.setattr(q, "llamar_json", modelo)
    r = A.generar_pruebas(None, "gemini", "historia", CASOS, "{}")
    assert r["codigo"] == CODIGO_BUENO.strip() and r["notas"] == ["Se omitió CP-009"] and r["intentos"] == 1
    assert r["_uso_tokens"] == {"entrada": 100, "salida": 500} and len(modelo.pedidos) == 1


def test_el_modelo_recibe_la_historia_el_contrato_los_casos_y_el_esquema(monkeypatch):
    modelo = ModeloFalso(salida(CODIGO_BUENO))
    monkeypatch.setattr(q, "llamar_json", modelo)
    A.generar_pruebas(None, "gemini", "HISTORIA-X", CASOS, "CONTRATO-Y")
    pedido = modelo.pedidos[0]
    assert "HISTORIA-X" in pedido["contenido"] and "CONTRATO-Y" in pedido["contenido"] and "Transferencia exitosa" in pedido["contenido"]
    assert pedido["esquema"] is A.ESQUEMA_PRUEBAS and "No inventes endpoints" in pedido["sistema"]


def test_limpia_el_markdown_de_la_respuesta(monkeypatch):
    monkeypatch.setattr(q, "llamar_json", ModeloFalso(salida(f"```python\n{CODIGO_BUENO}```")))
    assert A.generar_pruebas(None, "gemini", "h", CASOS, "{}")["codigo"].startswith("def test_cp_001_x")


def test_si_el_codigo_es_peligroso_pide_una_correccion_con_los_problemas(monkeypatch):
    modelo = ModeloFalso(salida("import os\ndef test_a(api): os.system('x')"), salida(CODIGO_BUENO), )
    monkeypatch.setattr(q, "llamar_json", modelo)
    r = A.generar_pruebas(None, "gemini", "h", CASOS, "{}")
    assert r["intentos"] == 2 and r["_uso_tokens"]["salida"] == 1000
    assert "Corrección necesaria" in modelo.pedidos[1]["contenido"] and "Import no permitido: os" in modelo.pedidos[1]["contenido"]
    assert "Corrección necesaria" not in modelo.pedidos[0]["contenido"]


def test_si_sigue_siendo_peligroso_tras_la_correccion_se_rechaza(monkeypatch):
    monkeypatch.setattr(q, "llamar_json", ModeloFalso(salida("import os"), salida("import os")))
    with pytest.raises(A.PruebasRechazadas, match="2 intentos"):
        A.generar_pruebas(None, "gemini", "h", CASOS, "{}")


# ----------------------------------------------------------------------------- informe
def test_el_informe_resume_los_errores_detectados_y_los_no_detectados(evaluaciones):
    completo = A.generar_informe(evaluaciones["ref_completa"], {"fecha": "hoy", "historia": "h", "casos": 16})
    assert "Errores sembrados detectados: 5 de 5" in completo and "**NO**" not in completo and "Límites de esta medición" in completo
    debil = A.generar_informe(evaluaciones["ref_debil"], {"fecha": "hoy"})
    assert "0 de 5" in debil and debil.count("**NO**") == 5


def test_el_informe_lista_las_pruebas_invalidas_y_no_las_cuenta(evaluaciones):
    informe = A.generar_informe(evaluaciones["ref_media_con_invalida"], {"fecha": "hoy"})
    assert "Pruebas inválidas" in informe and "test_cp_004_monto_cero_esperando_400" in informe and "2 de 5" in informe


DEFECTOS = {"defectos": [{"titulo": "Monto negativo aceptado", "severidad": "critica", "resumen": "Resumen.", "pasos_para_reproducir": ["POST con monto -100"],
                          "esperado": "422", "obtenido": "201", "causa_probable": "Probablemente falta validar el signo", "impacto": "Fuga de dinero",
                          "sugerencia": "Rechazar montos menores a 1.00", "pruebas_relacionadas": ["test_cp_006_monto_negativo"]}]}


def test_el_informe_incluye_los_defectos_redactados_por_el_modelo_marcando_la_causa_como_hipotesis(evaluaciones):
    informe = A.generar_informe(evaluaciones["ref_completa"], {"fecha": "hoy"}, DEFECTOS)
    assert "Monto negativo aceptado (critica)" in informe and "Causa probable (hipótesis)" in informe and "sin ver el código del sistema" in informe
    assert "1. POST con monto -100" in informe


def test_redactar_defectos_entrega_al_modelo_la_evidencia_y_el_codigo_de_la_prueba(monkeypatch, evaluaciones):
    modelo = ModeloFalso(DEFECTOS)
    monkeypatch.setattr(q, "llamar_json", modelo)
    fallas = evaluaciones["ref_completa"]["fallas_build_completa"]
    r = A.redactar_defectos(None, "gemini", fallas, A.armar_archivo(referencia("ref_completa")), "CONTRATO-Z")
    contenido = modelo.pedidos[0]["contenido"]
    assert r == DEFECTOS and "CONTRATO-Z" in contenido and "def test_cp_006_monto_negativo" in contenido and "HIPÓTESIS" in modelo.pedidos[0]["sistema"]
    assert modelo.pedidos[0]["esquema"] is A.ESQUEMA_DEFECTOS


# ----------------------------------------------------------------------------- línea de comandos de extremo a extremo
@pytest.fixture
def entorno(monkeypatch, tmp_path):
    monkeypatch.setattr(A, "SALIDA_DIR", tmp_path / "salida")
    monkeypatch.setattr(q, "crear_cliente", lambda p: (object(), (Exception,)))
    return tmp_path


def correr(monkeypatch, *argumentos):
    monkeypatch.setattr("sys.argv", ["agente_pruebas.py", *argumentos])
    return A.main()


def test_flujo_completo_genera_evalua_y_redacta_el_informe(monkeypatch, entorno, capsys):
    modelo = ModeloFalso(salida(referencia("ref_completa"), ["Todo automatizable"]), DEFECTOS)
    monkeypatch.setattr(q, "llamar_json", modelo)
    assert correr(monkeypatch, "--informe-ia") == 0
    carpeta = next((entorno / "salida").iterdir())
    assert {p.name for p in carpeta.iterdir()} == {"pruebas_generadas.py", "generacion.json", "evaluacion.json", "informe.md"}
    informe = (carpeta / "informe.md").read_text(encoding="utf-8")
    assert "5 de 5" in informe and "Monto negativo aceptado" in informe and "Todo automatizable" in informe
    assert "Errores sembrados detectados: 5 de 5" in capsys.readouterr().out
    assert len(modelo.pedidos) == 2 and modelo.pedidos[0]["esquema"] is A.ESQUEMA_PRUEBAS and modelo.pedidos[1]["esquema"] is A.ESQUEMA_DEFECTOS
    assert json.loads((carpeta / "evaluacion.json").read_text(encoding="utf-8"))["resumen"]["errores_detectados"] == 5


def test_evaluar_un_archivo_existente_no_necesita_clave_ni_api(monkeypatch, entorno, tmp_path):
    for variable in q.CLAVES.values():
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setattr(q, "llamar_json", lambda *a, **k: pytest.fail("no debe llamar a la API"))
    archivo = tmp_path / "mis_pruebas.py"
    archivo.write_text(A.armar_archivo(referencia("ref_debil")), encoding="utf-8")
    assert correr(monkeypatch, "--pruebas", str(archivo)) == 0
    assert "0 de 5" in next((entorno / "salida").iterdir()).joinpath("informe.md").read_text(encoding="utf-8")


def test_sin_clave_y_sin_archivo_avisa_y_no_hace_nada(monkeypatch, entorno, capsys):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert correr(monkeypatch) == 1
    assert "Falta la variable de entorno GEMINI_API_KEY" in capsys.readouterr().out and not (entorno / "salida").exists()


def test_si_se_agota_la_cuota_diaria_lo_dice_y_no_deja_resultados(monkeypatch, entorno, capsys):
    monkeypatch.setattr(q, "llamar_json", ModeloFalso(q.CuotaDiariaAgotada("Se agotó la cuota diaria; se restablece en 13h")))
    assert correr(monkeypatch) == 1
    assert "CUOTA DIARIA AGOTADA" in capsys.readouterr().out and not (entorno / "salida").exists()


def test_si_el_modelo_escribe_codigo_peligroso_no_se_ejecuta_nada(monkeypatch, entorno, capsys):
    monkeypatch.setattr(q, "llamar_json", ModeloFalso(salida("import os"), salida("import os")))
    assert correr(monkeypatch) == 1
    assert "RECHAZADO" in capsys.readouterr().out and not (entorno / "salida").exists()


# ----------------------------------------------------------------------------- llamadas genéricas al modelo
class BloqueHerramienta:
    type = "tool_use"

    def __init__(self, nombre, entrada):
        self.name, self.input = nombre, entrada


class RespuestaClaude:
    def __init__(self, contenido, parada="tool_use"):
        self.content, self.stop_reason = contenido, parada
        self.usage = type("U", (), {"input_tokens": 11, "output_tokens": 22})()


def cliente_claude(respuesta):
    llamadas = []

    class Mensajes:
        def create(self, **kwargs):
            llamadas.append(kwargs)
            return respuesta

    cliente = type("C", (), {})()
    cliente.messages = Mensajes()
    cliente.llamadas = llamadas
    return cliente


def test_claude_json_fuerza_la_herramienta_y_devuelve_el_resultado_con_tokens():
    cliente = cliente_claude(RespuestaClaude([BloqueHerramienta("registrar_resultado", {"codigo": "x"})]))
    r = q.claude_json(cliente, "sistema", "contenido", {"type": "object"})
    assert r == {"codigo": "x", "_uso_tokens": {"entrada": 11, "salida": 22}}
    pedido = cliente.llamadas[0]
    assert pedido["tool_choice"] == {"type": "tool", "name": "registrar_resultado"} and pedido["system"] == "sistema"


def test_claude_json_avisa_si_la_respuesta_se_corta_o_no_trae_la_herramienta():
    with pytest.raises(RuntimeError, match="se cortó"):
        q.claude_json(cliente_claude(RespuestaClaude([], "max_tokens")), "s", "c", {})
    with pytest.raises(RuntimeError, match="formato esperado"):
        q.claude_json(cliente_claude(RespuestaClaude([BloqueHerramienta("otra", {})])), "s", "c", {})


def test_llamar_json_elige_el_proveedor(monkeypatch):
    monkeypatch.setattr(q, "gemini_json", lambda *a, **k: {"via": "gemini"})
    monkeypatch.setattr(q, "claude_json", lambda *a, **k: {"via": "claude"})
    assert q.llamar_json(None, "gemini", "s", "c", {})["via"] == "gemini"
    assert q.llamar_json(None, "claude", "s", "c", {})["via"] == "claude"


def test_se_anade_el_parametro_api_cuando_el_modelo_lo_olvida():
    """Caso real: Gemini escribió `def test_x():` usando `api`, y la prueba fallaba aunque su lógica fuera correcta."""
    codigo = (
        "def test_cp_001_a():\n    r = api.get('/x')\n    assert r.status_code == 200\n\n"
        "def test_cp_002_b(api):\n    api.get('/y')\n\n"
        "def test_cp_003_c():\n    assert 1 == 1\n"
    )
    resultado = A.declarar_fixture_api(codigo)
    assert "def test_cp_001_a(api):" in resultado
    assert "def test_cp_002_b(api):" in resultado and "(api, api)" not in resultado
    assert "def test_cp_003_c():" in resultado          # no usa api: se deja igual
    assert A.armar_archivo(codigo).count("def test_cp_001_a(api):") == 1
