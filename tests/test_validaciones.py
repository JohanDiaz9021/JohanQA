"""validar(), regla de datos inventados, texto dañado y utilidades de tiempo (todo código, sin IA)."""

import pytest
from conftest import hacer_caso

import qa_agent as q


def con(*casos):
    return {"casos": list(casos)}


# ----------------------------------------------------------------------------- validar()
def test_un_resultado_sano_no_da_avisos(resultado_basico):
    assert q.validar(resultado_basico) == []


def test_avisa_si_no_hay_casos():
    assert any("ningún caso" in a for a in q.validar({"casos": []}))


def test_avisa_de_ids_repetidos():
    assert any("repetidos" in a for a in q.validar(con(hacer_caso("CP-001"), hacer_caso("CP-001", "negativo"))))


@pytest.mark.parametrize("falta", ["happy_path", "negativo"])
def test_avisa_si_falta_un_tipo_esencial(falta):
    tipos = [t for t in ("happy_path", "negativo") if t != falta]
    avisos = q.validar(con(*[hacer_caso(f"CP-00{i}", t) for i, t in enumerate(tipos, 1)]))
    assert any(falta in a for a in avisos)


def test_avisa_de_resultados_esperados_vagos():
    avisos = q.validar(con(hacer_caso("CP-001", resultado_esperado="Funciona correctamente"), hacer_caso("CP-002", "negativo")))
    assert any("poco verificable" in a for a in avisos)


def test_avisa_de_casos_sin_pasos():
    avisos = q.validar(con(hacer_caso("CP-001", pasos=[]), hacer_caso("CP-002", "negativo")))
    assert any("no tiene pasos" in a for a in avisos)


def test_avisa_de_una_complejidad_inventada():
    avisos = q.validar(con(hacer_caso("CP-001", complejidad="imposible"), hacer_caso("CP-002", "negativo")))
    assert any("complejidad" in a for a in avisos)


def test_un_resultado_antiguo_sin_complejidad_no_da_aviso():
    caso = hacer_caso("CP-001")
    del caso["complejidad"], caso["tiempo_estimado_min"]
    assert not any("complejidad" in a for a in q.validar(con(caso, hacer_caso("CP-002", "negativo"))))


# ----------------------------------------------------------------------------- datos inventados
HISTORIA = "La contraseña tiene mínimo 8 caracteres. Bloqueo de 15 minutos. Archivos de máximo 2 MB. POST /api/productos crea un producto."


def avisos_de(esperado="", datos="", titulo="t", origen="ia"):
    return q.datos_inventados(con(hacer_caso(titulo=titulo, datos_prueba=datos, resultado_esperado=esperado, origen=origen)), HISTORIA)


@pytest.mark.parametrize("esperado", [
    "La API responde en 5 segundos", "Se descarga reporte_ventas.csv", "Llama a /api/inventado", "El archivo pesa 50 MB",
])
def test_detecta_datos_que_la_historia_no_menciona(esperado):
    assert len(avisos_de(esperado)) == 1


@pytest.mark.parametrize("esperado", [
    "Rechaza 7 caracteres", "Acepta 9 caracteres", "Espera 14 minutos", "El archivo de 2.1 MB se rechaza",
    "Llama a POST /api/productos", "Responde 15 minutos después",
])
def test_no_marca_valores_limite_ni_lo_que_si_esta_en_la_historia(esperado):
    assert avisos_de(esperado) == []


def test_los_datos_de_prueba_del_qa_no_se_consideran_requisitos():
    """foto_grande.jpg o 1.5 MB como dato de entrada no son un requisito inventado."""
    assert avisos_de(datos="subir foto_grande.jpg de 1.5 MB y 500 KB") == []


def test_no_toma_las_etiquetas_html_por_rutas():
    assert avisos_de(esperado="Se muestra </h1> sin escapar") == []


def test_los_casos_de_plantilla_se_ignoran():
    assert avisos_de(esperado="Se descarga reporte.csv en 99 segundos", origen="plantilla") == []


# ----------------------------------------------------------------------------- texto dañado
def test_detecta_tildes_convertidas_en_saltos_de_linea():
    sano = {"resumen": "Registro de sesión", "ambiguedades": [{"pregunta": "¿Qué pasa?"}], "casos": [{"titulo": "Inicio de sesión"}]}
    danado = {"resumen": "Registro de sesi\nn", "ambiguedades": [], "casos": []}
    assert not q.texto_corrupto(sano) and q.texto_corrupto(danado)


def test_validar_avisa_cuando_el_texto_sigue_danado(resultado_basico):
    resultado_basico["_texto_corrupto"] = True
    assert any("dañado" in a for a in q.validar(resultado_basico))


