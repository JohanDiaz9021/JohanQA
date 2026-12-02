"""Página «Historia → casos» de la interfaz del agente QA (Fase 2).

Ejecutar la app completa:  streamlit run app.py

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

import demo as demo_mod
import qa_agent as q
from exportar import a_excel
from exportar_formatos import a_csv_jira, a_csv_xray, a_gherkin, pasos_a_markdown

HISTORIAS_DIR = Path(__file__).parent.parent / "historias"
NUEVA = "Pegar una historia nueva"
CLAVE_TEXTO = "historia_texto"


def nombre_legible(stem: str) -> str:
    """'01_login_web' → 'Login web': el nombre del archivo, sin número y con espacios."""
    return re.sub(r"^\d+_", "", stem).replace("_", " ").capitalize()
COLOR_PRIORIDAD = {"alta": "red", "media": "orange", "baja": "green"}
COLUMNAS = [
    "incluir", "id", "titulo", "tipo", "capa", "prioridad", "precondiciones",
    "pasos", "datos_prueba", "resultado_esperado", "criterio_relacionado", "complejidad", "origen",
]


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


def tabla_a_casos(tabla: pd.DataFrame, solo_incluidos: bool = True) -> list[dict]:
    """Casos revisados (por defecto solo los marcados 'incluir'), con los textos editados."""
    casos = []
    for _, fila in tabla.astype(object).fillna("").iterrows():
        if solo_incluidos and not fila["incluir"]:
            continue
        caso = {k: fila[k] for k in COLUMNAS if k != "incluir"}
        caso["pasos"] = [p.strip() for p in str(fila["pasos"]).splitlines() if p.strip()]
        if not str(caso["origen"]).strip():
            caso["origen"] = "manual"  # fila agregada por la persona
        # La complejidad es lo que se edita; los tiempos salen de la escala vigente (plantillas.py)
        caso.update({"tiempo_min": 0, "tiempo_max": 0, "tiempo_estimado_min": 0, **q.tiempos_de_caso(caso)})
        casos.append(caso)
    return casos


def nombre_archivo(nombre: str, extension: str = "xlsx", prefijo: str = "casos") -> str:
    base = re.sub(r"[^\w\-]+", "_", nombre).strip("_") or "historia"
    return f"{prefijo}_{base}_{datetime.now().strftime('%Y%m%d_%H%M')}.{extension}"


# ---------------------------------------------------------------- barra lateral
with st.sidebar:
    st.header("Configuración")
    modo_demo = st.toggle(
        "Modo demo (sin clave de API)", value=not any(os.getenv(c) for c in q.CLAVES.values()), key="modo_demo",
        help="Carga resultados reales ya guardados del agente. No llama a ninguna API ni gasta cuota.",
    )
    pensamiento = None
    with st.expander("Opciones avanzadas", icon=":material/tune:"):
        proveedor = st.selectbox("Modelo", q.PROVEEDORES, disabled=modo_demo, key="proveedor", help="Gemini es la opción por defecto del proyecto.")
        modo = st.selectbox(
            "Modo", q.MODOS, disabled=modo_demo, key="modo_agente",
            help="hibrido: la IA hace lo específico y el código los casos genéricos. completo: la IA hace todo.",
        )
        if proveedor == "gemini":
            opcion = st.selectbox(
                "Pensamiento de Gemini", ["1024 (recomendado)", "Automático", "0 (sin pensar)"], disabled=modo_demo, key="pensamiento",
                help="Menos pensamiento = menos tokens. Con 0 el texto a veces sale dañado y se reintenta solo.",
            )
            pensamiento = {"1024 (recomendado)": 1024, "Automático": None, "0 (sin pensar)": 0}[opcion]
        usar_cache = st.checkbox(
            "Reutilizar resultados guardados", value=True, disabled=modo_demo, key="usar_cache",
            help="Si ya analizaste esta misma historia con el mismo modelo, modo y pensamiento, se muestra lo guardado y no se "
                 "gasta ninguna solicitud. Desmárcalo para pedirle al modelo un análisis nuevo.",
        )
    clave = q.CLAVES[proveedor]
    if modo_demo:
        st.info("Modo demo: se muestran resultados reales guardados de Gemini. Para analizar tus propias historias, "
                "configura una clave y desactiva el modo demo (ver README).")
    elif os.getenv(clave):
        st.success(f"Clave {clave} detectada")
        st.caption(f"Modelo: {q.MODELOS[proveedor]}")
    else:
        st.error(f"Falta la variable {clave}. Configúrala y reinicia la app (ver README).")

# ---------------------------------------------------------------- entrada
pendiente = st.session_state.pop("_historia_pendiente", "")  # texto que mandó otra página
st.title("De una historia a sus casos de prueba")
st.caption("Pega una historia de usuario, revisa los casos que propone el agente y exporta a Excel, Gherkin, Jira o Xray.")

if modo_demo:
    opciones_demo = demo_mod.listar()
    if not opciones_demo:
        st.warning("No hay resultados de demostración en la carpeta demo/.")
    origen_historia = st.selectbox("Historia de ejemplo", opciones_demo, key="origen_demo")
    texto_inicial = demo_mod.cargar(origen_historia)[0] if opciones_demo else ""
    historia = st.text_area("Texto de la historia", value=texto_inicial, height=220,
                            key=f"historia_demo_{origen_historia}", disabled=True)
else:
    ejemplos = {nombre_legible(a.stem): a for a in sorted(HISTORIAS_DIR.glob("*.md"))} if HISTORIAS_DIR.exists() else {}
    if pendiente:  # llegó desde la portada o desde «Generar historias»
        st.session_state[CLAVE_TEXTO] = pendiente
    origen_historia = NUEVA
    historia = st.text_area(
        "Texto de la historia", height=220, key=CLAVE_TEXTO,
        placeholder="Como [rol] quiero [acción] para [beneficio]\n\nCriterios de aceptación:\n1. ...",
    )
    if ejemplos:
        def cargar_ejemplo():
            elegido = st.session_state.get("ejemplo_historia")
            if elegido:
                st.session_state[CLAVE_TEXTO] = ejemplos[elegido].read_text(encoding="utf-8")

        st.pills("O prueba con un ejemplo", list(ejemplos), key="ejemplo_historia", on_change=cargar_ejemplo,
                 help="Rellena el cuadro con una historia de ejemplo. No llama a ninguna API hasta que pulses «Generar casos».")
        elegido = st.session_state.get("ejemplo_historia")
        if elegido and historia.strip() == ejemplos[elegido].read_text(encoding="utf-8").strip():
            origen_historia = ejemplos[elegido].stem  # el nombre del Excel sigue al ejemplo, si no lo editaron

if st.button("Generar casos", type="primary", disabled=not historia.strip()):
    resultado = None
    if modo_demo:
        historia, resultado = demo_mod.cargar(origen_historia)
    elif not os.getenv(q.CLAVES[proveedor]):
        st.error(f"Falta la variable de entorno {q.CLAVES[proveedor]}.")
    else:
        if pensamiento is None:
            os.environ.pop("GEMINI_THINKING", None)
        else:
            os.environ["GEMINI_THINKING"] = str(pensamiento)
        try:
            with st.spinner("El agente está analizando la historia..."):
                cliente, _ = obtener_cliente(proveedor)
                resultado = q.analizar_historia(cliente, historia, proveedor, modo, usar_cache=usar_cache)
        except Exception as e:  # errores de API, cuota, red o formato: se muestran sin tumbar la app
            st.error(f"No se pudo generar: {e}")
    if resultado is not None:
        st.session_state["generacion"] = st.session_state.get("generacion", 0) + 1
        st.session_state["resultado"] = resultado
        st.session_state["demo"] = modo_demo
        st.session_state["avisos"] = q.validar(resultado, historia)
        st.session_state["nombre"] = origen_historia if origen_historia != NUEVA else "historia"
        st.session_state["tabla"] = casos_a_tabla(resultado.get("casos", []))
        st.session_state.pop("tabla_editada", None)

# ---------------------------------------------------------------- resultados
resultado = st.session_state.get("resultado")
if resultado:
    st.space("medium")
    st.subheader("Resultado del agente", anchor=False)
    st.info(resultado.get("resumen", ""))
    if st.session_state.get("demo"):
        st.caption(":material/info: Resultado real guardado de una ejecución anterior del agente (modo demo): "
                   "no se llamó a ninguna API. Las validaciones de abajo sí se ejecutaron ahora.")
    elif resultado.get("_de_cache"):
        st.caption(":material/history: Resultado reutilizado de un análisis anterior de esta misma historia: no se llamó "
                   "a ninguna API ni se gastó cuota. Desmarca «Reutilizar resultados guardados» para pedir uno nuevo.")

    casos_ia = resultado.get("casos", [])
    n_plantilla = sum(1 for c in casos_ia if c.get("origen") == "plantilla")
    uso = resultado.get("_uso_tokens", {})
    c1, c2, c3, c4, c5 = st.columns([1.35, 1.5, 1.1, 2.75, 1.0])
    c1.metric("Casos propuestos", len(casos_ia), border=True)
    c2.metric("De plantilla (sin IA)", n_plantilla, border=True)
    c3.metric("Ambigüedades", len(resultado.get("ambiguedades", [])), border=True)
    rango_ia = q.rango_total(casos_ia)
    c4.metric("Tiempo estimado", q.rango_a_texto(rango_ia) if rango_ia[1] else "—", border=True,
              help="Ejecución manual de todos los casos propuestos por una persona, como rango. " + q.descripcion_de_escala() + ".")
    c5.metric("Tokens", f"{uso.get('salida', 0):,}".replace(",", "."), border=True,
              help="Tokens de salida que generó el modelo en este análisis (0 si el resultado vino de la demo o de la caché).")

    avisos = st.session_state.get("avisos", [])
    if avisos:
        with st.expander(f"Avisos para revisar ({len(avisos)})", expanded=True, icon=":material/warning:"):
            for aviso in avisos:
                st.warning(aviso, icon=":material/warning:")

    t_casos, t_amb, t_exp = st.tabs(
        [":material/fact_check: Casos", f":material/help: Ambigüedades ({len(resultado.get('ambiguedades', []))})", ":material/download: Exportar"]
    )
    with t_amb:
        with st.expander(f"Ambigüedades: preguntas para el equipo ({len(resultado.get('ambiguedades', []))})", expanded=True):
            if resultado.get("ambiguedades"):
                for i, amb in enumerate(resultado["ambiguedades"], 1):
                    with st.container(border=True):
                        st.markdown(f"**{i}. {amb.get('pregunta', '')}**")
                        st.caption(f"Impacto si no se aclara: {amb.get('impacto', '')}")
            else:
                st.write("El agente no detectó ambigüedades.")
        with st.expander(f"Supuestos usados ({len(resultado.get('supuestos', []))})"):
            for s in resultado.get("supuestos", []):
                st.markdown(f"- {s}")
    with t_casos:
        st.subheader("Casos de prueba: revisa, edita y descarta")
        st.caption(
            "Haz doble clic en una celda para editarla. Desmarca «incluir» para descartar un caso. "
            "Usa la fila vacía del final para agregar uno propio."
        )
        # Al salir de la página, Streamlit borra el estado del editor y se perderían las ediciones. Se guarda la tabla editada
        # en un estado que no es de widget y, al volver, el editor arranca desde esa copia con una clave nueva.
        gen, version = st.session_state.get("generacion", 0), st.session_state.get("version_editor", 0)
        if "tabla_editada" in st.session_state and f"editor_{gen}_{version}" not in st.session_state:
            version += 1
            st.session_state["version_editor"] = version
            st.session_state["tabla"] = st.session_state["tabla_editada"]
        editado = st.data_editor(
            st.session_state["tabla"],
            key=f"editor_{gen}_{version}",
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            column_config={
                "incluir": st.column_config.CheckboxColumn("Incluir", width="small", default=True),
                "id": st.column_config.TextColumn("ID", width="small", pinned=True),
                "titulo": st.column_config.TextColumn("Título", width="large", pinned=True),
                "tipo": st.column_config.SelectboxColumn("Tipo", options=q.TIPOS, width="medium"),
                "capa": st.column_config.SelectboxColumn("Capa", options=["api", "web"], width="small"),
                "prioridad": st.column_config.SelectboxColumn("Prioridad", options=["alta", "media", "baja"], width="medium"),
                "precondiciones": st.column_config.TextColumn("Precondiciones"),
                "pasos": st.column_config.TextColumn("Pasos (uno por línea)", width="large"),
                "datos_prueba": st.column_config.TextColumn("Datos de prueba"),
                "resultado_esperado": st.column_config.TextColumn("Resultado esperado", width="large"),
                "criterio_relacionado": st.column_config.TextColumn("Criterio"),
                "complejidad": st.column_config.SelectboxColumn(
                    "Complejidad", options=list(q.RANGO_POR_COMPLEJIDAD), width="medium", default="media",
                    help="Escala de ejecución manual de una persona: " + q.descripcion_de_escala() + ".",
                ),
                "origen": st.column_config.TextColumn("Origen", disabled=True, width="small"),
            },
        )
        st.session_state["tabla_editada"] = editado
        casos_revisados = tabla_a_casos(editado)
        rango_revisado = q.rango_total(casos_revisados)
        st.write(
            f"**{len(casos_revisados)}** casos incluidos de {len(editado)}"
            + (f" · **tiempo estimado de ejecución: {q.rango_a_texto(rango_revisado)}**" if rango_revisado[1] else "")
        )
        if rango_revisado[1] and q.ESCALA_PROVISIONAL:
            st.caption("Escala provisional, calibrada con una muestra pequeña (6 casos cronometrados por una persona): "
                       "pasa el cursor sobre «Complejidad» para ver los valores.")

        # ---------------------------------------------------------------- caso completo
        st.subheader("Ver un caso completo")
        st.caption("Muestra el caso con todo su texto, tal como queda después de tus ediciones.")
        todos = [c for c in tabla_a_casos(editado, solo_incluidos=False) if str(c["id"]).strip() or str(c["titulo"]).strip()]
        if todos:
            elegido = st.selectbox(
                "Caso", range(len(todos)), key=f"detalle_{st.session_state.get('generacion', 0)}",
                format_func=lambda i: f"{todos[i]['id']} · {todos[i]['titulo']}",
            )
            caso = todos[elegido]
            with st.container(border=True):
                st.markdown(f"#### {caso['id']} · {caso['titulo']}")
                with st.container(horizontal=True):
                    if caso["tipo"]:
                        st.badge(str(caso["tipo"]), color="blue")
                    if caso["prioridad"]:
                        st.badge(f"prioridad {caso['prioridad']}", color=COLOR_PRIORIDAD.get(str(caso["prioridad"]), "gray"))
                    if caso["capa"]:
                        st.badge(str(caso["capa"]), color="gray")
                    if caso["tiempo_max"]:
                        st.badge(f"{caso['complejidad'] or 'sin clasificar'} · {q.rango_a_texto((caso['tiempo_min'], caso['tiempo_max']))}",
                                 icon=":material/schedule:", color="gray")
                    st.badge("plantilla" if caso["origen"] == "plantilla" else str(caso["origen"] or "manual"), color="violet")
                st.markdown("**Precondiciones**")
                st.write(caso["precondiciones"] or "—")
                st.markdown("**Pasos**")
                st.markdown(pasos_a_markdown(caso["pasos"]))
                st.markdown("**Datos de prueba**")
                st.code(str(caso["datos_prueba"]) or "—", language=None, wrap_lines=True)
                st.markdown("**Resultado esperado**")
                st.write(caso["resultado_esperado"] or "—")
                st.markdown("**Criterio relacionado**")
                st.write(caso["criterio_relacionado"] or "—")
    with t_exp:
        # ---------------------------------------------------------------- exportar
        st.subheader("Exportar", anchor=False)
        with st.container(border=True):
            revisado = st.checkbox(
                "Revisé los casos y me hago responsable de lo que se exporta",
                key=f"revisado_{st.session_state.get('generacion', 0)}",
            )
            if revisado and casos_revisados:
                excel = a_excel(resultado, casos_revisados, st.session_state.get("nombre", ""))
                nombre = st.session_state.get("nombre", "")
                c_excel, c_gherkin, c_jira, c_xray = st.columns(4)
                c_excel.download_button(
                    "Descargar Excel", icon=":material/download:", data=excel, file_name=nombre_archivo(nombre), width="stretch",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary",
                )
                c_gherkin.download_button(
                    "Gherkin (.feature)", icon=":material/description:", width="stretch",
                    data=a_gherkin(resultado, casos_revisados, nombre).encode("utf-8"),
                    file_name=nombre_archivo(nombre, "feature", "casos"), mime="text/plain",
                    help="Escenarios Dado / Cuando / Entonces en español, para equipos que usan BDD.",
                )
                c_jira.download_button(
                    "CSV para Jira", icon=":material/table:", width="stretch", data=a_csv_jira(casos_revisados),
                    file_name=nombre_archivo(nombre, "csv", "jira"), mime="text/csv",
                    help="Un caso por fila, como incidencias de tipo Test.",
                )
                c_xray.download_button(
                    "CSV para Xray", icon=":material/table:", width="stretch", data=a_csv_xray(casos_revisados),
                    file_name=nombre_archivo(nombre, "csv", "xray"), mime="text/csv",
                    help="Pruebas manuales con una fila por paso.",
                )
                st.caption("Los CSV de Jira y Xray no se probaron contra una instalación real: revisa el mapeo de columnas al importar.")
            else:
                st.button("Descargar Excel", icon=":material/download:", disabled=True, help="Marca la casilla de revisión (y deja al menos un caso).")
