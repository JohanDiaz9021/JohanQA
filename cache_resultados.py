"""Caché en disco de las respuestas del modelo: no se vuelve a llamar a la API por la misma consulta (sin IA).

Qué se guarda: la respuesta CRUDA del modelo, antes de que el código le sume plantillas, tiempos y validaciones.
Así esas partes se recalculan siempre con el código actual y la caché no puede devolver minutos o casos viejos.

La clave incluye todo lo que cambia lo que el modelo responde: la historia, el proveedor, el modelo, el modo, el
texto completo del prompt (que ya incluye las variantes de `--extras`), el esquema y el presupuesto de pensamiento.
Si cambia cualquiera de ellos, la clave cambia y se vuelve a llamar al modelo.

Quien repite a propósito la misma consulta para medir variabilidad (el evaluador) NO debe usarla: por eso
`analizar_historia` la tiene desactivada por defecto y solo la activan la app y la línea de comandos.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

VERSION = 1  # súbela si cambia el formato guardado; invalida todo lo anterior
CARPETA_POR_DEFECTO = Path(__file__).parent / ".cache_resultados"


def carpeta() -> Path:
    return Path(os.getenv("QA_CACHE_DIR") or CARPETA_POR_DEFECTO)


def _normalizar_historia(historia: str) -> str:
    """Los espacios al final de línea y los saltos de línea de Windows no cambian la historia."""
    return "\n".join(linea.rstrip() for linea in historia.strip().splitlines())


def clave(historia: str, proveedor: str, modelo: str, modo: str, prompt: str, esquema: dict, pensamiento: str = "") -> str:
    huella = json.dumps(
        {"v": VERSION, "historia": _normalizar_historia(historia), "proveedor": proveedor, "modelo": modelo,
         "modo": modo, "prompt": prompt, "esquema": esquema, "pensamiento": pensamiento},
        sort_keys=True, ensure_ascii=False,
    )
    return hashlib.sha256(huella.encode("utf-8")).hexdigest()[:32]


def leer(k: str) -> dict | None:
    """El resultado guardado, o None si no existe o el archivo está dañado (en ese caso se vuelve a llamar al modelo)."""
    ruta = carpeta() / f"{k}.json"
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return datos if isinstance(datos, dict) else None


def guardar(k: str, resultado: dict) -> None:
    """Escritura atómica: un corte a mitad no deja un archivo a medias. Si no se puede escribir, se ignora."""
    try:
        destino = carpeta()
        destino.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destino, suffix=".tmp", delete=False) as f:
            json.dump(resultado, f, ensure_ascii=False)
            temporal = f.name
        os.replace(temporal, destino / f"{k}.json")
    except OSError:
        pass


def vaciar() -> int:
    """Borra todo lo guardado y devuelve cuántos resultados había."""
    n = 0
    for ruta in carpeta().glob("*.json"):
        try:
            ruta.unlink()
            n += 1
        except OSError:
            pass
    return n
