"""Portada: una caja de texto y atajos a lo que la app hace de verdad. Lo que aún no existe aparece deshabilitado y marcado."""

from __future__ import annotations

import os

import streamlit as st

import qa_agent as q

CASOS, HISTORIAS = "app_pages/casos.py", "app_pages/historias.py"

hay_clave = any(os.getenv(c) for c in q.CLAVES.values())
modo_demo = st.session_state.get("modo_demo", not hay_clave)

st.markdown("<div style='height: 2rem'></div>", unsafe_allow_html=True)
st.title("¿Qué quieres probar hoy?", text_alignment="center")
st.caption("Describe tu proyecto o pega una historia de usuario, y elige qué hacer con ello.", text_alignment="center")

_, centro, _ = st.columns([1, 4, 1])
with centro:
    texto = st.text_area(
        "Tu proyecto o tu historia", key="portada_texto", height=140, label_visibility="collapsed",
        placeholder="Ej.: «Como visitante quiero crear una cuenta…», o «Mi proyecto es un sistema de costos: "
                    "login, asignar un proyecto, registrar horas de trabajo…»",
    )
    if modo_demo:
        st.info("Modo demo: no hay clave de API configurada, así que se usan historias de ejemplo con resultados reales "
                "guardados. Para analizar tu texto, configura una clave (ver README).", icon=":material/info:")

st.markdown("<div style='height: 1rem'></div>", unsafe_allow_html=True)
c1, c2, c3, c4, c5 = st.columns(5)

if c1.button("Historia → casos", icon=":material/fact_check:", width="stretch",
             help="Convierte una historia en casos de prueba, ambigüedades y tiempo estimado."
                  + (" En modo demo se usan los ejemplos, no tu texto." if modo_demo else "")):
    if texto.strip() and not modo_demo:
        st.session_state["_historia_pendiente"] = texto.strip()
    st.switch_page(CASOS)

if c2.button("Generar historias", icon=":material/edit_note:", width="stretch", disabled=modo_demo,
             help="Propone historias de usuario a partir de la descripción de un proyecto." if not modo_demo
             else "Necesita una clave de API: en modo demo no hay resultados guardados de esta función."):
    if texto.strip():
        st.session_state["_contexto_pendiente"] = texto.strip()
    st.switch_page(HISTORIAS)

tiene_resultado = bool(st.session_state.get("resultado"))
if c3.button("Revisar y exportar", icon=":material/download:", width="stretch", disabled=not tiene_resultado,
             help="Vuelve a los casos que ya generaste para editarlos y exportarlos a Excel, Gherkin, Jira o Xray."
             if tiene_resultado else "Primero genera casos de una historia."):
    st.switch_page(CASOS)

c4.button("Agente de pruebas", icon=":material/terminal:", width="stretch", disabled=True,
          help="Pendiente en la app. Hoy se usa por línea de comandos: python agente_pruebas.py (ver README).")

if c5.button("Ver una demo", icon=":material/play_circle:", width="stretch",
             help="Abre los ejemplos con resultados reales guardados, sin clave ni gasto de cuota."):
    st.session_state["modo_demo"] = True
    st.switch_page(CASOS)

st.caption("El agente propone; tú revisas y decides. Nada se exporta sin que marques que lo revisaste.",
           text_alignment="center")
