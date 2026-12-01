"""Modo demo: resultados reales ya generados por el agente, para probar la interfaz sin clave de API.

Los archivos de `demo/resultados/` son salidas reales de Gemini (no escritas a mano) para las historias de
`demo/historias/`. La interfaz los carga como si el agente acabara de responder y vuelve a ejecutar sobre
ellos las validaciones en código, así que los avisos que se ven son reales.
"""

from __future__ import annotations

import json
from pathlib import Path

DEMO_DIR = Path(__file__).parent / "demo"
HISTORIAS_DIR = DEMO_DIR / "historias"
RESULTADOS_DIR = DEMO_DIR / "resultados"


def listar() -> list[str]:
    """Nombres de las historias que tienen un resultado guardado."""
    historias = {p.stem for p in HISTORIAS_DIR.glob("*.md")} if HISTORIAS_DIR.exists() else set()
    resultados = {p.stem for p in RESULTADOS_DIR.glob("*.json")} if RESULTADOS_DIR.exists() else set()
    return sorted(historias & resultados)


def cargar(nombre: str) -> tuple[str, dict]:
    """Devuelve (texto de la historia, resultado guardado del agente)."""
    if nombre not in listar():
        raise FileNotFoundError(f"No hay una demo guardada para '{nombre}'")
    historia = (HISTORIAS_DIR / f"{nombre}.md").read_text(encoding="utf-8")
    resultado = json.loads((RESULTADOS_DIR / f"{nombre}.json").read_text(encoding="utf-8"))
    return historia, resultado
