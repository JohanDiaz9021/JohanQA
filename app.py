"""Interfaz del agente QA (Fase 2).

Ejecutar:  streamlit run app.py

Flujo: pegar o elegir una historia -> generar -> revisar y editar los casos -> exportar a Excel.
El agente propone; la persona revisa y decide (por eso la descarga exige marcar "revisé los casos").
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

import qa_agent as q
from exportar import a_excel

HISTORIAS_DIR = Path(__file__).parent / "historias"
COLUMNAS = [
    "incluir", "id", "titulo", "tipo", "capa", "prioridad", "precondiciones",
    "pasos", "datos_prueba", "resultado_esperado", "criterio_relacionado", "origen",
]

st.set_page_config(page_title="Agente QA", page_icon="🧪", layout="wide")


@st.cache_resource(show_spinner=False)
def obtener_cliente(proveedor: str):
    return q.crear_cliente(proveedor)


def casos_a_tabla(casos: list[dict]) -> pd.DataFrame:
    filas = []
    for c in casos:
        fila = {k: c.get(k, "") for k in COLUMNAS if k != "incluir"}
        fila["pasos"] = "\n".join(c.get("pasos", []))
        fila["incluir"] = True
        filas.append(fila)
    return pd.DataFrame(filas, columns=COLUMNAS)


def tabla_a_casos(tabla: pd.DataFrame) -> list[dict]:
    """Casos revisados: solo los marcados 'incluir', con los textos editados."""
    casos = []
    for _, fila in tabla.fillna("").iterrows():
        if not fila["incluir"]:
            continue
        caso = {k: fila[k] for k in COLUMNAS if k != "incluir"}
        caso["pasos"] = [p.strip() for p in str(fila["pasos"]).splitlines() if p.strip()]
        if not str(caso["origen"]).strip():
            caso["origen"] = "manual"  # fila agregada por la persona
        casos.append(caso)
    return casos


def nombre_archivo(nombre: str) -> str:
    base = re.sub(r"[^\w\-]+", "_", nombre).strip("_") or "historia"
    return f"casos_{base}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"


# ---------------------------------------------------------------- barra lateral
with st.sidebar:
    st.header("Configuración")
    proveedor = st.selectbox("Modelo", q.PROVEEDORES, help="Gemini es la opción por defecto del proyecto.")
    modo = st.selectbox(
        "Modo", q.MODOS,
        help="hibrido: la IA hace lo específico y el código los casos genéricos. completo: la IA hace todo.",
    )
    pensamiento = None
    if proveedor == "gemini":
        opcion = st.selectbox(
            "Pensamiento de Gemini", ["1024 (recomendado)", "Automático", "0 (sin pensar)"],
            help="Menos pensamiento = menos tokens. Con 0 el texto a veces sale dañado y se reintenta solo.",
        )
        pensamiento = {"1024 (recomendado)": 1024, "Automático": None, "0 (sin pensar)": 0}[opcion]
    clave = q.CLAVES[proveedor]
    if os.getenv(clave):
        st.success(f"Clave {clave} detectada")
    else:
        st.error(f"Falta la variable {clave}. Configúrala y reinicia la app (ver README).")
    st.caption(f"Modelo: {q.MODELOS[proveedor]}")

# ---------------------------------------------------------------- entrada
st.title("🧪 Agente QA")
st.caption("Pega una historia de usuario, revisa los casos que propone el agente y exporta a Excel.")

archivos = sorted(HISTORIAS_DIR.glob("*.md")) if HISTORIAS_DIR.exists() else []
origen_historia = st.selectbox(
    "Historia", ["✏️ Pegar una historia nueva"] + [a.stem for a in archivos], key="origen_historia"
)
texto_inicial = ""
if origen_historia != "✏️ Pegar una historia nueva":
    texto_inicial = (HISTORIAS_DIR / f"{origen_historia}.md").read_text(encoding="utf-8")
historia = st.text_area(
    "Texto de la historia", value=texto_inicial, height=220, key=f"historia_{origen_historia}",
    placeholder="Como [rol] quiero [acción] para [beneficio]\n\nCriterios de aceptación:\n1. ...",
)

if st.button("Generar casos", type="primary", disabled=not historia.strip()):
    if not os.getenv(q.CLAVES[proveedor]):
        st.error(f"Falta la variable de entorno {q.CLAVES[proveedor]}.")
    else:
        if pensamiento is None:
            os.environ.pop("GEMINI_THINKING", None)
        else:
            os.environ["GEMINI_THINKING"] = str(pensamiento)
        try:
            with st.spinner("El agente está analizando la historia..."):
                cliente, _ = obtener_cliente(proveedor)
                resultado = q.analizar_historia(cliente, historia, proveedor, modo)
        except Exception as e:  # errores de API, cuota, red o formato: se muestran sin tumbar la app
            st.error(f"No se pudo generar: {e}")
        else:
            st.session_state["generacion"] = st.session_state.get("generacion", 0) + 1
            st.session_state["resultado"] = resultado
            st.session_state["avisos"] = q.validar(resultado, historia)
            st.session_state["nombre"] = origen_historia if origen_historia != "✏️ Pegar una historia nueva" else "historia"
            st.session_state["tabla"] = casos_a_tabla(resultado.get("casos", []))

# ---------------------------------------------------------------- resultados
resultado = st.session_state.get("resultado")
if resultado:
    st.divider()
    st.subheader("Resultado del agente")
    st.info(resultado.get("resumen", ""))

    casos_ia = resultado.get("casos", [])
    n_plantilla = sum(1 for c in casos_ia if c.get("origen") == "plantilla")
    uso = resultado.get("_uso_tokens", {})
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Casos propuestos", len(casos_ia))
    c2.metric("De plantilla (sin IA)", n_plantilla)
    c3.metric("Ambigüedades", len(resultado.get("ambiguedades", [])))
    c4.metric("Tokens salida", f"{uso.get('salida', 0):,}".replace(",", "."))

    for aviso in st.session_state.get("avisos", []):
        st.warning(aviso, icon="⚠️")

    with st.expander(f"Ambigüedades: preguntas para el equipo ({len(resultado.get('ambiguedades', []))})", expanded=True):
        if resultado.get("ambiguedades"):
            st.dataframe(
                pd.DataFrame(resultado["ambiguedades"]).rename(columns={"pregunta": "Pregunta", "impacto": "Impacto"}),
                hide_index=True, width="stretch",
            )
        else:
            st.write("El agente no detectó ambigüedades.")
    with st.expander(f"Supuestos usados ({len(resultado.get('supuestos', []))})"):
        for s in resultado.get("supuestos", []):
            st.markdown(f"- {s}")

    st.subheader("Casos de prueba: revisa, edita y descarta")
    st.caption(
        "Haz doble clic en una celda para editarla. Desmarca «incluir» para descartar un caso. "
        "Usa la fila vacía del final para agregar uno propio."
    )
    editado = st.data_editor(
        st.session_state["tabla"],
        key=f"editor_{st.session_state.get('generacion', 0)}",
        num_rows="dynamic",
        width="stretch",
        hide_index=True,
        column_config={
            "incluir": st.column_config.CheckboxColumn("Incluir", width="small", default=True),
            "id": st.column_config.TextColumn("ID", width="small"),
            "titulo": st.column_config.TextColumn("Título", width="large"),
            "tipo": st.column_config.SelectboxColumn("Tipo", options=q.TIPOS, width="small"),
            "capa": st.column_config.SelectboxColumn("Capa", options=["api", "web"], width="small"),
            "prioridad": st.column_config.SelectboxColumn("Prioridad", options=["alta", "media", "baja"], width="small"),
            "precondiciones": st.column_config.TextColumn("Precondiciones"),
            "pasos": st.column_config.TextColumn("Pasos (uno por línea)", width="large"),
            "datos_prueba": st.column_config.TextColumn("Datos de prueba"),
            "resultado_esperado": st.column_config.TextColumn("Resultado esperado", width="large"),
            "criterio_relacionado": st.column_config.TextColumn("Criterio"),
            "origen": st.column_config.TextColumn("Origen", disabled=True, width="small"),
        },
    )
    casos_revisados = tabla_a_casos(editado)
    st.write(f"**{len(casos_revisados)}** casos incluidos de {len(editado)}.")

    # ---------------------------------------------------------------- exportar
    st.subheader("Exportar")
    revisado = st.checkbox(
        "Revisé los casos y me hago responsable de lo que se exporta",
        key=f"revisado_{st.session_state.get('generacion', 0)}",
    )
    if revisado and casos_revisados:
        excel = a_excel(resultado, casos_revisados, st.session_state.get("nombre", ""))
        st.download_button(
            "⬇️ Descargar Excel", data=excel, file_name=nombre_archivo(st.session_state.get("nombre", "")),
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary",
        )
    else:
        st.button("⬇️ Descargar Excel", disabled=True, help="Marca la casilla de revisión (y deja al menos un caso).")
