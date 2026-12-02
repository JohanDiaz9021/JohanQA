"""Generador de historias de usuario: de la descripción de un proyecto a historias revisables (propone la IA, decide la persona).

Es el paso anterior al agente QA: sus historias, una vez revisadas, entran tal cual a `qa_agent.analizar_historia`.
La IA propone; el código valida (sin IA) lo que se puede comprobar con reglas: estructura, criterios verificables y datos
inventados. Las historias salen marcadas como «propuesta, sin revisar» hasta que una persona las aprueba.
"""

from __future__ import annotations

import os
import re
import unicodedata

import cache_resultados
import qa_agent as q

PROMPT_PATH = q.BASE_DIR / "prompts" / "generador_historias.md"
MAX_SALIDA = 8000
MIN_CRITERIOS, MAX_CRITERIOS = 2, 8
MARCA_POR_DEFINIR = "[POR DEFINIR"
_SIN_NUMERO = re.compile(r"^\s*\d+[.)]\s*")
CAPAS = ["web", "api", "ambas"]
PRIORIDADES = ["alta", "media", "baja"]

_TEXTO = {"type": "string"}
ESQUEMA_HISTORIAS = {
    "type": "object",
    "properties": {
        "resumen": _TEXTO,
        "preguntas": {"type": "array", "items": {
            "type": "object", "properties": {"pregunta": _TEXTO, "impacto": _TEXTO}, "required": ["pregunta", "impacto"]}},
        "supuestos": {"type": "array", "items": _TEXTO},
        "historias": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "titulo": _TEXTO, "rol": _TEXTO, "quiero": _TEXTO, "para": _TEXTO,
                "capa": {"type": "string", "enum": CAPAS},
                "prioridad": {"type": "string", "enum": PRIORIDADES},
                "criterios": {"type": "array", "items": _TEXTO},
            },
            "required": ["titulo", "rol", "quiero", "para", "capa", "prioridad", "criterios"],
        }},
    },
    "required": ["resumen", "preguntas", "supuestos", "historias"],
}


def prompt_sistema() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def preparar(resultado: dict) -> dict:
    """El código, no el modelo, asigna los ids y marca todo como pendiente de revisión humana."""
    for i, h in enumerate(resultado.get("historias", []), 1):
        h["id"] = f"HU-{i:03d}"
        h["estado"] = "propuesta"  # hasta que una persona la apruebe
    return resultado


def generar_historias(cliente, proveedor: str, contexto: str, usar_cache: bool = False) -> dict:
    """Pide al modelo las historias del proyecto descrito. Con `usar_cache=True`, la misma consulta no gasta solicitudes."""
    sistema = prompt_sistema()
    contenido = f"Descripción del proyecto:\n\n{contexto.strip()}"
    k = None
    if usar_cache:
        k = cache_resultados.clave(contexto, proveedor, q.MODELOS[proveedor], "historias", sistema, ESQUEMA_HISTORIAS,
                                   os.getenv("GEMINI_THINKING", "") if proveedor == "gemini" else "")
        guardado = cache_resultados.leer(k)
        if guardado is not None:
            guardado.pop("_uso_tokens", None)
            guardado["_de_cache"] = True
            return preparar(guardado)
    crudo = q.llamar_json(cliente, proveedor, sistema, contenido, ESQUEMA_HISTORIAS, MAX_SALIDA)
    if k:
        cache_resultados.guardar(k, crudo)
    return preparar(crudo)


