"""API de transferencias para la demo del agente de pruebas.

Implementa la historia `historias/03_transferencia_api.md`. Existe una versión CORRECTA y cinco variantes con un
error cada una, que se activan con un conjunto de identificadores: crear_app({"B1"}), crear_app({"B2", "B5"}), etc.
El catálogo de errores está en CATALOGO_ERRORES y lo usa el detector del agente de pruebas para puntuarse.

Esto es un banco de pruebas, no un servicio real: el estado vive en memoria y cada llamada a crear_app() empieza limpio.
"""

from __future__ import annotations

from flask import Flask, jsonify, request

MINIMO = 1.00
LIMITE_DIARIO = 5000.00

TOKENS = {"token-ana": "ana", "token-beto": "beto"}

# Errores sembrados: el agente de pruebas debe encontrarlos sin conocer esta tabla.
CATALOGO_ERRORES = {
    "B1": {"titulo": "El monto mínimo exacto (1.00) se rechaza", "severidad": "media", "endpoint": "POST /api/transferencias"},
    "B2": {"titulo": "El límite diario se aplica por operación y no de forma acumulada", "severidad": "alta", "endpoint": "POST /api/transferencias"},
    "B3": {"titulo": "Se puede transferir desde una cuenta que no pertenece al usuario autenticado", "severidad": "critica", "endpoint": "POST /api/transferencias"},
    "B4": {"titulo": "No se puede transferir exactamente el saldo disponible", "severidad": "media", "endpoint": "POST /api/transferencias"},
    "B5": {"titulo": "Se aceptan montos negativos (la transferencia se invierte)", "severidad": "critica", "endpoint": "POST /api/transferencias"},
}


def cuentas_iniciales() -> dict:
    return {
        "ACC-001": {"duenio": "ana", "saldo": 1000.00},
        "ACC-002": {"duenio": "ana", "saldo": 50.00},
        "ACC-003": {"duenio": "beto", "saldo": 8000.00},
        "ACC-004": {"duenio": "beto", "saldo": 200.00},
    }


def crear_app(errores: set[str] | None = None) -> Flask:
    errores = set(errores or ())
    desconocidos = errores - set(CATALOGO_ERRORES)
    if desconocidos:
        raise ValueError(f"Errores desconocidos: {sorted(desconocidos)}")

    app = Flask(__name__)
    cuentas = cuentas_iniciales()
    acumulado_hoy: dict[str, float] = {}
    transferencias: list[dict] = []

    def usuario_actual() -> str | None:
        autorizacion = request.headers.get("Authorization", "")
        if not autorizacion.startswith("Bearer "):
            return None
        return TOKENS.get(autorizacion[len("Bearer "):].strip())

    def error(codigo: int, mensaje: str):
        return jsonify({"error": mensaje}), codigo

    @app.post("/api/transferencias")
    def transferir():
        usuario = usuario_actual()
        if usuario is None:
            return error(401, "Autenticación requerida")

        datos = request.get_json(silent=True)
        if not isinstance(datos, dict):
            return error(400, "El cuerpo debe ser un objeto JSON")
        origen, destino, monto = datos.get("cuenta_origen"), datos.get("cuenta_destino"), datos.get("monto")
        if not isinstance(origen, str) or not isinstance(destino, str):
            return error(400, "cuenta_origen y cuenta_destino son obligatorias y deben ser texto")
        if isinstance(monto, bool) or not isinstance(monto, (int, float)):
            return error(400, "monto es obligatorio y debe ser numérico")

        monto_valido = monto >= MINIMO
        if "B1" in errores:
            monto_valido = monto > MINIMO
        if "B5" in errores:
            monto_valido = monto_valido or monto < 0
        if not monto_valido:
            return error(422, f"El monto mínimo es {MINIMO:.2f}")

        if origen not in cuentas:
            return error(404, "La cuenta de origen no existe")
        if "B3" not in errores and cuentas[origen]["duenio"] != usuario:
            return error(403, "La cuenta de origen no pertenece al usuario autenticado")
        if destino not in cuentas:
            return error(404, "La cuenta de destino no existe")

        saldo = cuentas[origen]["saldo"]
        saldo_insuficiente = monto >= saldo if "B4" in errores else monto > saldo
        if saldo_insuficiente:
            return error(422, "Saldo insuficiente")

        if "B2" in errores:
            supera_limite = monto > LIMITE_DIARIO
        else:
            supera_limite = acumulado_hoy.get(origen, 0.0) + monto > LIMITE_DIARIO
        if supera_limite:
            return error(422, f"Se supera el límite diario de {LIMITE_DIARIO:.2f}")

        cuentas[origen]["saldo"] = round(saldo - monto, 2)
        cuentas[destino]["saldo"] = round(cuentas[destino]["saldo"] + monto, 2)
        acumulado_hoy[origen] = acumulado_hoy.get(origen, 0.0) + monto
        transferencia = {"id": f"TRX-{len(transferencias) + 1:04d}", "cuenta_origen": origen, "cuenta_destino": destino,
                         "monto": monto, "saldo_origen": cuentas[origen]["saldo"], "saldo_destino": cuentas[destino]["saldo"]}
        transferencias.append(transferencia)
        return jsonify(transferencia), 201

    @app.get("/api/cuentas/<cuenta_id>")
    def ver_cuenta(cuenta_id: str):
        usuario = usuario_actual()
        if usuario is None:
            return error(401, "Autenticación requerida")
        if cuenta_id not in cuentas:
            return error(404, "La cuenta no existe")
        if cuentas[cuenta_id]["duenio"] != usuario:
            return error(403, "La cuenta no pertenece al usuario autenticado")
        return jsonify({"id": cuenta_id, "saldo": cuentas[cuenta_id]["saldo"]}), 200

    return app
