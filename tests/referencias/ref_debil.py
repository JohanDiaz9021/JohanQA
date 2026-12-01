def test_cp_001_transferencia_exitosa(api):
    """CP-001: camino feliz."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": 100}, headers=AUTH_ANA)
    assert r.status_code == 201


def test_cp_002_sin_autenticacion(api):
    """CP-002: sin token se responde 401."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": 10})
    assert r.status_code == 401


def test_cp_003_monto_muy_bajo(api):
    """CP-003: 0.50 es rechazado."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": 0.5}, headers=AUTH_ANA)
    assert r.status_code == 422


def test_cp_004_saldo_muy_insuficiente(api):
    """CP-004: transferir mucho más que el saldo es rechazado."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-002", "cuenta_destino": "ACC-001", "monto": 900}, headers=AUTH_ANA)
    assert r.status_code == 422