# ----------------------------------------------------------------------------- validaciones en código (sin IA)
def _sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def datos_inventados(resultado: dict, contexto: str) -> list[str]:
    """Avisa si un criterio trae rutas, archivos o cifras con unidad que la descripción no menciona. En una historia no hay
    «valor límite» que excuse una cifra: cualquier dato que no venga del contexto es un requisito inventado."""
    contexto_min = contexto.lower()
    rutas = [r.lower().rstrip("/") for r in q.RE_ENDPOINT.findall(contexto)]
    avisos = []
    for h in resultado.get("historias", []):
        sospechosos = []
        for criterio in h.get("criterios", []):
            if MARCA_POR_DEFINIR in criterio:
                continue
            for ruta in q.RE_ENDPOINT.findall(criterio):
                base = ruta.lower().rstrip("/")
                if not any(base.startswith(r) or r.startswith(base) for r in rutas):
                    sospechosos.append(ruta)
            for archivo in q.RE_ARCHIVO.findall(criterio):
                if archivo.lower() not in contexto_min:
                    sospechosos.append(archivo)
            for num, unidad in q.RE_CANTIDAD.findall(criterio):
                if not re.search(rf"\b{re.escape(num)}\s*{re.escape(unidad[:3].lower())}", contexto_min):
                    sospechosos.append(f"{num} {unidad}")
        if sospechosos:
            unicos = ", ".join(f"'{s}'" for s in dict.fromkeys(sospechosos).keys())
            avisos.append(f"{h.get('id')}: posible dato inventado (no está en la descripción): {unicos}. "
                          f"Confírmalo o cámbialo por {MARCA_POR_DEFINIR}].")
    return avisos


def validar_historias(resultado: dict, contexto: str = "") -> list[str]:
    """Avisos para la persona que revisa. Lista vacía = nada que señalar (no significa que las historias estén bien)."""
    historias = resultado.get("historias", [])
    if not historias:
        return ["El modelo no propuso ninguna historia."]
    avisos = []
    vistos: dict[str, str] = {}
    for h in historias:
        id_ = h.get("id", "?")
        faltan = [campo for campo in ("titulo", "rol", "quiero", "para") if not str(h.get(campo, "")).strip()]
        if faltan:
            avisos.append(f"{id_}: le falta {', '.join(faltan)}.")
        titulo = _sin_acentos(str(h.get("titulo", ""))).strip()
        if titulo and titulo in vistos:
            avisos.append(f"{id_}: tiene el mismo título que {vistos[titulo]} (¿historia repetida?).")
        vistos.setdefault(titulo, id_)
        criterios = [c for c in h.get("criterios", []) if str(c).strip()]
        if len(criterios) < MIN_CRITERIOS:
            avisos.append(f"{id_}: tiene {len(criterios)} criterio(s); con menos de {MIN_CRITERIOS} no se puede probar bien.")
        elif len(criterios) > MAX_CRITERIOS:
            avisos.append(f"{id_}: tiene {len(criterios)} criterios; probablemente son varias historias en una.")
        for c in criterios:
            if any(v in c.lower() for v in ("funciona correctamente", "funciona bien", "es rápido", "es amigable", "se comporta como se espera")):
                avisos.append(f"{id_}: criterio poco verificable: «{c[:70]}».")
        if any(MARCA_POR_DEFINIR in c for c in criterios):
            avisos.append(f"{id_}: tiene datos por definir; resuélvelos con el equipo antes de generar pruebas.")
    if not resultado.get("preguntas"):
        avisos.append("No hizo ninguna pregunta de aclaración: revisa si de verdad estaba todo definido.")
    if contexto:
        avisos += datos_inventados(resultado, contexto)
    return avisos


# ----------------------------------------------------------------------------- salida para el agente QA
def historia_a_markdown(h: dict) -> str:
    """La historia en el mismo formato que las de `historias/`: es lo que lee el agente QA."""
    lineas = [f"# {h.get('titulo', '').strip()}", "",
              f"**Como** {h.get('rol', '').strip()}", f"**quiero** {h.get('quiero', '').strip()}",
              f"**para** {h.get('para', '').strip()}.", "", "## Criterios de aceptación"]
    for i, criterio in enumerate(h.get("criterios", []), 1):
        lineas.append(f"{i}. " + _SIN_NUMERO.sub("", str(criterio)).strip())
    return "\n".join(lineas) + "\n"