# ----------------------------------------------------------------------------- tiempo y complejidad
@pytest.mark.parametrize("minutos, texto", [(0, "0 min"), (45, "45 min"), (60, "1 h"), (90, "1 h 30 min"), (450, "7 h 30 min")])
def test_minutos_a_texto(minutos, texto):
    assert q.minutos_a_texto(minutos) == texto


def test_el_tiempo_total_suma_los_casos_y_tolera_los_que_no_lo_tienen():
    assert q.tiempo_total([{"tiempo_estimado_min": 15}, {"tiempo_estimado_min": 30}, {}, {"tiempo_estimado_min": None}]) == 45


def test_la_ia_clasifica_y_el_codigo_asigna_los_minutos():
    resultado = {"capa": "api", "campos": [], "casos": [
        {"id": "A", "complejidad": "facil"}, {"id": "B", "complejidad": "media"}, {"id": "C", "complejidad": "compleja"}, {"id": "D", "complejidad": "rara"}]}
    casos = q.combinar_casos(resultado, "completo")["casos"]
    assert [c.get("tiempo_estimado_min") for c in casos] == [18, 38, 60, None]
    assert [(c.get("tiempo_min"), c.get("tiempo_max")) for c in casos] == [(15, 20), (35, 40), (60, 60), (None, None)]


def test_el_rango_total_suma_minimos_y_maximos_y_el_total_usa_el_punto_medio():
    casos = [{"origen": "ia", "complejidad": "facil"}, {"origen": "ia", "complejidad": "media"}, {"origen": "plantilla", "complejidad": "facil"}]
    assert q.rango_total(casos) == (55, 70) and q.tiempo_total(casos) == 63        # (15+35+5, 20+40+10); punto medio redondeado hacia arriba


def test_un_resultado_antiguo_con_un_solo_numero_cuenta_como_rango_de_un_valor():
    assert q.rango_de_caso({"tiempo_estimado_min": 30}) == (30, 30) and q.rango_de_caso({}) == (0, 0)
    assert q.rango_total([{"tiempo_estimado_min": 30}, {"tiempo_estimado_min": 15}]) == (45, 45)


def test_la_escala_vigente_manda_sobre_los_minutos_guardados_en_un_resultado_viejo():
    """Los resultados de la demo se guardaron con la escala anterior: al mostrarlos se recalculan con la actual."""
    caso = {"origen": "ia", "complejidad": "facil", "tiempo_estimado_min": 15}
    assert q.rango_de_caso(caso) == (15, 20) and q.tiempo_total([caso]) == 18


@pytest.mark.parametrize("rango, texto", [((0, 0), "0 min"), ((45, 45), "45 min"), ((60, 90), "1 h – 1 h 30 min"), ((375, 540), "6 h 15 min – 9 h")])
def test_rango_a_texto(rango, texto):
    assert q.rango_a_texto(rango) == texto


def test_la_descripcion_de_la_escala_la_marca_como_provisional():
    texto = q.descripcion_de_escala()
    assert "fácil 15–20 min" in texto and "media 35–40 min" in texto and "compleja 60 min" in texto
    assert "casos de plantilla" in texto and "PROVISIONAL" in texto


def test_asignar_tiempos_recalcula_los_tres_valores_y_deja_igual_lo_que_no_tiene_complejidad():
    casos = q.asignar_tiempos([{"origen": "ia", "complejidad": "media"}, {"origen": "ia", "titulo": "sin complejidad"}])
    assert (casos[0]["tiempo_min"], casos[0]["tiempo_max"], casos[0]["tiempo_estimado_min"]) == (35, 40, 38)
    assert "tiempo_min" not in casos[1]


def test_el_modo_completo_no_agrega_plantillas_y_el_hibrido_si():
    base = {"capa": "web", "campos": [{"nombre": "correo", "tipo": "email", "capa": "web", "obligatorio": True,
                                       "explicito": True, "contexto": "login"}], "casos": [hacer_caso()]}
    completo = q.combinar_casos(dict(base, casos=[hacer_caso()]), "completo")["casos"]
    hibrido = q.combinar_casos(dict(base, casos=[hacer_caso()]), "hibrido")["casos"]
    assert len(completo) == 1 and len(hibrido) > 1
    assert {c["origen"] for c in hibrido} == {"ia", "plantilla"}


def test_el_esquema_hibrido_agrega_los_campos_y_el_completo_no():
    assert "campos" in q.herramienta("hibrido")["input_schema"]["properties"]
    assert "campos" not in q.herramienta("completo")["input_schema"]["properties"]
    props = q.herramienta("completo")["input_schema"]["properties"]["casos"]["items"]["properties"]
    assert props["complejidad"]["enum"] == ["facil", "media", "compleja"]
