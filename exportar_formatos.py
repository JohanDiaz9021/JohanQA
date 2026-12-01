"""Exportaciones para equipos de trabajo: Gherkin (.feature) y CSV importable a Jira / Xray.

Solo código, sin IA. Reciben los casos ya revisados por una persona (los mismos que van al Excel).

Importante: los CSV de Jira y Xray no se probaron contra una instalación real. Los nombres de columna siguen
las convenciones de cada herramienta, pero conviene revisar el mapeo de columnas en el asistente de
importación de tu Jira antes de cargar muchos casos.
"""

from __future__ import annotations

import csv
import io
import re

PRIORIDAD_JIRA = {"alta": "High", "media": "Medium", "baja": "Low"}
ETIQUETAS_JIRA = 4  # columnas "Labels" repetidas: tipo, capa, complejidad, origen


# ----------------------------------------------------------------------------- utilidades
def _una_linea(texto) -> str:
    return " ".join(str(texto or "").split())


def _sin_numeracion(paso) -> str:
    return re.sub(r"^\s*\d+[.)]\s*", "", _una_linea(paso))


def pasos_a_markdown(pasos: list[str]) -> str:
    """Numera los pasos principales y deja como viñetas anidadas los que el modelo escribió con «-», «*» u «○».
    El modelo suele numerar sus propios pasos: se quita esa numeración para no mostrar «1. 1. Abrir»."""
    lineas, n = [], 0
    for paso in pasos:
        texto = str(paso).strip()
        if not texto:
            continue
        if re.match(r"^[-*•○◦]\s+", texto):
            lineas.append("   - " + re.sub(r"^[-*•○◦]\s+", "", texto))
        else:
            n += 1
            lineas.append(f"{n}. " + _sin_numeracion(texto))
    return "\n".join(lineas) or "—"


def _etiqueta(valor) -> str:
    """Una etiqueta de Gherkin o de Jira no puede llevar espacios."""
    return re.sub(r"[^\w-]+", "-", _una_linea(valor).lower()).strip("-")


def _frase(texto) -> str:
    """Sin punto final y con minúscula inicial (salvo siglas como API), para engancharla tras Dado/Cuando/Entonces."""
    t = _una_linea(texto).rstrip(".;")
    if len(t) > 1 and t[0].isupper() and t[1].islower():
        t = t[0].lower() + t[1:]
    return t


def _pasos(caso: dict) -> list[str]:
    pasos = caso.get("pasos", [])
    if isinstance(pasos, str):
        pasos = pasos.splitlines()
    return [p for p in (_sin_numeracion(x) for x in pasos) if p]


def _atributos(caso: dict) -> list[str]:
    return [f"tipo-{_etiqueta(caso.get('tipo', ''))}", f"capa-{_etiqueta(caso.get('capa', ''))}",
            f"complejidad-{_etiqueta(caso.get('complejidad', '')) or 'sin-clasificar'}", f"origen-{_etiqueta(caso.get('origen', '')) or 'manual'}"]


def _a_bytes_csv(filas: list[list]) -> bytes:
    salida = io.StringIO(newline="")
    csv.writer(salida, lineterminator="\r\n").writerows(filas)
    return salida.getvalue().encode("utf-8")  # sin BOM: Jira lo prefiere así


