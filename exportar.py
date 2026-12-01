"""Exporta el resultado del agente a un Excel con formato (sin IA, solo openpyxl)."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from qa_agent import minutos_a_texto, tiempo_total

COLUMNAS_CASOS = [
    # (clave, encabezado, ancho)
    ("id", "ID", 9),
    ("titulo", "Título", 38),
    ("tipo", "Tipo", 14),
    ("capa", "Capa", 8),
    ("prioridad", "Prioridad", 11),
    ("precondiciones", "Precondiciones", 30),
    ("pasos", "Pasos", 48),
    ("datos_prueba", "Datos de prueba", 30),
    ("resultado_esperado", "Resultado esperado", 48),
    ("criterio_relacionado", "Criterio relacionado", 28),
    ("complejidad", "Complejidad", 13),
    ("tiempo_estimado_min", "Tiempo (min)", 12),
    ("origen", "Origen", 11),
]

MARGEN_REPORTE = 0.25  # supuesto: tiempo extra para reportar defectos y repetir pruebas fallidas
COLOR_ENCABEZADO = "1F3864"
COLOR_PRIORIDAD = {"alta": "F8CBAD", "media": "FFE699", "baja": "C6E0B4"}
BORDE = Border(*(Side(style="thin", color="BFBFBF"),) * 4)


def _encabezado(hoja, columnas: list[tuple]) -> None:
    for i, (_, titulo, ancho) in enumerate(columnas, 1):
        celda = hoja.cell(row=1, column=i, value=titulo)
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor=COLOR_ENCABEZADO)
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        celda.border = BORDE
        hoja.column_dimensions[get_column_letter(i)].width = ancho
    hoja.row_dimensions[1].height = 24
    hoja.freeze_panes = "A2"


def _texto_pasos(pasos) -> str:
    if isinstance(pasos, str):
        return pasos
    return "\n".join(f"{i}. {p}" for i, p in enumerate(pasos or [], 1))


def a_excel(resultado: dict, casos: list[dict], nombre_historia: str = "") -> bytes:
    """Devuelve el contenido de un .xlsx con hojas Resumen, Casos, Ambigüedades y Supuestos.

    `casos` son los casos ya revisados por la persona (editados y filtrados), no los originales.
    """
    libro = Workbook()

    # --- Resumen ---
    h = libro.active
    h.title = "Resumen"
    h.column_dimensions["A"].width = 26
    h.column_dimensions["B"].width = 90
    por_prioridad = {p: sum(1 for c in casos if c.get("prioridad") == p) for p in ("alta", "media", "baja")}
    total_min = tiempo_total(casos)
    filas = [
        ("Historia", nombre_historia or "(sin nombre)"),
        ("Generado", datetime.now().strftime("%Y-%m-%d %H:%M")),
        ("Resumen del agente", resultado.get("resumen", "")),
        ("Capa", resultado.get("capa", "")),
        ("Casos incluidos", len(casos)),
        ("Tiempo estimado de ejecución", f"{minutos_a_texto(total_min)} ({total_min} min), ejecución manual por una persona. "
                                         "Escala: fácil 15 min, media 30 min, compleja 60 min por caso"),
        (f"Con margen del {round(MARGEN_REPORTE * 100)} %", f"{minutos_a_texto(total_min * (1 + MARGEN_REPORTE))}: "
         "supuesto para reportar defectos y repetir pruebas fallidas; ajústalo según tu equipo"),
        ("  prioridad alta", por_prioridad["alta"]),
        ("  prioridad media", por_prioridad["media"]),
        ("  prioridad baja", por_prioridad["baja"]),
        ("Ambigüedades", len(resultado.get("ambiguedades", []))),
        ("Estado", "Revisado por una persona antes de exportar"),
    ]
    for r, (k, v) in enumerate(filas, 1):
        a, b = h.cell(row=r, column=1, value=k), h.cell(row=r, column=2, value=v)
        a.font = Font(bold=True)
        b.alignment = Alignment(wrap_text=True, vertical="top")
        a.alignment = Alignment(vertical="top")

    # --- Casos ---
    h = libro.create_sheet("Casos")
    _encabezado(h, COLUMNAS_CASOS)
    for r, caso in enumerate(casos, 2):
        for c, (clave, _, _) in enumerate(COLUMNAS_CASOS, 1):
            valor = caso.get(clave, "")
            if clave == "pasos":
                valor = _texto_pasos(valor)
            elif clave == "tiempo_estimado_min":
                valor = int(valor) if str(valor).strip().isdigit() else None
            celda = h.cell(row=r, column=c, value=valor)
            celda.alignment = Alignment(wrap_text=True, vertical="top")
            celda.border = BORDE
        prioridad = str(caso.get("prioridad", "")).lower()
        if prioridad in COLOR_PRIORIDAD:
            col = [k for k, _, _ in COLUMNAS_CASOS].index("prioridad") + 1
            h.cell(row=r, column=col).fill = PatternFill("solid", fgColor=COLOR_PRIORIDAD[prioridad])
    h.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNAS_CASOS))}{max(len(casos) + 1, 2)}"
    if casos:  # fila de total con fórmula: se recalcula si editas los tiempos en Excel
        col_t = [k for k, _, _ in COLUMNAS_CASOS].index("tiempo_estimado_min") + 1
        letra = get_column_letter(col_t)
        fila_total = len(casos) + 2
        etiqueta = h.cell(row=fila_total, column=col_t - 1, value="TOTAL (min)")
        etiqueta.font = Font(bold=True)
        etiqueta.alignment = Alignment(horizontal="right")
        suma = h.cell(row=fila_total, column=col_t, value=f"=SUM({letra}2:{letra}{len(casos) + 1})")
        suma.font = Font(bold=True)

    # --- Ambigüedades ---
    h = libro.create_sheet("Ambigüedades")
    cols = [("pregunta", "Pregunta para el equipo", 70), ("impacto", "Impacto si no se aclara", 60)]
    _encabezado(h, cols)
    for r, amb in enumerate(resultado.get("ambiguedades", []), 2):
        for c, (clave, _, _) in enumerate(cols, 1):
            celda = h.cell(row=r, column=c, value=amb.get(clave, ""))
            celda.alignment = Alignment(wrap_text=True, vertical="top")
            celda.border = BORDE

    # --- Supuestos ---
    h = libro.create_sheet("Supuestos")
    _encabezado(h, [("supuesto", "Supuesto usado al diseñar los casos", 100)])
    for r, sup in enumerate(resultado.get("supuestos", []), 2):
        celda = h.cell(row=r, column=1, value=sup)
        celda.alignment = Alignment(wrap_text=True, vertical="top")
        celda.border = BORDE

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()
