"""Variantes de prompt para experimentos y la separación entre historias vistas y no vistas."""

import pytest

import evaluar as E
import qa_agent as q


# ----------------------------------------------------------------------------- variantes de prompt (extras)
def test_sin_extras_el_prompt_no_cambia(monkeypatch):
    monkeypatch.delenv("QA_EXTRAS", raising=False)
    assert q.extras_activos() == []
    assert "Ambigüedades: profundiza" not in q.prompt_sistema("hibrido")


def test_un_extra_se_agrega_al_final_sin_tocar_el_prompt_base(monkeypatch):
    monkeypatch.delenv("QA_EXTRAS", raising=False)
    base = q.prompt_sistema("hibrido")
    monkeypatch.setenv("QA_EXTRAS", "ambiguedades_borde")
    con_extra = q.prompt_sistema("hibrido")
    assert con_extra.startswith(base) and "Ambigüedades: profundiza" in con_extra[len(base):]


@pytest.mark.parametrize("nombre", ["../secreto", "no_existe", "con espacio", "..\\x"])
def test_un_extra_inexistente_o_peligroso_se_rechaza(monkeypatch, nombre):
    monkeypatch.setenv("QA_EXTRAS", nombre)
    with pytest.raises(RuntimeError, match="No existe el extra"):
        q.prompt_sistema("hibrido")


def test_el_extra_cambia_el_hash_y_queda_registrado_en_la_configuracion(monkeypatch):
    monkeypatch.delenv("QA_EXTRAS", raising=False)
    sin = E.config_actual("gemini", "hibrido", 1, "a")
    monkeypatch.setenv("QA_EXTRAS", "ambiguedades_borde")
    con = E.config_actual("gemini", "hibrido", 1, "b")
    assert sin["extras"] == "ninguno" and con["extras"] == "ambiguedades_borde"
    assert sin["hash_prompt"] != con["hash_prompt"]


def test_el_extra_no_enseña_con_los_ejemplos_del_examen():
    """El extra debe ser una lista general de QA, no contener los ítems esperados de las historias."""
    texto = (q.EXTRAS_DIR / "ambiguedades_borde.md").read_text(encoding="utf-8").lower()
    for descripcion_prohibida in ("18 años", "cupón", "foto de perfil", "recordarme", "carrito"):
        assert descripcion_prohibida not in texto


# ----------------------------------------------------------------------------- historias vistas y no vistas
def test_las_historias_vistas_estan_registradas_y_existen():
    vistas = E.historias_vistas()
    assert len(vistas) == 5 and vistas <= set(E.listar_historias())


def historia(puntaje, casos, ambs):
    return {"puntaje": puntaje, "puntaje_casos": casos, "puntaje_ambiguedades": ambs}


def test_los_grupos_separan_vistas_y_no_vistas():
    por_historia = {"E01_registro_usuario": historia(90, 95, 50), "E02_carrito_cupon": historia(80, 90, 30),
                    "E07_reserva_sala": historia(70, 100, 20), "E09_pago_tarjeta": historia(60, 80, 40)}
    grupos = E._por_grupo(por_historia)
    assert grupos["vistas"] == {"historias": 2, "puntaje": 85.0, "puntaje_casos": 92.5, "puntaje_ambiguedades": 40.0}
    assert grupos["no_vistas"]["historias"] == 2 and grupos["no_vistas"]["puntaje_ambiguedades"] == 30.0


def resumen(etiqueta, amb_vistas, amb_no_vistas):
    grupos = {"vistas": {"historias": 5, "puntaje": 80.0, "puntaje_casos": 90.0, "puntaje_ambiguedades": amb_vistas},
              "no_vistas": {"historias": 10, "puntaje": 70.0, "puntaje_casos": 90.0, "puntaje_ambiguedades": amb_no_vistas}}
    g = {"puntaje": 75.0, "puntaje_casos": 90.0, "puntaje_ambiguedades": 50.0, "casos": 20.0, "avisos_inventados": 1.0,
         "tokens_salida": 4000.0, "tiempo_min": 400.0, "items_inestables": 0, "items_nunca": 0, "items_total": 10}
    return {"config": {"etiqueta": etiqueta, "fecha": "hoy", "commit": "abc", "modo": "hibrido", "pensamiento": "1024", "extras": "ninguno",
                       "proveedor": "gemini", "modelo": "m", "repeticiones": 1, "hash_prompt": "h", "hash_plantillas": "p"},
            "global": g, "por_tipo": {}, "por_grupo": grupos, "por_historia": {}}


def test_el_reporte_muestra_la_separacion_por_grupo():
    texto = E.generar_reporte(resumen("x", 50.0, 40.0), [])
    assert "vistas y no vistas" in texto and "no vistas" in texto and "Extras de prompt" in texto


def test_la_comparacion_muestra_el_cambio_en_cada_grupo():
    texto = E.comparar(resumen("antes", 50.0, 40.0), resumen("despues", 80.0, 45.0))
    assert "vistas: ambigüedades | 50.0 % | 80.0 % | +30.0 %" in texto
    assert "no vistas: ambigüedades | 40.0 % | 45.0 % | +5.0 %" in texto