# ----------------------------------------------------------------------------- Gherkin
def a_gherkin(resultado: dict, casos: list[dict], nombre_historia: str = "") -> str:
    """Un archivo .feature en español: una característica y un escenario por caso."""
    titulo = _una_linea(nombre_historia.replace("_", " ")) or "Casos de prueba"
    L = ["# language: es",
         "# Generado por el agente QA y revisado por una persona antes de exportar.", "",
         f"Característica: {titulo}"]
    if resultado.get("resumen"):
        L.append(f"  {_una_linea(resultado['resumen'])}")
    L.append("")
    for caso in casos:
        etiquetas = [f"@{_etiqueta(caso.get('id', ''))}", f"@prioridad-{_etiqueta(caso.get('prioridad', ''))}"] + [f"@{a}" for a in _atributos(caso)]
        L.append("  " + " ".join(e for e in etiquetas if e not in ("@", "@prioridad-")))
        L.append(f"  Escenario: {_una_linea(caso.get('titulo', 'Caso sin título'))}")
        if caso.get("criterio_relacionado"):
            L.append(f"    # Criterio relacionado: {_una_linea(caso['criterio_relacionado'])}")
        if caso.get("datos_prueba"):
            L.append(f"    # Datos de prueba: {_una_linea(caso['datos_prueba'])}")
        if _una_linea(caso.get("precondiciones")):
            L.append(f"    Dado {_frase(caso['precondiciones'])}")
        pasos = _pasos(caso) or ["se ejecuta el caso"]
        for i, paso in enumerate(pasos):
            L.append(f"    {'Cuando' if i == 0 else 'Y'} {_frase(paso)}")
        L.append(f"    Entonces {_frase(caso.get('resultado_esperado') or 'se obtiene el resultado esperado')}")
        L.append("")
    if resultado.get("ambiguedades"):
        L.append("# Ambigüedades pendientes de aclarar con el equipo:")
        L += [f"#  - {_una_linea(a.get('pregunta'))}" for a in resultado["ambiguedades"]]
    if resultado.get("supuestos"):
        L.append("# Supuestos usados al diseñar los casos:")
        L += [f"#  - {_una_linea(s)}" for s in resultado["supuestos"]]
    return "\n".join(L).rstrip() + "\n"


# ----------------------------------------------------------------------------- Jira
def _descripcion_jira(caso: dict) -> str:
    """Descripción en el marcado wiki de Jira (h3. títulos, # lista numerada)."""
    partes = []
    if _una_linea(caso.get("precondiciones")):
        partes.append(f"h3. Precondiciones\n{_una_linea(caso['precondiciones'])}")
    pasos = _pasos(caso)
    if pasos:
        partes.append("h3. Pasos\n" + "\n".join(f"# {p}" for p in pasos))
    if _una_linea(caso.get("datos_prueba")):
        partes.append(f"h3. Datos de prueba\n{_una_linea(caso['datos_prueba'])}")
    partes.append(f"h3. Resultado esperado\n{_una_linea(caso.get('resultado_esperado'))}")
    if _una_linea(caso.get("criterio_relacionado")):
        partes.append(f"*Criterio relacionado:* {_una_linea(caso['criterio_relacionado'])}")
    return "\n\n".join(partes)


def a_csv_jira(casos: list[dict]) -> bytes:
    """Un caso por fila, como incidencias de tipo Test. Los pasos van en la descripción."""
    encabezado = ["Summary", "Issue Type", "Priority", "Description"] + ["Labels"] * ETIQUETAS_JIRA + ["Original Estimate"]
    filas = [encabezado]
    for caso in casos:
        minutos = int(caso.get("tiempo_estimado_min") or 0)
        filas.append([
            f"[{_una_linea(caso.get('id', ''))}] {_una_linea(caso.get('titulo', ''))}", "Test",
            PRIORIDAD_JIRA.get(str(caso.get("prioridad", "")).lower(), "Medium"), _descripcion_jira(caso),
            *_atributos(caso), f"{minutos}m" if minutos else "",
        ])
    return _a_bytes_csv(filas)


# ----------------------------------------------------------------------------- Xray
def a_csv_xray(casos: list[dict]) -> bytes:
    """Formato de pruebas manuales con una fila por paso: la primera fila de cada prueba lleva sus datos generales."""
    encabezado = ["Summary", "Issue Type", "Test Type", "Priority"] + ["Labels"] * ETIQUETAS_JIRA + ["Description", "Action", "Data", "Expected Result"]
    filas = [encabezado]
    for caso in casos:
        pasos = _pasos(caso) or ["Ejecutar el caso"]
        for i, paso in enumerate(pasos):
            primera, ultima = i == 0, i == len(pasos) - 1
            general = [f"[{_una_linea(caso.get('id', ''))}] {_una_linea(caso.get('titulo', ''))}", "Test", "Manual",
                       PRIORIDAD_JIRA.get(str(caso.get("prioridad", "")).lower(), "Medium"), *_atributos(caso),
                       _una_linea(caso.get("precondiciones"))] if primera else [""] * (4 + ETIQUETAS_JIRA + 1)
            filas.append(general + [paso, _una_linea(caso.get("datos_prueba")) if primera else "",
                                    _una_linea(caso.get("resultado_esperado")) if ultima else ""])
    return _a_bytes_csv(filas)
