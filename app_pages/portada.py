"""Portada: una caja de texto y atajos a lo que la app hace de verdad. Lo que aún no existe aparece deshabilitado y marcado."""

from __future__ import annotations

import os

import streamlit as st

import qa_agent as q

CASOS, HISTORIAS = "app_pages/casos.py", "app_pages/historias.py"

hay_clave = any(os.getenv(c) for c in q.CLAVES.values())
modo_demo = st.session_state.get("modo_demo", not hay_clave)
tiene_resultado = bool(st.session_state.get("resultado"))

st.title("¿Qué quieres probar hoy?", text_alignment="center")
st.markdown("Describe tu proyecto o pega una historia de usuario, y elige qué hacer con ello.",
            text_alignment="center")

_, centro, _ = st.columns([1, 8, 1])


def tarjeta(columna, icono: str, titulo: str, descripcion: str, nota: str | None = None):
    """Una tarjeta con siempre la misma estructura (icono, título, descripción y estado), para que todo quede alineado.
    Devuelve el contenedor para poner el botón."""
    with columna:
        caja = st.container(border=True, height="stretch")
    with caja:
        st.markdown(f"#### :primary[:material/{icono}:]")
        st.markdown(f"**{titulo}**")
        st.caption(descripcion)
        st.badge(nota or "disponible", color="orange" if nota else "green")
    return caja


with centro:
    texto = st.text_area(
        "Tu proyecto o tu historia", key="portada_texto", height=100, label_visibility="collapsed",
        placeholder="Ej.: «Como visitante quiero crear una cuenta…», o «Mi proyecto es un sistema de costos: "
                    "login, asignar un proyecto, registrar horas de trabajo…»",
    )
    if modo_demo:
        st.info("Modo demo: no hay clave de API configurada, así que se usan historias de ejemplo con resultados reales "
                "guardados. Para analizar tu texto, configura una clave (ver README).", icon=":material/info:")

    st.space("small")
    columnas = st.columns(5, vertical_alignment="top")

    with tarjeta(columnas[0], "fact_check", "Historia → casos", "Casos, ambigüedades y tiempo estimado de una historia."):
        if st.button("Historia → casos", width="stretch", type="primary",
                     help="Convierte una historia en casos de prueba, ambigüedades y tiempo estimado."
                          + (" En modo demo se usan los ejemplos, no tu texto." if modo_demo else "")):
            if texto.strip() and not modo_demo:
                st.session_state["_historia_pendiente"] = texto.strip()
            st.switch_page(CASOS)

    with tarjeta(columnas[1], "edit_note", "Generar historias", "Historias y preguntas para el equipo a partir de tu proyecto.",
                 "necesita clave" if modo_demo else None):
        if st.button("Generar historias", width="stretch", type="primary", disabled=modo_demo,
                     help="Propone historias de usuario a partir de la descripción de un proyecto." if not modo_demo
                     else "Necesita una clave de API: en modo demo no hay resultados guardados de esta función."):
            if texto.strip():
                st.session_state["_contexto_pendiente"] = texto.strip()
            st.switch_page(HISTORIAS)

    with tarjeta(columnas[2], "download", "Revisar y exportar", "Edita tus casos y expórtalos a Excel, Gherkin, Jira o Xray.",
                 None if tiene_resultado else "genera casos antes"):
        if st.button("Revisar y exportar", width="stretch", disabled=not tiene_resultado,
                     help="Vuelve a los casos que ya generaste." if tiene_resultado else "Primero genera casos de una historia."):
            st.switch_page(CASOS)

    with tarjeta(columnas[3], "terminal", "Agente de pruebas", "Escribe pruebas pytest y mide los errores que detecta.",
                 "pendiente en la app"):
        st.button("Agente de pruebas", width="stretch", disabled=True,
                  help="Pendiente en la app. Hoy: python agente_pruebas.py (ver README).")

    with tarjeta(columnas[4], "play_circle", "Ver una demo", "Ejemplos reales guardados, sin clave ni gasto de cuota."):
        if st.button("Ver una demo", width="stretch", help="Abre los ejemplos con resultados reales guardados."):
            st.session_state["modo_demo"] = True
            st.switch_page(CASOS)

    st.space("medium")
    with st.container(horizontal=True, horizontal_alignment="center", vertical_alignment="center"):
        st.badge("1 · Describe o pega", color="blue", icon=":material/edit:")
        st.markdown(":material/arrow_forward:")
        st.badge("2 · Revisa y edita", color="blue", icon=":material/rate_review:")
        st.markdown(":material/arrow_forward:")
        st.badge("3 · Exporta a Excel, Gherkin, Jira o Xray", color="blue", icon=":material/download:")
    st.space("small")
    st.caption("El agente propone; tú revisas y decides. Nada se exporta sin que marques que lo revisaste.",
               text_alignment="center")
