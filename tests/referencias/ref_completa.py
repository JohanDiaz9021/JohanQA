def test_cp_001_transferencia_exitosa(api):
    """CP-001: una transferencia válida descuenta del origen y suma al destino."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": 100}, headers=AUTH_ANA)
    assert r.status_code == 201, f"esperaba 201 y recibí {r.status_code}: {r.text}"
    assert r.json()["saldo_origen"] == 900 and r.json()["saldo_destino"] == 150
    assert api.get("/api/cuentas/ACC-001", headers=AUTH_ANA).json()["saldo"] == 900
    assert api.get("/api/cuentas/ACC-002", headers=AUTH_ANA).json()["saldo"] == 150


def test_cp_002_sin_autenticacion(api):
    """CP-002: sin token se responde 401."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": 10})
    assert r.status_code == 401, f"esperaba 401 y recibí {r.status_code}"


def test_cp_003_monto_minimo_exacto(api):
    """CP-003: el monto mínimo exacto (1.00) es válido."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": 1.00}, headers=AUTH_ANA)
    assert r.status_code == 201, f"esperaba 201 para el mínimo exacto y recibí {r.status_code}: {r.text}"


def test_cp_004_monto_bajo_el_minimo(api):
    """CP-004: 0.99 está por debajo del mínimo."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": 0.99}, headers=AUTH_ANA)
    assert r.status_code == 422, f"esperaba 422 y recibí {r.status_code}: {r.text}"


def test_cp_005_monto_cero(api):
    """CP-005: monto cero es rechazado."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": 0}, headers=AUTH_ANA)
    assert r.status_code == 422, f"esperaba 422 y recibí {r.status_code}: {r.text}"


def test_cp_006_monto_negativo(api):
    """CP-006: un monto negativo es rechazado y no mueve dinero."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": -50}, headers=AUTH_ANA)
    assert r.status_code == 422, f"esperaba 422 y recibí {r.status_code}: {r.text}"
    assert api.get("/api/cuentas/ACC-001", headers=AUTH_ANA).json()["saldo"] == 1000


def test_cp_007_saldo_insuficiente(api):
    """CP-007: transferir más que el saldo es rechazado."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-002", "cuenta_destino": "ACC-001", "monto": 50.01}, headers=AUTH_ANA)
    assert r.status_code == 422, f"esperaba 422 y recibí {r.status_code}: {r.text}"


def test_cp_008_transferir_todo_el_saldo(api):
    """CP-008: transferir exactamente el saldo disponible es válido."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-002", "cuenta_destino": "ACC-001", "monto": 50}, headers=AUTH_ANA)
    assert r.status_code == 201, f"esperaba 201 y recibí {r.status_code}: {r.text}"
    assert r.json()["saldo_origen"] == 0


def test_cp_009_limite_diario_acumulado(api):
    """CP-009: el límite diario es acumulado: 3000 + 3000 supera 5000."""
    primera = api.post("/api/transferencias", json={"cuenta_origen": "ACC-003", "cuenta_destino": "ACC-001", "monto": 3000}, headers=AUTH_BETO)
    assert primera.status_code == 201, f"la primera debía pasar y recibí {primera.status_code}: {primera.text}"
    segunda = api.post("/api/transferencias", json={"cuenta_origen": "ACC-003", "cuenta_destino": "ACC-001", "monto": 3000}, headers=AUTH_BETO)
    assert segunda.status_code == 422, f"esperaba 422 por límite diario y recibí {segunda.status_code}: {segunda.text}"


def test_cp_010_limite_diario_exacto(api):
    """CP-010: llegar exactamente a 5000 es válido, pero un peso más no."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-003", "cuenta_destino": "ACC-001", "monto": 5000}, headers=AUTH_BETO)
    assert r.status_code == 201, f"esperaba 201 y recibí {r.status_code}: {r.text}"
    extra = api.post("/api/transferencias", json={"cuenta_origen": "ACC-003", "cuenta_destino": "ACC-001", "monto": 1}, headers=AUTH_BETO)
    assert extra.status_code == 422, f"esperaba 422 y recibí {extra.status_code}: {extra.text}"


def test_cp_011_cuenta_de_origen_ajena(api):
    """CP-011: no se puede transferir desde una cuenta de otro usuario."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-003", "cuenta_destino": "ACC-001", "monto": 100}, headers=AUTH_ANA)
    assert r.status_code == 403, f"esperaba 403 y recibí {r.status_code}: {r.text}"
    assert api.get("/api/cuentas/ACC-003", headers=AUTH_BETO).json()["saldo"] == 8000


def test_cp_012_destino_inexistente(api):
    """CP-012: una cuenta de destino que no existe devuelve 404."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-999", "monto": 10}, headers=AUTH_ANA)
    assert r.status_code == 404, f"esperaba 404 y recibí {r.status_code}: {r.text}"


def test_cp_013_origen_inexistente(api):
    """CP-013: una cuenta de origen que no existe devuelve 404."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-999", "cuenta_destino": "ACC-001", "monto": 10}, headers=AUTH_ANA)
    assert r.status_code == 404, f"esperaba 404 y recibí {r.status_code}: {r.text}"


def test_cp_014_falta_el_monto(api):
    """CP-014: sin el campo monto se responde 400."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002"}, headers=AUTH_ANA)
    assert r.status_code == 400, f"esperaba 400 y recibí {r.status_code}: {r.text}"


def test_cp_015_monto_no_numerico(api):
    """CP-015: un monto de texto se responde 400."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": "abc"}, headers=AUTH_ANA)
    assert r.status_code == 400, f"esperaba 400 y recibí {r.status_code}: {r.text}"


def test_cp_016_consultar_cuenta_ajena(api):
    """CP-016: consultar el saldo de una cuenta de otro usuario devuelve 403."""
    assert api.get("/api/cuentas/ACC-003", headers=AUTH_ANA).status_code == 403
