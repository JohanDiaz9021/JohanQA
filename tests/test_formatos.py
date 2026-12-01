"""Exportaciones a Gherkin, CSV de Jira y CSV de Xray."""

import csv
import io

import pytest
from conftest import hacer_caso

import demo
import qa_agent as q
from exportar_formatos import a_csv_jira, a_csv_xray, a_gherkin


@pytest.fixture
def resultado():
    return {"resumen": "Permite registrarse.", "ambiguedades": [{"pregunta": "¿Qué pasa con 18 años exactos?", "impacto": "x"}],
            "supuestos": ["El correo no distingue mayúsculas"]}


def caso(**extra):
    base = hacer_caso("CP-001", "negativo", titulo="Contraseña corta es rechazada", precondiciones="El usuario está en la página de registro.",
                      pasos=["1. Escribir una contraseña de 7 caracteres", "Enviar el formulario"], datos_prueba="clave = Abc1234",
                      resultado_esperado="Se muestra el mensaje de error.", criterio_relacionado="3", prioridad="alta", complejidad="media",
                      tiempo_estimado_min=30)
    base.update(extra)
    return base


def leer_csv(contenido: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(contenido.decode("utf-8"), newline="")))


# ----------------------------------------------------------------------------- Gherkin
def test_gherkin_trae_idioma_caracteristica_y_escenario(resultado):
    texto = a_gherkin(resultado, [caso()], "E01_registro_usuario")
    lineas = texto.splitlines()
    assert lineas[0] == "# language: es"
    assert "Característica: E01 registro usuario" in texto and "  Escenario: Contraseña corta es rechazada" in texto


def test_gherkin_usa_dado_cuando_y_entonces_y_quita_la_numeracion(resultado):
    texto = a_gherkin(resultado, [caso()], "x")
    assert "    Dado el usuario está en la página de registro" in texto
    assert "    Cuando escribir una contraseña de 7 caracteres" in texto and "    Y enviar el formulario" in texto
    assert "    Entonces se muestra el mensaje de error" in texto
    assert "1. Escribir" not in texto


def test_gherkin_las_etiquetas_no_llevan_espacios(resultado):
    linea = next(l for l in a_gherkin(resultado, [caso(tipo="happy path", capa="web")], "x").splitlines() if l.strip().startswith("@"))
    # un valor con espacio ("happy path") debe convertirse en una sola etiqueta con guion
    assert linea.split() == ["@cp-001", "@prioridad-alta", "@tipo-happy-path", "@capa-web", "@complejidad-media", "@origen-ia"]


def test_gherkin_un_caso_sin_pasos_ni_precondiciones_sigue_siendo_valido(resultado):
    texto = a_gherkin(resultado, [caso(pasos=[], precondiciones="")], "x")
    assert "Dado" not in texto and "Cuando se ejecuta el caso" in texto and "Entonces" in texto


def test_gherkin_conserva_datos_criterio_ambiguedades_y_supuestos(resultado):
    texto = a_gherkin(resultado, [caso()], "x")
    assert "# Datos de prueba: clave = Abc1234" in texto and "# Criterio relacionado: 3" in texto
    assert "#  - ¿Qué pasa con 18 años exactos?" in texto and "#  - El correo no distingue mayúsculas" in texto


def test_gherkin_un_titulo_con_saltos_de_linea_queda_en_una_sola_linea(resultado):
    texto = a_gherkin(resultado, [caso(titulo="Titulo\ncon salto")], "x")
    assert "  Escenario: Titulo con salto" in texto


def test_gherkin_mantiene_las_siglas_en_mayuscula(resultado):
    assert "Cuando API recibe" in a_gherkin(resultado, [caso(pasos=["API recibe la petición"])], "x")


def test_gherkin_sin_casos_no_falla(resultado):
    assert "Característica" in a_gherkin(resultado, [], "x")


# ----------------------------------------------------------------------------- Jira
def test_jira_tiene_las_columnas_esperadas_con_etiquetas_repetidas():
    encabezado = leer_csv(a_csv_jira([caso()]))[0]
    assert encabezado[:4] == ["Summary", "Issue Type", "Priority", "Description"]
    assert encabezado.count("Labels") == 4 and encabezado[-1] == "Original Estimate"


def test_jira_una_fila_por_caso_con_prioridad_y_estimado_traducidos():
    filas = leer_csv(a_csv_jira([caso(), caso(id="CP-002", prioridad="baja", tiempo_estimado_min=15), caso(id="CP-003", prioridad="media", tiempo_estimado_min=0)]))
    assert len(filas) == 4
    assert filas[1][0] == "[CP-001] Contraseña corta es rechazada" and filas[1][1] == "Test"
    assert [f[2] for f in filas[1:]] == ["High", "Low", "Medium"]
    assert [f[-1] for f in filas[1:]] == ["30m", "15m", ""]


