"""Casos genéricos por tipo de campo, generados con código (sin IA, sin tokens).

La IA solo declara qué campos tiene la historia; aquí se expanden a casos estándar.
Regla del proyecto: las plantillas NO inventan requisitos. Cuando la historia no define
la regla (largo máximo, si el cero es válido...), el resultado esperado fija solo lo que
es cierto siempre (nunca error 5xx, nunca se ejecuta un script) y manda a revisar la
especificación.
"""

from __future__ import annotations

SIN_5XX_WEB = "La pantalla no se rompe ni muestra un error técnico"
SIN_5XX_API = "La API no responde 5xx"
VER_SPEC = "si la historia no define esta regla, registrarlo como ambigüedad"

# Escala de tiempo de ejecución manual, en minutos (mínimo, máximo) por nivel de complejidad.
#   Fácil: una validación simple. Media: varios pasos o verificaciones. Compleja: seguridad, concurrencia o esperas.
# PROVISIONAL: calibrada con una muestra pequeña. Cambiarla aquí cambia todo el sistema.
#   IA: 6 casos cronometrados por UNA persona (2 fáciles: 8 y 5 min; 2 medios: 10 y 10; 2 complejos: 35 y 40; los complejos
#   los propuso el asistente porque el agente aún no ha generado ninguno). Plantillas: estimación de esa persona
#   (5 a 10 min según la dificultad), NO cronometrada. Registro y límites en BITACORA.md.
ESCALA_PROVISIONAL = True
NOTA_ESCALA = "Escala PROVISIONAL: 6 casos cronometrados por una persona (IA) y una estimación para las plantillas"
RANGO_POR_COMPLEJIDAD = {"facil": (5, 8), "media": (10, 12), "compleja": (35, 40)}
# Los casos de plantilla son validaciones repetidas sobre la misma pantalla y nunca cuestan más que el equivalente de la IA.
RANGO_PLANTILLA = {"facil": (5, 8), "media": (8, 10), "compleja": (10, 10)}


