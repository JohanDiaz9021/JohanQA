"""Agente QA - Fase 1.

Lee una historia de usuario, le pide a Claude que diseñe los casos de prueba
y guarda el resultado en JSON y CSV.

Uso:
    python qa_agent.py historias/02_crear_producto_api.md
    python qa_agent.py historias/            # procesa todas las historias
    python qa_agent.py historias/ --dry-run  # muestra lo que se enviaría, sin llamar a la API
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import cache_resultados
from exportar_formatos import a_gherkin
from plantillas import ESCALA_PROVISIONAL, RANGO_PLANTILLA, RANGO_POR_COMPLEJIDAD, tiempos_de_caso

BASE_DIR = Path(__file__).parent


def cargar_env(ruta: Path | None = None) -> None:
    """Lee un archivo .env sencillo (CLAVE=valor) sin pisar las variables que ya existen en el entorno.

    Así las claves no hay que escribirlas en cada terminal. El archivo .env está en .gitignore y nunca se sube.
    Se evita depender de python-dotenv porque el formato que se necesita es mínimo.
    """
    if os.environ.get("QA_IGNORAR_ENV") == "1":  # las pruebas no deben depender del .env de quien las corre
        return
    ruta = ruta or BASE_DIR / ".env"
    if not ruta.is_file():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        nombre, _, valor = linea.partition("=")
        nombre = nombre.strip().removeprefix("export ").strip()
        valor = valor.strip().strip('"').strip("'")
        if nombre and nombre not in os.environ:
            os.environ[nombre] = valor


cargar_env()
PROMPT_PATH = BASE_DIR / "prompts" / "qa_system_prompt.md"
RESULTADOS_DIR = BASE_DIR / "resultados"

PROVEEDORES = ("gemini", "claude")
MODELOS = {
    "claude": os.getenv("QA_MODEL", "claude-sonnet-5-5"),
    "gemini": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
}
CLAVES = {"claude": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}
MODELO = MODELOS["claude"]
MAX_TOKENS = 8000

TIPOS = ["happy_path", "negativo", "limite", "validacion", "seguridad", "concurrencia", "usabilidad"]

# Esta herramienta no "hace" nada: es un truco para obligar al modelo a responder
# con exactamente esta estructura. Cambiar este esquema cambia lo que produce el agente.
HERRAMIENTA_CASOS = {
    "name": "registrar_casos_de_prueba",
    "description": "Registra el análisis de QA y los casos de prueba diseñados para la historia.",
    "input_schema": {
        "type": "object",
        "properties": {
            "resumen": {
                "type": "string",
                "description": "Una o dos frases sobre qué hace la funcionalidad y dónde está el mayor riesgo.",
            },
            "capa": {"type": "string", "enum": ["api", "web", "ambas"]},
            "ambiguedades": {
                "type": "array",
                "description": "Preguntas que habría que hacerle al equipo porque la historia no las responde.",
                "items": {
                    "type": "object",
                    "properties": {
                        "pregunta": {"type": "string"},
                        "impacto": {"type": "string", "description": "Qué podría salir mal si no se aclara."},
                    },
                    "required": ["pregunta", "impacto"],
                },
            },
            "supuestos": {"type": "array", "items": {"type": "string"}},
            "casos": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string", "description": "Formato CP-001, CP-002..."},
                        "titulo": {"type": "string"},
                        "tipo": {"type": "string", "enum": TIPOS},
                        "capa": {"type": "string", "enum": ["api", "web"]},
                        "prioridad": {"type": "string", "enum": ["alta", "media", "baja"]},
                        "precondiciones": {"type": "string"},
                        "pasos": {"type": "array", "items": {"type": "string"}},
                        "datos_prueba": {"type": "string"},
                        "resultado_esperado": {"type": "string"},
                        "criterio_relacionado": {"type": "string"},
                        "complejidad": {
                            "type": "string",
                            "enum": ["facil", "media", "compleja"],
                            "description": "Complejidad de ejecutar el caso a mano: facil (validación simple), "
                                           "media (varios pasos o verificaciones), compleja (seguridad, concurrencia, esperas).",
                        },
                    },
                    "required": [
                        "id", "titulo", "tipo", "capa", "prioridad", "precondiciones",
                        "pasos", "datos_prueba", "resultado_esperado", "criterio_relacionado",
                        "complejidad",
                    ],
                },
            },
        },
        "required": ["resumen", "capa", "ambiguedades", "supuestos", "casos"],
    },
}


MODOS = ("hibrido", "completo")
PROMPT_HIBRIDO_PATH = BASE_DIR / "prompts" / "modo_hibrido.md"

# En modo híbrido la IA también declara los campos de entrada; el código genera sus casos genéricos.
ESQUEMA_CAMPOS = {
    "type": "array",
    "description": "Todos los campos de entrada de la historia (formularios o cuerpo de API). Vacío si no hay.",
    "items": {
        "type": "object",
        "properties": {
            "nombre": {"type": "string"},
            "tipo": {"type": "string", "enum": ["texto", "email", "numero", "fecha", "password"]},
            "capa": {"type": "string", "enum": ["api", "web"]},
            "obligatorio": {"type": "boolean"},
            "contexto": {"type": "string", "description": "Pantalla o endpoint donde aparece, ej. 'POST /productos'."},
            "explicito": {
                "type": "boolean",
                "description": "true SOLO si la historia nombra o describe claramente este dato de entrada. "
                               "false si lo deduces o lo inventas.",
            },
        },
        "required": ["nombre", "tipo", "capa", "obligatorio", "contexto", "explicito"],
    },
}


def herramienta(modo: str) -> dict:
    """Esquema de salida según el modo (en híbrido se agrega 'campos')."""
    if modo != "hibrido":
        return HERRAMIENTA_CASOS
    h = json.loads(json.dumps(HERRAMIENTA_CASOS))  # copia profunda
    h["input_schema"]["properties"]["campos"] = ESQUEMA_CAMPOS
    h["input_schema"]["required"].append("campos")
    return h


EXTRAS_DIR = BASE_DIR / "prompts" / "extras"


def extras_activos() -> list[str]:
    """Variantes del prompt para experimentos, por ejemplo QA_EXTRAS=ambiguedades_borde (separadas por coma)."""
    nombres = [e.strip() for e in os.getenv("QA_EXTRAS", "").split(",") if e.strip()]
    for nombre in nombres:
        if not re.fullmatch(r"[a-z0-9_-]+", nombre) or not (EXTRAS_DIR / f"{nombre}.md").exists():
            raise RuntimeError(f"No existe el extra de prompt '{nombre}' en prompts/extras/")
    return nombres


def prompt_sistema(modo: str) -> str:
    texto = PROMPT_PATH.read_text(encoding="utf-8")
    if modo == "hibrido":
        texto += "\n\n" + PROMPT_HIBRIDO_PATH.read_text(encoding="utf-8")
    for nombre in extras_activos():
        texto += "\n\n" + (EXTRAS_DIR / f"{nombre}.md").read_text(encoding="utf-8")
    return texto


def construir_peticion(historia: str, modo: str = "completo") -> dict:
    """Arma todo lo que se le envía al modelo. Separado para poder inspeccionarlo con --dry-run."""
    return {
        "model": MODELO,
        "max_tokens": MAX_TOKENS,
        "system": prompt_sistema(modo),
        "tools": [herramienta(modo)],
        "tool_choice": {"type": "tool", "name": HERRAMIENTA_CASOS["name"]},
        "messages": [
            {
                "role": "user",
                "content": f"Diseña los casos de prueba para esta historia de usuario:\n\n{historia}",
            }
        ],
    }


ESPERAS_REINTENTO = (5, 15, 40)  # segundos entre reintentos
CODIGOS_TEMPORALES = (429, 500, 503, 504)


class CuotaDiariaAgotada(RuntimeError):
    """El proveedor agotó la cuota del día: esperar unos segundos no sirve (hay que esperar horas o cambiar de modelo/plan)."""


def _errores_de_red() -> tuple:
    """Errores de transporte que conviene reintentar. El SDK de Gemini usa httpx2/requests según la versión,
    así que se incluyen los que estén instalados en vez de depender de uno solo."""
    tipos: list = [OSError]  # incluye requests.exceptions.ConnectionError y los fallos de DNS
    for nombre in ("httpx", "httpx2"):
        try:
            tipos.append(__import__(nombre).TransportError)
        except (ImportError, AttributeError):
            pass
    return tuple(tipos)


def _es_cuota_diaria(mensaje: str) -> bool:
    return "PerDay" in mensaje or "per day" in mensaje.lower()


def _espera_sugerida(mensaje: str, por_defecto: int) -> int:
    """Gemini suele indicar 'Please retry in 26.3s'; se respeta (con tope de 90 s)."""
    m = re.search(r"retry in (\d+(?:\.\d+)?)s", mensaje)
    return min(int(float(m.group(1))) + 1, 90) if m else por_defecto


def gemini_json(cliente, sistema: str, contenido: str, esquema: dict, max_salida: int | None = None) -> dict:
    """Pide a Gemini una respuesta JSON que cumpla `esquema`, con reintentos y manejo de cuota y de red.

    Es la base de todas las tareas con Gemini (generar casos, escribir pruebas, redactar informes): así los
    reintentos, la cuota diaria y el conteo de tokens se comportan igual en todas.
    """
    import time

    from google.genai import errors, types

    config = types.GenerateContentConfig(
        system_instruction=sistema,
        response_mime_type="application/json",
        response_json_schema=esquema,
        max_output_tokens=max_salida or MAX_TOKENS * 2,  # Gemini cuenta aquí también su "pensamiento" interno
    )
    # GEMINI_THINKING: tokens máximos de pensamiento (0 = sin pensar, -1 = automático). Sin definir = automático.
    pensamiento = os.getenv("GEMINI_THINKING")
    if pensamiento is not None:
        config.thinking_config = types.ThinkingConfig(thinking_budget=int(pensamiento))
    for intento in range(len(ESPERAS_REINTENTO) + 1):
        try:
            respuesta = cliente.models.generate_content(model=MODELOS["gemini"], contents=contenido, config=config)
            break
        except errors.APIError as e:
            mensaje = str(e)
            if e.code == 429 and _es_cuota_diaria(mensaje):
                m = re.search(r"retry in ([\w.]+)", mensaje)
                raise CuotaDiariaAgotada(
                    "Se agotó la cuota diaria de Gemini (capa gratuita: 20 solicitudes por día y por modelo)"
                    + (f"; se restablece en {m.group(1).rstrip('.')}" if m else "")
                    + ". Opciones: esperar, usar otro modelo (GEMINI_MODEL), activar la facturación o usar --proveedor claude."
                ) from e
            if e.code not in CODIGOS_TEMPORALES or intento == len(ESPERAS_REINTENTO):
                raise
            espera = _espera_sugerida(mensaje, ESPERAS_REINTENTO[intento])
            print(f"  [reintento {intento + 1}/{len(ESPERAS_REINTENTO)}] Gemini respondió {e.code}; espero {espera}s...")
            time.sleep(espera)
        except _errores_de_red() as e:  # caída de red o DNS momentánea
            if intento == len(ESPERAS_REINTENTO):
                raise
            espera = ESPERAS_REINTENTO[intento]
            print(f"  [reintento {intento + 1}/{len(ESPERAS_REINTENTO)}] error de red ({str(e)[:60]}); espero {espera}s...")
            time.sleep(espera)
    try:
        resultado = json.loads(respuesta.text)
    except (json.JSONDecodeError, TypeError) as e:
        raise RuntimeError(f"Gemini no devolvió JSON válido (¿respuesta cortada o bloqueada?): {e}")
    uso = respuesta.usage_metadata
    resultado["_uso_tokens"] = {
        "entrada": uso.prompt_token_count or 0,
        "salida": (uso.candidates_token_count or 0) + (uso.thoughts_token_count or 0),
    }
    return resultado


def claude_json(cliente, sistema: str, contenido: str, esquema: dict, max_salida: int | None = None,
                nombre: str = "registrar_resultado") -> dict:
    """Lo mismo con Claude: la herramienta forzada obliga a responder con la estructura del esquema."""
    respuesta = cliente.messages.create(
        model=MODELOS["claude"], max_tokens=max_salida or MAX_TOKENS, system=sistema,
        tools=[{"name": nombre, "description": "Registra el resultado con la estructura indicada.", "input_schema": esquema}],
        tool_choice={"type": "tool", "name": nombre}, messages=[{"role": "user", "content": contenido}],
    )
    if respuesta.stop_reason == "max_tokens":
        raise RuntimeError("La respuesta se cortó por límite de tokens. Sube el máximo o pide menos contenido.")
    for bloque in respuesta.content:
        if bloque.type == "tool_use" and bloque.name == nombre:
            resultado = dict(bloque.input)
            resultado["_uso_tokens"] = {"entrada": respuesta.usage.input_tokens, "salida": respuesta.usage.output_tokens}
            return resultado
    raise RuntimeError("El modelo no devolvió el resultado en el formato esperado.")


def llamar_json(cliente, proveedor: str, sistema: str, contenido: str, esquema: dict, max_salida: int | None = None) -> dict:
    """Punto único para pedir JSON estructurado al proveedor elegido."""
    if proveedor == "gemini":
        return gemini_json(cliente, sistema, contenido, esquema, max_salida)
    return claude_json(cliente, sistema, contenido, esquema, max_salida)


def analizar_historia_gemini(cliente, historia: str, modo: str = "completo") -> dict:
    """Generar casos de prueba con Gemini: en vez de la herramienta forzada, se le pasa el esquema JSON."""
    return gemini_json(cliente, prompt_sistema(modo),
                       f"Diseña los casos de prueba para esta historia de usuario:\n\n{historia}", herramienta(modo)["input_schema"])


def combinar_casos(resultado: dict, modo: str) -> dict:
    """Marca el origen de cada caso y, en modo híbrido, suma los casos generados por plantillas."""
    from plantillas import expandir_campos

    for caso in resultado.get("casos", []):
        caso["origen"] = "ia"
        caso.update(tiempos_de_caso(caso))  # la IA clasifica la complejidad; el código fija los minutos
    if modo == "hibrido":
        resultado["casos"] = resultado.get("casos", []) + expandir_campos(resultado.get("campos", []), resultado.get("capa", ""))
    return resultado


def texto_corrupto(resultado: dict) -> bool:
    """Gemini sin 'pensamiento' a veces cambia tildes y ñ por saltos de línea. Esos campos deben ser de una línea."""
    textos = [resultado.get("resumen", "")]
    textos += [a.get("pregunta", "") for a in resultado.get("ambiguedades", [])]
    textos += [c.get("titulo", "") for c in resultado.get("casos", [])]
    return any("\n" in t.strip() for t in textos)


INTENTOS_TEXTO_LIMPIO = 3


def analizar_historia(cliente, historia: str, proveedor: str = "claude", modo: str = "completo",
                      usar_cache: bool = False) -> dict:
    """Con `usar_cache=True`, una consulta idéntica (misma historia, modelo, modo, prompt y pensamiento) no vuelve a
    llamar a la API. Va desactivada por defecto: el evaluador repite consultas a propósito para medir variabilidad."""
    if not usar_cache:
        return combinar_casos(_respuesta_del_modelo(cliente, historia, proveedor, modo), modo)
    k = cache_resultados.clave(
        historia, proveedor, MODELOS[proveedor], modo, prompt_sistema(modo), herramienta(modo)["input_schema"],
        os.getenv("GEMINI_THINKING", "") if proveedor == "gemini" else "",
    )
    guardado = cache_resultados.leer(k)
    if guardado is not None:
        guardado.pop("_uso_tokens", None)  # esta vez no se gastó ningún token
        guardado["_de_cache"] = True
        return combinar_casos(guardado, modo)
    crudo = _respuesta_del_modelo(cliente, historia, proveedor, modo)
    if not crudo.get("_texto_corrupto"):  # un resultado dañado no se guarda: se quiere volver a intentar
        cache_resultados.guardar(k, crudo)
    return combinar_casos(crudo, modo)


def _respuesta_del_modelo(cliente, historia: str, proveedor: str, modo: str) -> dict:
    """La respuesta cruda del modelo, sin plantillas ni tiempos (eso lo suma `combinar_casos`)."""
    if proveedor == "gemini":
        for intento in range(1, INTENTOS_TEXTO_LIMPIO + 1):
            resultado = analizar_historia_gemini(cliente, historia, modo)
            if not texto_corrupto(resultado):
                break
            print(f"  [texto dañado] Gemini devolvió saltos de línea en lugar de tildes (intento {intento}/{INTENTOS_TEXTO_LIMPIO})")
        resultado["_texto_corrupto"] = texto_corrupto(resultado)
        return resultado
    respuesta = cliente.messages.create(**construir_peticion(historia, modo))

    if respuesta.stop_reason == "max_tokens":
        raise RuntimeError("La respuesta se cortó por límite de tokens. Sube MAX_TOKENS o pide menos casos.")

    for bloque in respuesta.content:
        if bloque.type == "tool_use" and bloque.name == HERRAMIENTA_CASOS["name"]:
            resultado = dict(bloque.input)
            resultado["_uso_tokens"] = {
                "entrada": respuesta.usage.input_tokens,
                "salida": respuesta.usage.output_tokens,
            }
            return resultado

    raise RuntimeError("El modelo no devolvió los casos en el formato esperado.")


RE_ENDPOINT = re.compile(r"(?<![\w/:.<])/[a-zA-Z][\w\-/{}.]*")  # el "<" evita tomar </h1> por una ruta
RE_ARCHIVO = re.compile(r"[\w\-\[\]]+\.(?:csv|pdf|xlsx?|json|xml|txt|png|jpe?g|zip)\b", re.IGNORECASE)
RE_CANTIDAD = re.compile(
    r"\b(\d[\d.,]*)\s*(segundos?|seg|ms|milisegundos|minutos?|min|horas?|registros|filas|mb|kb|gb|usuarios|caracteres)\b",
    re.IGNORECASE,
)


def _a_numero(num: str) -> float | None:
    """'5,000' -> 5000 (miles); '2.1' -> 2.1 (decimal); '100.000' -> 100000."""
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", num):
        return float(re.sub(r"[.,]", "", num))
    try:
        return float(num.replace(",", "."))
    except ValueError:
        return None


def _es_valor_limite(num: str, unidad: str, cantidades_historia: list) -> bool:
    """Probar 7 cuando la historia dice 'mínimo 8 caracteres' es análisis de valores límite, no un invento:
    se acepta una cifra a ±1 de otra de la historia con la misma unidad."""
    valor = _a_numero(num)
    if valor is None:
        return False
    return any(u == unidad[:3].lower() and n is not None and abs(valor - n) <= 1 for n, u in cantidades_historia)


def datos_inventados(resultado: dict, historia: str) -> list[str]:
    """Regla de código (sin IA): avisa si un caso escrito por la IA trae endpoints, archivos o cifras
    con unidad que la historia no menciona. Son requisitos inventados disfrazados de datos de prueba."""
    historia_min = historia.lower()
    rutas_historia = [r.lower().rstrip("/") for r in RE_ENDPOINT.findall(historia)]
    cantidades_historia = [(_a_numero(n), u[:3].lower()) for n, u in RE_CANTIDAD.findall(historia)]
    avisos = []
    for c in resultado.get("casos", []):
        if c.get("origen") == "plantilla":
            continue
        texto = " ".join([c.get("titulo", ""), c.get("datos_prueba", ""), c.get("resultado_esperado", ""), *c.get("pasos", [])])
        # Los datos de prueba que elige el QA (nombres de archivo, tamaños, volúmenes) no son requisitos: archivos y
        # cifras solo se vigilan en el título y en el resultado esperado, que es lo que el sistema debe cumplir.
        esperado = " ".join([c.get("titulo", ""), c.get("resultado_esperado", "")])
        sospechosos = []
        for ruta in RE_ENDPOINT.findall(texto):
            base = ruta.lower().rstrip("/")
            if not any(base.startswith(h) or h.startswith(base) for h in rutas_historia):
                sospechosos.append(ruta)
        for m in RE_ARCHIVO.finditer(esperado):
            if m.group(0).lower() not in historia_min:
                sospechosos.append(m.group(0))
        for num, unidad in RE_CANTIDAD.findall(esperado):
            if not re.search(rf"\b{re.escape(num)}\s*{re.escape(unidad[:3].lower())}", historia_min) \
                    and not _es_valor_limite(num, unidad, cantidades_historia):
                sospechosos.append(f"{num} {unidad}")
        if sospechosos:
            unicos = list(dict.fromkeys(sospechosos))[:4]
            avisos.append(f"{c.get('id')}: posible dato inventado (no está en la historia): " + ", ".join(f"'{s}'" for s in unicos))
    return avisos


def minutos_a_texto(minutos: float) -> str:
    """90 -> '1 h 30 min'; 45 -> '45 min'."""
    minutos = int(round(minutos))
    horas, resto = divmod(minutos, 60)
    if horas and resto:
        return f"{horas} h {resto} min"
    return f"{horas} h" if horas else f"{resto} min"


def rango_de_caso(caso: dict) -> tuple[int, int]:
    """(mínimo, máximo) en minutos. Sale de la complejidad y el origen con la escala vigente; los resultados antiguos,
    que solo traen un número, se tratan como un rango de un solo valor. Sin dato: (0, 0)."""
    tiempos = tiempos_de_caso(caso)
    if tiempos:
        return tiempos["tiempo_min"], tiempos["tiempo_max"]
    fijo = int(caso.get("tiempo_estimado_min") or 0)
    return fijo, fijo


def rango_total(casos: list[dict]) -> tuple[int, int]:
    rangos = [rango_de_caso(c) for c in casos]
    return sum(r[0] for r in rangos), sum(r[1] for r in rangos)


def tiempo_total(casos: list[dict]) -> int:
    """Total en minutos tomando el punto medio de cada rango."""
    minimo, maximo = rango_total(casos)
    return (minimo + maximo + 1) // 2


def rango_a_texto(rango: tuple[float, float]) -> str:
    """(360, 510) -> '6 h – 8 h 30 min'; si los dos extremos coinciden, un solo valor."""
    minimo, maximo = rango
    return minutos_a_texto(minimo) if round(minimo) == round(maximo) else f"{minutos_a_texto(minimo)} – {minutos_a_texto(maximo)}"


def descripcion_de_escala() -> str:
    """La escala vigente, en una frase para el Excel y la interfaz."""
    def r(a, b):
        return f"{a} min" if a == b else f"{a}–{b} min"

    nombres = {"facil": "fácil", "media": "media", "compleja": "compleja"}
    base = ", ".join(f"{nombres[k]} {r(*v)}" for k, v in RANGO_POR_COMPLEJIDAD.items())
    plantilla = ", ".join(f"{nombres[k]} {r(*v)}" for k, v in RANGO_PLANTILLA.items() if k != "compleja")
    return f"{base}; casos de plantilla (en lote): {plantilla}" + (". Escala PROVISIONAL, sin medir con cronómetro" if ESCALA_PROVISIONAL else "")


def asignar_tiempos(casos: list[dict]) -> list[dict]:
    """Pone en cada caso el tiempo mínimo, máximo y medio según la escala vigente (los que no tienen complejidad quedan igual)."""
    for caso in casos:
        caso.update(tiempos_de_caso(caso))
    return casos


def validar(resultado: dict, historia: str = "") -> list[str]:
    """Revisiones baratas sin IA. En la Fase 3 esto crecerá hasta ser tu evaluador."""
    avisos = []
    casos = resultado.get("casos", [])
    for c in casos:
        if c.get("complejidad") not in (None, "") and c.get("complejidad") not in RANGO_POR_COMPLEJIDAD:
            avisos.append(f"{c.get('id')}: complejidad '{c.get('complejidad')}' no es válida (usa facil, media o compleja).")
    if not casos:
        avisos.append("No se generó ningún caso.")
    ids = [c.get("id") for c in casos]
    if len(ids) != len(set(ids)):
        avisos.append("Hay IDs de casos repetidos.")
    if resultado.get("_texto_corrupto"):
        avisos.append("El texto salió dañado (tildes reemplazadas por saltos de línea). Vuelve a ejecutar esta historia.")
    tipos_presentes = {c.get("tipo") for c in casos}
    for tipo in ("happy_path", "negativo"):
        if tipo not in tipos_presentes:
            avisos.append(f"No hay ningún caso de tipo '{tipo}'.")
    vagos = ("funciona correctamente", "funciona bien", "se comporta como se espera")
    for c in casos:
        if any(v in c.get("resultado_esperado", "").lower() for v in vagos):
            avisos.append(f"{c.get('id')}: resultado esperado poco verificable.")
        if len(c.get("pasos", [])) == 0:
            avisos.append(f"{c.get('id')}: no tiene pasos.")
    if historia:
        avisos.extend(datos_inventados(resultado, historia))
    return avisos


def guardar(resultado: dict, nombre: str, carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / f"{nombre}.json").write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    columnas = [
        "id", "titulo", "tipo", "capa", "prioridad", "precondiciones",
        "pasos", "datos_prueba", "resultado_esperado", "criterio_relacionado", "complejidad", "tiempo_min", "tiempo_max", "tiempo_estimado_min", "origen",
    ]
    # utf-8-sig para que Excel muestre bien las tildes
    with open(carpeta / f"{nombre}.csv", "w", newline="", encoding="utf-8-sig") as f:
        escritor = csv.DictWriter(f, fieldnames=columnas, extrasaction="ignore")
        escritor.writeheader()
        for caso in resultado.get("casos", []):
            fila = dict(caso)
            fila["pasos"] = "\n".join(f"{i}. {p}" for i, p in enumerate(caso.get("pasos", []), 1))
            escritor.writerow(fila)
    (carpeta / f"{nombre}.feature").write_text(a_gherkin(resultado, resultado.get("casos", []), nombre), encoding="utf-8")


def imprimir_resumen(nombre: str, resultado: dict, avisos: list[str]) -> None:
    casos = resultado.get("casos", [])
    print(f"\n=== {nombre} ===")
    print(resultado.get("resumen", ""))
    conteo: dict[str, int] = {}
    for c in casos:
        conteo[c["tipo"]] = conteo.get(c["tipo"], 0) + 1
    print(f"Casos: {len(casos)}  ->  " + ", ".join(f"{t}: {n}" for t, n in sorted(conteo.items())))
    n_plantilla = sum(1 for c in casos if c.get("origen") == "plantilla")
    if n_plantilla:
        print(f"  de los cuales {n_plantilla} salieron de plantillas (sin tokens) y {len(casos) - n_plantilla} de la IA")
    if resultado.get("ambiguedades"):
        print("Ambigüedades detectadas:")
        for a in resultado["ambiguedades"]:
            print(f"  - {a['pregunta']}")
    for aviso in avisos:
        print(f"  [AVISO] {aviso}")
    rango = rango_total(casos)
    if rango[1]:
        print(f"Tiempo estimado de ejecución manual: {rango_a_texto(rango)} ({len(casos)} casos)"
              + (" · escala provisional" if ESCALA_PROVISIONAL else ""))
    uso = resultado.get("_uso_tokens")
    if uso:
        print(f"Tokens: {uso['entrada']} entrada / {uso['salida']} salida")


def crear_cliente(proveedor: str):
    """Devuelve (cliente, tupla de excepciones de API). Los imports van aquí para que --dry-run no necesite nada."""
    if proveedor == "gemini":
        from google import genai
        from google.genai import errors as genai_errors
        from google.genai import types as genai_types

        # system_instruction solo está habilitado en v1beta
        cliente = genai.Client(http_options=genai_types.HttpOptions(api_version="v1beta"))  # lee GEMINI_API_KEY
        return cliente, (genai_errors.APIError,)
    import anthropic

    return anthropic.Anthropic(), (anthropic.APIError,)


def main() -> int:
    parser = argparse.ArgumentParser(description="Agente QA: historias de usuario -> casos de prueba")
    parser.add_argument("ruta", type=Path, help="Archivo .md de una historia o carpeta con varias")
    parser.add_argument("--dry-run", action="store_true", help="Muestra la petición sin llamar a la API")
    parser.add_argument("--proveedor", choices=PROVEEDORES, default="gemini",
                        help="Modelo a usar (por defecto: gemini)")
    parser.add_argument("--modo", choices=MODOS, default="hibrido",
                        help="hibrido: la IA hace lo específico y el código los casos genéricos (por defecto); "
                             "completo: la IA hace todo (línea base)")
    parser.add_argument("--sin-cache", action="store_true",
                        help="No reutilizar resultados guardados: llama siempre al modelo")
    args = parser.parse_args()
    proveedor = args.proveedor
    modo = args.modo

    if args.ruta.is_dir():
        archivos = sorted(args.ruta.glob("*.md"))
    elif args.ruta.is_file():
        archivos = [args.ruta]
    else:
        print(f"No existe: {args.ruta}")
        return 1
    if not archivos:
        print("No se encontraron historias (.md).")
        return 1

    if args.dry_run:
        peticion = construir_peticion(archivos[0].read_text(encoding="utf-8"), modo)
        peticion["system"] = peticion["system"][:300] + "\n... (recortado)"
        print(json.dumps(peticion, ensure_ascii=False, indent=2))
        return 0

    if not os.getenv(CLAVES[proveedor]):
        print(f"Falta la variable de entorno {CLAVES[proveedor]} (revisa el README).")
        return 1

    cliente, errores_api = crear_cliente(proveedor)

    print(f"Proveedor: {proveedor} · modelo: {MODELOS[proveedor]} · modo: {modo}")
    carpeta = RESULTADOS_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{proveedor}_{modo}"
    errores = 0

    for archivo in archivos:
        try:
            texto_historia = archivo.read_text(encoding="utf-8")
            resultado = analizar_historia(cliente, texto_historia, proveedor, modo, usar_cache=not args.sin_cache)
        except (*errores_api, RuntimeError) as e:
            print(f"\n=== {archivo.stem} ===\n  [ERROR] {e}")
            errores += 1
            continue
        if resultado.get("_de_cache"):
            print(f"[{archivo.stem}] resultado reutilizado de la caché: no se llamó a la API (--sin-cache para forzarla)")
        avisos = validar(resultado, texto_historia)
        guardar(resultado, archivo.stem, carpeta)
        imprimir_resumen(archivo.stem, resultado, avisos)

    if errores < len(archivos):
        print(f"\nResultados guardados en: {carpeta}")
    if errores:
        print(f"{errores} de {len(archivos)} historias fallaron.")
    return 1 if errores else 0


if __name__ == "__main__":
    sys.exit(main())
