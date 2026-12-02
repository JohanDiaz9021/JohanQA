"""Interfaz del agente QA: portada y páginas.

Ejecutar:  streamlit run app.py

Páginas (carpeta app_pages/): Inicio (portada) · Historia → casos · Generar historias.
El agente propone; la persona revisa y decide.
"""

import streamlit as st

st.set_page_config(page_title="Agente QA", page_icon=":material/science:", layout="wide")

# Streamlit borra el estado de un widget cuando una ejecución no lo dibuja, y al cambiar de página eso pasa con todos los de
# la otra página. Reasignarlo aquí, antes de que corra la página, lo conserva: así el modelo elegido, la historia escrita o
# las ediciones de una historia no se pierden al pasar por la portada. (La tabla de casos se conserva aparte, en su página.)
_CLAVES_A_CONSERVAR = ("modo_demo", "proveedor", "modo_agente", "pensamiento", "usar_cache", "origen_demo", "ejemplo_historia",
                       "proveedor_historias", "contexto_historias")
_PREFIJOS_A_CONSERVAR = ("historia_", "detalle_", "revisado_")
for _clave in list(st.session_state.keys()):
    if _clave in _CLAVES_A_CONSERVAR or _clave.startswith(_PREFIJOS_A_CONSERVAR):
        st.session_state[_clave] = st.session_state[_clave]

pagina = st.navigation(
    [
        st.Page("app_pages/portada.py", title="Inicio", icon=":material/home:", url_path="inicio", default=True,
                help="Punto de partida: elige qué quieres hacer, o describe tu proyecto o pega una historia."),
        st.Page("app_pages/casos.py", title="Historia → casos", icon=":material/fact_check:", url_path="casos",
                help="Convierte una historia de usuario en casos de prueba, ambigüedades y tiempo estimado; se revisan y se exportan."),
        st.Page("app_pages/historias.py", title="Generar historias", icon=":material/edit_note:", url_path="historias",
                help="Propone historias de usuario a partir de la descripción de un proyecto, con preguntas para el equipo."),
    ],
    position="top",
)
pagina.run()