def tiempos_de_caso(caso: dict) -> dict:
    """{'tiempo_min': 15, 'tiempo_max': 20, 'tiempo_estimado_min': 18}, o {} si el caso no tiene una complejidad válida."""
    tabla = RANGO_PLANTILLA if caso.get("origen") == "plantilla" else RANGO_POR_COMPLEJIDAD
    rango = tabla.get(caso.get("complejidad"))
    if rango is None:
        return {}
    minimo, maximo = rango
    return {"tiempo_min": minimo, "tiempo_max": maximo, "tiempo_estimado_min": (minimo + maximo + 1) // 2}


COMPLEJIDAD = {
    "vacio": "facil", "espacios": "facil", "muy_largo": "facil", "unicode": "facil", "xss": "media", "sqli": "media",
    "email_formato": "facil", "num_cero": "facil", "num_negativo": "facil", "num_texto": "facil", "num_enorme": "facil",
    "num_decimales": "facil", "fecha_inexistente": "facil", "fecha_bisiesto": "facil", "pwd_visible": "media",
    "doble_clic": "media", "atras": "facil", "recargar": "facil", "teclado": "media", "movil": "media",
}

# Cada plantilla: (clave, título, tipo, prioridad, valor de prueba, resultado esperado, tipos de campo a los que aplica)
PLANTILLAS = [
    ("vacio", "{campo}: vacío", "negativo", "alta", "(vacío)",
     "Se rechaza con un mensaje de validación que indica que el campo es obligatorio; no se guarda ni se envía nada.",
     {"texto", "email", "numero", "fecha", "password"}, True),
    ("espacios", "{campo}: solo espacios", "negativo", "media", "'     ' (5 espacios)",
     "Se trata como vacío: se rechaza con mensaje de validación; no se guarda.",
     {"texto", "email", "password"}, False),
    ("muy_largo", "{campo}: 5000 caracteres", "limite", "media", "'A' repetido 5000 veces",
     "{sin5xx}; el resultado (rechazo con mensaje o aceptación) coincide con el límite definido; "
     "" + VER_SPEC + ".",
     {"texto", "email", "password"}, False),
    ("unicode", "{campo}: emojis y caracteres Unicode", "limite", "baja", "Ñandú 😀 日本語 – “comillas”",
     "{sin5xx}; el valor se procesa y se muestra sin corromperse, o se rechaza con un mensaje de validación.",
     {"texto"}, False),
    ("xss", "{campo}: intento de XSS", "seguridad", "alta", "<script>alert(1)</script>",
     "No se ejecuta ningún script en la página ni en pantallas donde se muestre el valor; "
     "{sin5xx}; el valor se rechaza o se almacena escapado como texto.",
     {"texto", "email"}, False),
    ("sqli", "{campo}: intento de inyección SQL", "seguridad", "alta", "' OR '1'='1' --",
     "El valor se trata como dato: no altera la consulta, no devuelve datos de otros registros; "
     "{sin5xx}.",
     {"texto", "email"}, False),
    ("email_formato", "{campo}: formato de correo inválido", "validacion", "media",
     "usuario@ | usuario.com | a b@c.com",
     "Cada valor se rechaza con un mensaje de formato inválido; no se envía la petición ni se guarda.",
     {"email"}, False),
    ("num_cero", "{campo}: igual a cero", "limite", "alta", "0",
     "El resultado (rechazo o aceptación) coincide con la regla de la historia; " + VER_SPEC + "; "
     "{sin5xx}; no queda estado inconsistente.",
     {"numero"}, False),
    ("num_negativo", "{campo}: valor negativo", "negativo", "alta", "-1",
     "Se rechaza con mensaje de validación salvo que la historia permita negativos; {sin5xx}.",
     {"numero"}, False),
    ("num_texto", "{campo}: texto no numérico", "negativo", "media", "abc",
     "Se rechaza con mensaje de validación (en API, 4xx); {sin5xx}.",
     {"numero"}, False),
    ("num_enorme", "{campo}: valor extremadamente grande", "limite", "media", "999999999999999999999",
     "{sin5xx}; se rechaza por fuera de rango o se maneja sin desbordamiento ni pérdida de precisión.",
     {"numero"}, False),
    ("num_decimales", "{campo}: demasiados decimales", "limite", "media", "10.999999",
     "El resultado coincide con la precisión definida; " + VER_SPEC + "; no se redondea en silencio un valor monetario.",
     {"numero"}, False),
    ("fecha_inexistente", "{campo}: fecha inexistente", "negativo", "media", "30/02/2026",
     "Se rechaza con mensaje de fecha inválida; {sin5xx}.",
     {"fecha"}, False),
    ("fecha_bisiesto", "{campo}: 29 de febrero en año no bisiesto", "limite", "baja", "29/02/2027",
     "Se rechaza como fecha inválida; en cambio 29/02/2028 (año bisiesto) se acepta.",
     {"fecha"}, False),
    ("pwd_visible", "{campo}: no se expone en texto plano", "seguridad", "alta", "cualquier contraseña válida",
     "En web el campo enmascara el valor; en ninguna respuesta, URL ni mensaje de error aparece la contraseña en texto plano.",
     {"password"}, False),
]


# Casos de usabilidad web: se agregan siempre que la historia tenga interfaz web.
# (clave, título, tipo, prioridad, pasos, resultado esperado)
PLANTILLAS_WEB = [
    ("doble_clic", "Doble clic rápido en el botón de enviar", "concurrencia", "alta",
     ["Completar el formulario con datos válidos.",
      "Hacer doble clic rápido en el botón principal de envío.",
      "Revisar el resultado en pantalla y, si es posible, las peticiones de red o los registros creados."],
     "La acción se ejecuta una sola vez: no se crean registros duplicados ni aparecen errores; "
     "el botón se deshabilita o ignora el segundo clic mientras procesa."),
    ("atras", "Botón Atrás del navegador tras completar el flujo", "usabilidad", "media",
     ["Completar el flujo principal hasta ver el resultado final.",
      "Presionar el botón Atrás del navegador.",
      "Observar la pantalla mostrada e intentar volver a enviar."],
     "No se reenvía el formulario ni se duplica la acción; no se expone información privada si la sesión "
     "ya no corresponde; la pantalla no muestra errores técnicos."),
    ("recargar", "Recargar la página después de enviar", "usabilidad", "media",
     ["Completar el flujo principal hasta ver el resultado final.",
      "Recargar la página (F5).",
      "Revisar el estado de la pantalla y de los datos."],
     "No se duplica la acción ni se reenvían datos sin aviso; la pantalla se muestra en un estado coherente."),
    ("teclado", "Completar y enviar solo con el teclado", "usabilidad", "media",
     ["Abrir la pantalla sin usar el mouse.",
      "Recorrer los campos con Tab y completarlos; enviar con Enter.",
      "Observar el orden del foco y si se distingue visualmente."],
     "Todos los campos y botones son alcanzables con Tab en orden lógico, el foco es visible "
     "y Enter envía el formulario."),
    ("movil", "Visualización en pantalla móvil (375 px de ancho)", "usabilidad", "baja",
     ["Abrir la pantalla con un ancho de 375 px (herramientas de desarrollador o un celular).",
      "Completar y enviar el formulario.",
      "Revisar el diseño en pantalla."],
     "No hay desplazamiento horizontal, ningún texto o botón queda cortado y todos los controles se pueden usar."),
]


def _normalizar(nombre: str) -> str:
    """'Fecha de Inicio' y 'fecha_inicio' deben contar como el mismo campo."""
    import unicodedata

    sin_tildes = unicodedata.normalize("NFD", nombre.lower())
    sin_tildes = "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")
    palabras = "".join(c if c.isalnum() else " " for c in sin_tildes).split()
    return "".join(w for w in palabras if w not in {"de", "del", "la", "el", "los", "las"})


