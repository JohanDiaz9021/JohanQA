"""Casos genéricos generados con código (sin IA)."""

import pytest

import plantillas as P


def campo(nombre="correo", tipo="email", capa="web", obligatorio=True, explicito=True, contexto="login"):
    return {"nombre": nombre, "tipo": tipo, "capa": capa, "obligatorio": obligatorio, "explicito": explicito, "contexto": contexto}


def test_los_ids_son_unicos_y_consecutivos():
    casos = P.expandir_campos([campo("correo", "email"), campo("edad", "numero", "api")], "ambas")
    ids = [c["id"] for c in casos]
    assert ids == [f"CG-{i:03d}" for i in range(1, len(casos) + 1)]


def test_un_campo_deducido_no_genera_casos():
    """Lección de la historia ambigua: no se generan casos sobre campos que la historia no menciona."""
    assert P.expandir_campos([campo(explicito=False)], "api") == []


@pytest.mark.parametrize("a, b", [("Fecha de Inicio", "fecha_inicio"), ("Tipo de Reporte", "tipo_reporte"), ("Contraseña", "contrasena")])
def test_el_mismo_campo_declarado_dos_veces_cuenta_una_vez(a, b):
    solo_uno = P.expandir_campos([campo(a, "texto")], "api")
    ambos = P.expandir_campos([campo(a, "texto"), campo(b, "texto", "api")], "api")
    assert len(ambos) == len(solo_uno)


def test_la_usabilidad_web_solo_aplica_a_historias_web():
    web = P.expandir_campos([], "web")
    assert [c["tipo"] for c in web].count("usabilidad") + [c["tipo"] for c in web].count("concurrencia") == len(P.PLANTILLAS_WEB)
    assert len(web) == len(P.PLANTILLAS_WEB)
    assert len(P.expandir_campos([], "ambas")) == len(P.PLANTILLAS_WEB)
    assert P.expandir_campos([], "api") == []


def test_un_campo_opcional_no_genera_el_caso_de_campo_vacio():
    obligatorio = {c["titulo"] for c in P.expandir_campos([campo("nombre", "texto", obligatorio=True)], "api")}
    opcional = {c["titulo"] for c in P.expandir_campos([campo("nombre", "texto", obligatorio=False)], "api")}
    assert "Nombre: vacío" in obligatorio and "Nombre: vacío" not in opcional


@pytest.mark.parametrize("tipo, esperado", [
    ("texto", {"xss", "sqli", "muy_largo"}), ("email", {"email_formato", "xss"}),
    ("numero", {"num_cero", "num_negativo", "num_enorme"}), ("fecha", {"fecha_inexistente", "fecha_bisiesto"}),
    ("password", {"pwd_visible"}),
])
def test_cada_tipo_de_campo_recibe_sus_plantillas(tipo, esperado):
    aplicables = {p[0] for p in P.PLANTILLAS if tipo in p[6]}
    assert esperado <= aplicables


def test_todas_las_plantillas_tienen_complejidad_y_tiempo_valido():
    claves = [p[0] for p in P.PLANTILLAS] + [p[0] for p in P.PLANTILLAS_WEB]
    assert not [k for k in claves if k not in P.COMPLEJIDAD]
    assert set(P.COMPLEJIDAD.values()) <= set(P.TIEMPO_POR_COMPLEJIDAD)


def test_los_tiempos_siguen_la_escala_acordada():
    assert P.TIEMPO_POR_COMPLEJIDAD == {"facil": 15, "media": 30, "compleja": 60}
    for caso in P.expandir_campos([campo("clave", "password"), campo("precio", "numero", "api")], "ambas"):
        assert caso["tiempo_estimado_min"] == P.TIEMPO_POR_COMPLEJIDAD[caso["complejidad"]]


def test_los_resultados_esperados_no_inventan_requisitos():
    """Las plantillas fijan solo lo que es siempre cierto o mandan a revisar la especificación."""
    for caso in P.expandir_campos([campo("cantidad", "numero", "api")], "api"):
        assert caso["criterio_relacionado"] == "Ninguno (plantilla estándar)"
        assert caso["origen"] == "plantilla"
        assert caso["resultado_esperado"].strip() and "{" not in caso["resultado_esperado"]  # sin marcadores sin reemplazar


def test_los_pasos_de_api_y_de_web_son_distintos():
    api = P.expandir_campos([campo("precio", "numero", "api", contexto="POST /productos")], "api")[0]
    web = P.expandir_campos([campo("precio", "numero", "web", contexto="Formulario")], "web")[0]
    assert "petición" in " ".join(api["pasos"]).lower()
    assert "formulario" in " ".join(web["pasos"]).lower()
