"""Página «Generar historias»: de la descripción de un proyecto a historias revisables.

Una entrada, una salida editable (no es un chat: cada mensaje gastaría una solicitud). La IA propone; cada historia la edita y
la aprueba una persona antes de poder pasar al agente QA.
"""

from __future__ import annotations

import os
import re

import streamlit as st

import generador_historias as G
import qa_agent as q

CASOS = "app_pages/casos.py"

# Ejemplos inventados para probar sin tener que escribir (no son de ninguna empresa real).
EJEMPLOS = {
    "Sistema de costos": "Sistema de costos de proyectos. La persona inicia sesión, se le asigna un proyecto y registra las horas "
                         "de trabajo de cada día. Un supervisor revisa y aprueba las horas registradas.",
    "Citas médicas": "Reserva de citas médicas. El paciente busca la disponibilidad de un médico, reserva una cita y puede "
                     "cancelarla. El médico ve su agenda del día.",
    "Tienda en línea": "Tienda en línea. El visitante explora los productos, los agrega al carrito, aplica un cupón de "
                       "descuento y paga con tarjeta.",
}


@st.cache_resource(show_spinner=False)
def obtener_cliente(proveedor: str):
    return q.crear_cliente(proveedor)


def cargar_ejemplo():
    """Se ejecuta al elegir un ejemplo: rellena la descripción (no llama a ninguna API)."""
    elegido = st.session_state.get("ejemplo_historias")
    if elegido:
        st.session_state["contexto_historias"] = EJEMPLOS[elegido]


def lineas(texto: str) -> list[str]:
    """Un criterio por línea; se quita la numeración que la persona pueda haber escrito."""
    return [re.sub(r"^\s*\d+[.)]\s*", "", l).strip() for l in texto.splitlines() if l.strip()]


modo_demo = st.session_state.get("modo_demo", not any(os.getenv(c) for c in q.CLAVES.values()))

with st.sidebar:
    st.header("Configuración")
    proveedor = st.selectbox("Modelo", q.PROVEEDORES, key="proveedor_historias", help="Gemini es la opción por defecto del proyecto.")
    usar_cache = st.checkbox(
        "Reutilizar resultados guardados", value=True, key="usar_cache",
        help="Si ya generaste historias para esta misma descripción con el mismo modelo, se muestra lo guardado y no se gasta "
             "ninguna solicitud. Desmárcalo para pedir una propuesta nueva.",
    )
    clave = q.CLAVES[proveedor]
    if os.getenv(clave):
        st.success(f"Clave {clave} detectada")
        st.caption(f"Modelo: {q.MODELOS[proveedor]}")
    else:
        st.error(f"Falta la variable {clave}. Configúrala y reinicia la app (ver README).")

st.title("Generar historias")
st.caption("Describe tu proyecto y el agente propone historias de usuario y las preguntas que haría al equipo. "
           "Son un borrador: las revisas, las editas y las apruebas tú antes de usarlas.")

pendiente = st.session_state.pop("_contexto_pendiente", "")
if pendiente:
    st.session_state["contexto_historias"] = pendiente
contexto = st.text_area(
    "Descripción del proyecto", key="contexto_historias", height=180,
    placeholder="Ej.: Sistema de costos. La persona inicia sesión, se le asigna un proyecto y registra las horas de trabajo "
                "de cada día. Un supervisor aprueba las horas…",
    help="Cuanto más concreta, mejor. Lo que no digas no se inventará: quedará como pregunta.",
)

st.pills("O prueba con un ejemplo", list(EJEMPLOS), key="ejemplo_historias", on_change=cargar_ejemplo,
         help="Rellena la descripción con un proyecto inventado. No llama a ninguna API hasta que pulses «Proponer historias».")

if modo_demo and not os.getenv(q.CLAVES[proveedor]):
    st.info("Esta función necesita una clave de API: en modo demo no hay resultados guardados de ella. "
            "Configura una clave (ver README) para usarla.", icon=":material/info:")

if st.button("Proponer historias", type="primary", icon=":material/auto_awesome:", disabled=not contexto.strip()):
    if not os.getenv(q.CLAVES[proveedor]):
        st.error(f"Falta la variable de entorno {q.CLAVES[proveedor]}.")
    else:
        try:
            with st.spinner("El agente está analizando el proyecto..."):
                cliente, _ = obtener_cliente(proveedor)
                resultado = G.generar_historias(cliente, proveedor, contexto, usar_cache=usar_cache)
            st.session_state["hist_generacion"] = st.session_state.get("hist_generacion", 0) + 1
            st.session_state["hist_resultado"] = resultado
            st.session_state["hist_contexto"] = contexto
        except Exception as e:  # cuota, red o formato: se muestra sin tumbar la app
            st.error(f"No se pudo generar: {e}")

resultado = st.session_state.get("hist_resultado")
if not resultado:
    st.space("small")
    with st.container(border=True):
        st.markdown("**Cómo funciona**")
        st.markdown(
            "1. Describes el proyecto con tus palabras.\n"
            "2. El agente propone historias, **las preguntas que haría al equipo** y los supuestos que usó.\n"
            "3. Tú editas cada historia y la **apruebas**. Solo las aprobadas pasan al agente QA para generar casos.\n"
        )
        st.caption("Lo que no digas en la descripción no se inventa: queda como pregunta o marcado «POR DEFINIR».")
