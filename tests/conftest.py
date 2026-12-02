"""Configuración común: las pruebas nunca llaman a una API real."""

import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

os.environ["QA_IGNORAR_ENV"] = "1"  # el .env de quien corre las pruebas no debe influir en ellas
os.environ["GEMINI_API_KEY"] = "clave-falsa-solo-para-pruebas"
os.environ.pop("GEMINI_THINKING", None)

import pytest  # noqa: E402


def hacer_caso(id="CP-001", tipo="happy_path", **extra) -> dict:
    """Un caso de prueba válido; los campos se sobrescriben con `extra`."""
    caso = {"id": id, "titulo": "Caso de ejemplo", "tipo": tipo, "capa": "web", "prioridad": "alta",
            "precondiciones": "", "pasos": ["Hacer algo"], "datos_prueba": "", "resultado_esperado": "Se ve el mensaje X",
            "criterio_relacionado": "1", "complejidad": "facil", "tiempo_estimado_min": 15, "origen": "ia"}
    caso.update(extra)
    return caso


@pytest.fixture
def resultado_basico() -> dict:
    return {"resumen": "Resumen", "capa": "web", "ambiguedades": [{"pregunta": "¿Qué pasa si...?", "impacto": "Riesgo"}],
            "supuestos": ["Supuesto 1"], "campos": [],
            "casos": [hacer_caso("CP-001", "happy_path"), hacer_caso("CP-002", "negativo")]}


@pytest.fixture(autouse=True)
def cache_en_carpeta_temporal(tmp_path, monkeypatch):
    """Ninguna prueba escribe ni lee la caché real del proyecto."""
    monkeypatch.setenv("QA_CACHE_DIR", str(tmp_path / "cache"))


def abrir_pagina(pagina: str = "app_pages/casos.py"):
    """La app abierta en una de sus páginas (por defecto «Historia → casos»), como la verá una persona al navegar."""
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60).run()
    return at.switch_page(pagina).run()
