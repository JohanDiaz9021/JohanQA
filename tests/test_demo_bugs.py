"""La API de transferencias del banco de pruebas: la versión correcta cumple el contrato y cada error sembrado es real y aislado."""

import json

import pytest
from conftest import RAIZ

from demo_bugs.app import CATALOGO_ERRORES, crear_app
from demo_bugs.cliente import Api, Respuesta

ANA = {"Authorization": "Bearer token-ana"}
BETO = {"Authorization": "Bearer token-beto"}


def api(*errores) -> Api:
    return Api(crear_app(set(errores)).test_client())


def transferir(a, origen, destino, monto, headers=ANA):
    return a.post("/api/transferencias", json={"cuenta_origen": origen, "cuenta_destino": destino, "monto": monto}, headers=headers)


def saldo(a, cuenta, headers):
    return a.get(f"/api/cuentas/{cuenta}", headers=headers).json()["saldo"]


# ----------------------------------------------------------------------------- la versión correcta
def test_una_transferencia_valida_mueve_el_dinero():
    a = api()
    r = transferir(a, "ACC-001", "ACC-002", 100)
    assert r.status_code == 201 and r.json()["saldo_origen"] == 900 and r.json()["saldo_destino"] == 150
    assert saldo(a, "ACC-001", ANA) == 900 and saldo(a, "ACC-002", ANA) == 150


@pytest.mark.parametrize("monto, esperado", [(1.00, 201), (0.99, 422), (0, 422), (-5, 422), ("10", 400), (None, 400), (True, 400)])
def test_validacion_del_monto(monto, esperado):
    assert transferir(api(), "ACC-001", "ACC-002", monto).status_code == esperado


@pytest.mark.parametrize("monto, esperado", [(50, 201), (50.01, 422)])
def test_el_saldo_exacto_es_valido_y_uno_mas_no(monto, esperado):
    assert transferir(api(), "ACC-002", "ACC-001", monto).status_code == esperado


def test_el_limite_diario_es_acumulado_y_exacto():
    a = api()
    assert transferir(a, "ACC-003", "ACC-001", 3000, BETO).status_code == 201
    assert transferir(a, "ACC-003", "ACC-001", 2000, BETO).status_code == 201       # llega justo a 5000
    assert transferir(a, "ACC-003", "ACC-001", 1, BETO).status_code == 422          # un peso más no


def test_autenticacion_y_pertenencia():
    a = api()
    assert a.post("/api/transferencias", json={}).status_code == 401
    assert a.post("/api/transferencias", json={}, headers={"Authorization": "Bearer falso"}).status_code == 401
    assert transferir(a, "ACC-003", "ACC-001", 10, ANA).status_code == 403
    assert a.get("/api/cuentas/ACC-003", headers=ANA).status_code == 403


def test_un_cuerpo_que_no_es_json_se_rechaza_con_400():
    flask_cliente = crear_app().test_client()
    assert flask_cliente.post("/api/transferencias", data="no es json", headers=ANA).status_code == 400
    assert flask_cliente.post("/api/transferencias", json=[1, 2], headers=ANA).status_code == 400   # JSON pero no un objeto


def test_cuentas_inexistentes_y_cuerpo_invalido():
    a = api()
    assert transferir(a, "ACC-999", "ACC-001", 10).status_code == 404
    assert transferir(a, "ACC-001", "ACC-999", 10).status_code == 404
    assert a.get("/api/cuentas/ACC-999", headers=ANA).status_code == 404
    assert a.post("/api/transferencias", json={"cuenta_origen": "ACC-001"}, headers=ANA).status_code == 400


def test_cada_llamada_a_crear_app_empieza_limpia():
    a, b = api(), api()
    transferir(a, "ACC-001", "ACC-002", 500)
    assert saldo(b, "ACC-001", ANA) == 1000


# ----------------------------------------------------------------------------- los errores sembrados
def test_el_catalogo_tiene_cinco_errores_completos():
    assert list(CATALOGO_ERRORES) == ["B1", "B2", "B3", "B4", "B5"]
    for datos in CATALOGO_ERRORES.values():
        assert {"titulo", "severidad", "endpoint"} <= set(datos) and datos["severidad"] in ("critica", "alta", "media", "baja")


def test_un_error_desconocido_se_rechaza():
    with pytest.raises(ValueError, match="B9"):
        crear_app({"B9"})


def test_B1_rechaza_el_minimo_exacto():
    assert transferir(api("B1"), "ACC-001", "ACC-002", 1.00).status_code == 422
    assert transferir(api("B1"), "ACC-001", "ACC-002", 1.01).status_code == 201


def test_B2_deja_superar_el_limite_diario_acumulado():
    a = api("B2")
    assert transferir(a, "ACC-003", "ACC-001", 3000, BETO).status_code == 201
    assert transferir(a, "ACC-003", "ACC-001", 3000, BETO).status_code == 201       # 6000 acumulado: debería rechazarse
    assert transferir(a, "ACC-003", "ACC-001", 5000.01, BETO).status_code == 422    # el límite por operación sí se aplica


def test_B3_permite_usar_la_cuenta_de_otro_usuario():
    a = api("B3")
    assert transferir(a, "ACC-003", "ACC-001", 100, ANA).status_code == 201
    assert saldo(a, "ACC-003", BETO) == 7900                                        # le quitaron dinero a beto


def test_B4_rechaza_transferir_todo_el_saldo():
    assert transferir(api("B4"), "ACC-002", "ACC-001", 50).status_code == 422
    assert transferir(api("B4"), "ACC-002", "ACC-001", 49.99).status_code == 201


def test_B5_acepta_montos_negativos_e_invierte_la_transferencia():
    a = api("B5")
    r = transferir(a, "ACC-001", "ACC-004", -100)
    assert r.status_code == 201 and saldo(a, "ACC-001", ANA) == 1100                # origen ganó dinero
    assert transferir(a, "ACC-001", "ACC-002", 0).status_code == 422                # cero sigue rechazado


@pytest.mark.parametrize("error", list(CATALOGO_ERRORES))
def test_cada_error_no_cambia_el_resto_del_comportamiento(error):
    """Un error sembrado no debe romper el camino feliz ni la autenticación: es un defecto localizado."""
    a = api(error)
    assert transferir(a, "ACC-001", "ACC-002", 100).status_code == 201
    assert a.post("/api/transferencias", json={}).status_code == 401


# ----------------------------------------------------------------------------- cliente y contrato
def test_el_cliente_expone_estado_texto_y_json():
    r = api().get("/api/cuentas/ACC-001", headers=ANA)
    assert r.status_code == 200 and "ACC-001" in r.text and r.json()["id"] == "ACC-001"


def test_pedir_json_de_una_respuesta_sin_json_da_un_error_claro():
    respuesta_html = Respuesta(crear_app().test_client().get("/ruta-que-no-existe"))      # Flask responde con HTML
    assert respuesta_html.status_code == 404
    with pytest.raises(ValueError, match="JSON"):
        respuesta_html.json()


def test_el_contrato_openapi_es_valido_y_cubre_los_endpoints_de_la_api():
    spec = json.loads((RAIZ / "demo_bugs" / "openapi.json").read_text(encoding="utf-8"))
    assert set(spec["paths"]) == {"/api/transferencias", "/api/cuentas/{cuenta_id}"}
    assert {"201", "400", "401", "403", "404", "422"} <= set(spec["paths"]["/api/transferencias"]["post"]["responses"])
    datos = spec["x-datos-de-prueba"]
    assert set(datos["cuentas_precargadas"]) == {"ACC-001", "ACC-002", "ACC-003", "ACC-004"}