def _pasos(capa: str, campo: str, contexto: str, valor: str) -> list[str]:
    donde = f" en {contexto}" if contexto else ""
    if capa == "api":
        return [
            f"Preparar una petición válida{donde} con todos los campos correctos.",
            f"Reemplazar el campo '{campo}' por: {valor}",
            "Enviar la petición y revisar el código de estado y el cuerpo de la respuesta.",
        ]
    return [
        f"Abrir la pantalla{donde} y completar los demás campos con datos válidos.",
        f"Ingresar en el campo '{campo}': {valor}",
        "Enviar el formulario y observar el mensaje o resultado en pantalla.",
    ]


def expandir_campos(campos: list[dict], capa_historia: str = "") -> list[dict]:
    """Convierte los campos declarados por la IA (y, si la historia es web, la usabilidad web) en casos estándar."""
    casos = []
    vistos = set()
    for campo in campos:
        if not campo.get("explicito", True):
            continue  # campo deducido por la IA: no se generan casos sobre algo que la historia no dice
        clave_campo = _normalizar(campo.get("nombre", ""))
        if clave_campo in vistos:
            continue  # mismo campo declarado dos veces (p. ej. en API y en web)
        vistos.add(clave_campo)
        nombre = campo.get("nombre", "campo")
        tipo = campo.get("tipo", "texto")
        capa = campo.get("capa", "web")
        contexto = campo.get("contexto", "")
        obligatorio = campo.get("obligatorio", True)
        sin5xx = SIN_5XX_API if capa == "api" else SIN_5XX_WEB
        for clave, titulo, t_caso, prioridad, valor, esperado, tipos, solo_oblig in PLANTILLAS:
            if tipo not in tipos or (solo_oblig and not obligatorio):
                continue
            casos.append({
                "titulo": titulo.format(campo=nombre.capitalize()),
                "tipo": t_caso,
                "capa": capa,
                "prioridad": prioridad,
                "precondiciones": "Sistema disponible y datos válidos para el resto de los campos.",
                "pasos": _pasos(capa, nombre, contexto, valor),
                "datos_prueba": f"{nombre} = {valor}",
                "resultado_esperado": esperado.format(sin5xx=sin5xx),
                "criterio_relacionado": "Ninguno (plantilla estándar)",
                "complejidad": COMPLEJIDAD[clave],
                "origen": "plantilla",
            })
    if capa_historia in ("web", "ambas"):
        contexto = next((c.get("contexto", "") for c in campos if c.get("capa") == "web"), "")
        donde = f" en {contexto}" if contexto else ""
        for clave, titulo, t_caso, prioridad, pasos, esperado in PLANTILLAS_WEB:
            casos.append({
                "titulo": titulo,
                "tipo": t_caso,
                "capa": "web",
                "prioridad": prioridad,
                "precondiciones": f"Pantalla web{donde} disponible y datos válidos para completarla.",
                "pasos": pasos,
                "datos_prueba": "Datos válidos del flujo principal",
                "resultado_esperado": esperado,
                "criterio_relacionado": "Ninguno (plantilla estándar)",
                "complejidad": COMPLEJIDAD[clave],
                "origen": "plantilla",
            })
    for i, caso in enumerate(casos, 1):
        caso["id"] = f"CG-{i:03d}"
        caso.update(tiempos_de_caso(caso))
    return casos