if resultado:
    gen = st.session_state["hist_generacion"]
    st.divider()
    st.subheader("Propuesta del agente")
    st.info(resultado.get("resumen", ""))
    if resultado.get("_de_cache"):
        st.caption(":material/history: Resultado reutilizado de una propuesta anterior para esta misma descripción: no se llamó "
                   "a ninguna API ni se gastó cuota.")

    preguntas = resultado.get("preguntas", [])
    with st.expander(f"Preguntas para el equipo ({len(preguntas)})", expanded=True):
        if preguntas:
            for i, p in enumerate(preguntas, 1):
                with st.container(border=True):
                    st.markdown(f"**{i}. {p.get('pregunta', '')}**")
                    st.caption(f"Impacto si no se aclara: {p.get('impacto', '')}")
        else:
            st.write("El agente no hizo preguntas.")
    supuestos = resultado.get("supuestos", [])
    with st.expander(f"Supuestos usados ({len(supuestos)})"):
        for s in supuestos:
            st.markdown(f"- {s}")

    n_aprobadas = sum(1 for h in resultado.get("historias", []) if h.get("estado") == "aprobada")
    m1, m2, m3 = st.columns(3)
    m1.metric("Historias propuestas", len(resultado.get("historias", [])), border=True)
    m2.metric("Aprobadas por ti", n_aprobadas, border=True)
    m3.metric("Preguntas para el equipo", len(preguntas), border=True)

    st.subheader("Historias: revisa, edita y aprueba")
    st.caption("Cada historia está «propuesta por IA» hasta que la apruebas. Solo las aprobadas pueden pasar al agente QA.")
    historias = resultado.get("historias", [])
    for i, h in enumerate(historias):
        etiqueta = "aprobada" if h.get("estado") == "aprobada" else "propuesta, sin revisar"
        with st.expander(f"{h['id']} · {h.get('titulo', '')}  —  {etiqueta}", expanded=h.get("estado") != "aprobada"):
            k = f"hu_{gen}_{i}"
            # La persona edita; lo que escribe se guarda en el resultado, para que sobreviva a salir de esta página.
            h["titulo"] = st.text_input("Título", value=h.get("titulo", ""), key=f"{k}_titulo")
            c_rol, c_prio, c_capa = st.columns([3, 1, 1])
            h["rol"] = c_rol.text_input("Como (rol)", value=h.get("rol", ""), key=f"{k}_rol")
            h["prioridad"] = c_prio.selectbox("Prioridad", G.PRIORIDADES, index=G.PRIORIDADES.index(h.get("prioridad", "media")), key=f"{k}_prio")
            h["capa"] = c_capa.selectbox("Capa", G.CAPAS, index=G.CAPAS.index(h.get("capa", "ambas")), key=f"{k}_capa")
            h["quiero"] = st.text_input("Quiero", value=h.get("quiero", ""), key=f"{k}_quiero")
            h["para"] = st.text_input("Para", value=h.get("para", ""), key=f"{k}_para")
            texto_criterios = st.text_area("Criterios de aceptación (uno por línea)", value="\n".join(h.get("criterios", [])),
                                           height=150, key=f"{k}_criterios")
            h["criterios"] = lineas(texto_criterios)
            aprobada = st.checkbox("Revisé esta historia y la apruebo", value=h.get("estado") == "aprobada", key=f"{k}_ok")
            h["estado"] = "aprobada" if aprobada else "propuesta"

    contexto_usado = st.session_state.get("hist_contexto", "")
    for aviso in G.validar_historias(resultado, contexto_usado):
        st.warning(aviso, icon=":material/warning:")

    aprobadas = [h for h in historias if h.get("estado") == "aprobada"]
    st.subheader("Usar las historias")
    st.write(f"**{len(aprobadas)}** de {len(historias)} historias aprobadas.")
    if aprobadas:
        elegida = st.selectbox("Historia para el agente QA", range(len(aprobadas)),
                               format_func=lambda i: f"{aprobadas[i]['id']} · {aprobadas[i]['titulo']}", key=f"hu_{gen}_elegida")
        c_enviar, c_bajar = st.columns(2)
        if c_enviar.button("Generar casos de esta historia", icon=":material/fact_check:", type="primary", width="stretch"):
            st.session_state["_historia_pendiente"] = G.historia_a_markdown(aprobadas[elegida])
            st.switch_page(CASOS)
        c_bajar.download_button(
            "Descargar las aprobadas (.md)", icon=":material/download:", width="stretch",
            data="\n\n".join(G.historia_a_markdown(h) for h in aprobadas).encode("utf-8"),
            file_name="historias_aprobadas.md", mime="text/markdown",
        )
    else:
        st.button("Generar casos de esta historia", icon=":material/fact_check:", disabled=True, width="stretch",
                  help="Aprueba al menos una historia para poder usarla.")