def test_jira_la_descripcion_usa_marcado_wiki_y_conserva_los_saltos_de_linea():
    descripcion = leer_csv(a_csv_jira([caso()]))[1][3]
    assert descripcion.startswith("h3. Precondiciones") and "h3. Pasos\n# Escribir una contraseña de 7 caracteres\n# Enviar el formulario" in descripcion
    assert "h3. Resultado esperado\nSe muestra el mensaje de error." in descripcion and "*Criterio relacionado:* 3" in descripcion


def test_jira_etiquetas_sin_espacios_y_sin_bom():
    contenido = a_csv_jira([caso()])
    assert not contenido.startswith(b"\xef\xbb\xbf")        # Jira prefiere UTF-8 sin BOM
    assert leer_csv(contenido)[1][4:8] == ["tipo-negativo", "capa-web", "complejidad-media", "origen-ia"]
    # Jira rechaza etiquetas con espacios: un valor como "happy path" debe volverse "happy-path"
    assert leer_csv(a_csv_jira([caso(tipo="happy path")]))[1][4] == "tipo-happy-path"


def test_jira_los_acentos_y_las_comas_sobreviven():
    filas = leer_csv(a_csv_jira([caso(titulo="Contraseña, con coma y tilde: ñandú")]))
    assert filas[1][0] == "[CP-001] Contraseña, con coma y tilde: ñandú"


# ----------------------------------------------------------------------------- Xray
def test_xray_una_fila_por_paso_y_los_datos_generales_solo_en_la_primera():
    filas = leer_csv(a_csv_xray([caso()]))
    encabezado = filas[0]
    assert encabezado[:3] == ["Summary", "Issue Type", "Test Type"] and encabezado[-3:] == ["Action", "Data", "Expected Result"]
    assert len(filas) == 3                                   # encabezado + 2 pasos
    assert filas[1][0].startswith("[CP-001]") and filas[1][1:3] == ["Test", "Manual"]
    assert filas[2][0] == "" and filas[2][1] == ""           # el segundo paso no repite los datos generales


def test_xray_los_datos_van_en_el_primer_paso_y_el_resultado_en_el_ultimo():
    filas = leer_csv(a_csv_xray([caso()]))
    accion, datos, esperado = 0, 1, 2
    primero, ultimo = filas[1][-3:], filas[2][-3:]
    assert primero[accion] == "Escribir una contraseña de 7 caracteres" and primero[datos] == "clave = Abc1234" and primero[esperado] == ""
    assert ultimo[accion] == "Enviar el formulario" and ultimo[datos] == "" and ultimo[esperado] == "Se muestra el mensaje de error."


def test_xray_un_caso_sin_pasos_genera_un_paso_por_defecto():
    filas = leer_csv(a_csv_xray([caso(pasos=[])]))
    assert len(filas) == 2 and filas[1][-3] == "Ejecutar el caso" and filas[1][-1] == "Se muestra el mensaje de error."


# ----------------------------------------------------------------------------- con resultados reales de la demo
@pytest.mark.parametrize("nombre", demo.listar())
def test_los_tres_formatos_se_generan_con_resultados_reales(nombre):
    historia, real = demo.cargar(nombre)
    casos = real["casos"]
    gherkin = a_gherkin(real, casos, nombre)
    assert gherkin.count("  Escenario:") == len(casos) and gherkin.count("Entonces ") == len(casos)
    assert len(leer_csv(a_csv_jira(casos))) == len(casos) + 1
    xray = leer_csv(a_csv_xray(casos))
    assert sum(1 for f in xray[1:] if f[0]) == len(casos)    # una fila "principal" por caso


# ----------------------------------------------------------------------------- integración
def test_la_linea_de_comandos_guarda_tambien_el_archivo_feature(tmp_path):
    _, real = demo.cargar(demo.listar()[0])
    q.guardar(real, "historia_demo", tmp_path)
    assert (tmp_path / "historia_demo.feature").read_text(encoding="utf-8").startswith("# language: es")
    assert {p.suffix for p in tmp_path.iterdir()} == {".json", ".csv", ".feature"}


def test_los_pasos_del_detalle_no_repiten_la_numeracion_del_modelo():
    from exportar_formatos import pasos_a_markdown
    pasos = ["1. Acceder a la página", "2. Rellenar datos:", "- Nombre: Ana", "○ Correo: a@b.com", "3. Registrarse"]
    assert pasos_a_markdown(pasos).splitlines() == [
        "1. Acceder a la página", "2. Rellenar datos:", "   - Nombre: Ana", "   - Correo: a@b.com", "3. Registrarse"]
    assert pasos_a_markdown([]) == "—"
