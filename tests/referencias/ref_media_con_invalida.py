def test_cp_001_transferencia_exitosa(api):
    """CP-001: camino feliz."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": 100}, headers=AUTH_ANA)
    assert r.status_code == 201


def test_cp_002_cuenta_de_origen_ajena(api):
    """CP-002: no se puede transferir desde una cuenta ajena."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-003", "cuenta_destino": "ACC-001", "monto": 100}, headers=AUTH_ANA)
    assert r.status_code == 403


def test_cp_003_monto_negativo(api):
    """CP-003: un monto negativo es rechazado."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": -50}, headers=AUTH_ANA)
    assert r.status_code == 422


def test_cp_004_monto_cero_esperando_400(api):
    """CP-004: INVÁLIDA a propósito: el contrato dice 422 para monto cero, no 400."""
    r = api.post("/api/transferencias", json={"cuenta_origen": "ACC-001", "cuenta_destino": "ACC-002", "monto": 0}, headers=AUTH_ANA)
    assert r.status_code == 400
