"""Agente de pruebas (Fases 4 y 5, versión mínima).

Toma los casos que diseñó el agente QA, escribe pruebas automatizadas con pytest contra el contrato OpenAPI de una
API, las revisa, las ejecuta y redacta un informe de defectos. Para medir qué tan bien lo hace usa un banco de
pruebas: una API de transferencias con cinco errores sembrados (`demo_bugs/`).

El detector es objetivo y no usa IA: una prueba "detecta" un error si PASA en la versión correcta y FALLA en la
variante que tiene ese error. Las pruebas que fallan en la versión correcta son inválidas (el modelo esperó algo
que el contrato no dice) y no cuentan.

Uso:
    python agente_pruebas.py                         # genera con el modelo (1 solicitud) y evalúa
    python agente_pruebas.py --informe-ia            # además redacta los defectos con el modelo (1 solicitud más)
    python agente_pruebas.py --pruebas archivo.py    # evalúa un archivo ya escrito, sin llamar a ninguna API

Seguridad: el código que escribe el modelo se revisa de forma estática y se ejecuta en un subproceso sin tus claves
y con tiempo límite. NO es un sandbox completo: no lo uses con código de modelos que no controlas ni con APIs reales.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import qa_agent as q
from demo_bugs.app import CATALOGO_ERRORES

RAIZ = Path(__file__).parent
DEMO_DIR = RAIZ / "demo_bugs"
SALIDA_DIR = DEMO_DIR / "salida"
PROMPT_GENERADOR = RAIZ / "prompts" / "generador_pruebas.md"
PROMPT_INFORME = RAIZ / "prompts" / "informe_defectos.md"
HISTORIA_POR_DEFECTO = RAIZ / "historias" / "03_transferencia_api.md"
CASOS_POR_DEFECTO = DEMO_DIR / "ejemplo" / "casos_transferencia.json"
ESPECIFICACION = DEMO_DIR / "openapi.json"
TIEMPO_LIMITE = 120  # segundos por ejecución del conjunto de pruebas

# Cabecera fija: la escribe el sistema, no el modelo. Da la fixture `api` y los encabezados de autenticación.
CABECERA = '''# Archivo generado por el agente de pruebas. La cabecera la escribe el sistema, no el modelo.
import os

import pytest

from demo_bugs.app import crear_app
from demo_bugs.cliente import Api

TOKEN_ANA = "token-ana"
TOKEN_BETO = "token-beto"
AUTH_ANA = {"Authorization": "Bearer token-ana"}
AUTH_BETO = {"Authorization": "Bearer token-beto"}


@pytest.fixture
def api():
    errores = {e for e in os.environ.get("DEMO_ERRORES", "").split(",") if e}
    return Api(crear_app(errores).test_client())

'''

IMPORTS_PERMITIDOS = {"math", "json", "re", "datetime", "decimal", "itertools", "pytest"}
NOMBRES_PROHIBIDOS = {
    "open", "exec", "eval", "compile", "__import__", "globals", "locals", "input", "breakpoint", "os", "sys", "subprocess",
    "socket", "shutil", "importlib", "requests", "urllib", "http", "pathlib", "ctypes", "pickle", "builtins",
}
ATRIBUTOS_PROHIBIDOS = {"system", "popen", "startfile", "environ"}


class PruebasRechazadas(RuntimeError):
    """El código generado no pasó la revisión estática y no se ejecuta."""


# ----------------------------------------------------------------------------- revisión del código generado
def revisar_codigo(codigo: str) -> list[str]:
    """Revisión estática de lo que escribió el modelo. Devuelve los problemas encontrados (vacío = aceptable)."""
    try:
        arbol = ast.parse(codigo)
    except SyntaxError as e:
        return [f"Sintaxis inválida en la línea {e.lineno}: {e.msg}"]
    problemas: list[str] = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                if alias.name.split(".")[0] not in IMPORTS_PERMITIDOS:
                    problemas.append(f"Import no permitido: {alias.name}")
        elif isinstance(nodo, ast.ImportFrom):
            if nodo.level or (nodo.module or "").split(".")[0] not in IMPORTS_PERMITIDOS:
                problemas.append(f"Import no permitido: from {'.' * nodo.level}{nodo.module or ''}")
        elif isinstance(nodo, ast.Name):
            if nodo.id in NOMBRES_PROHIBIDOS:
                problemas.append(f"Uso no permitido de '{nodo.id}'")
            elif nodo.id.startswith("__") and nodo.id.endswith("__") and nodo.id != "__name__":
                problemas.append(f"Uso no permitido de '{nodo.id}'")
        elif isinstance(nodo, ast.Attribute):
            if nodo.attr in ATRIBUTOS_PROHIBIDOS or (nodo.attr.startswith("__") and nodo.attr.endswith("__")):
                problemas.append(f"Acceso no permitido a '.{nodo.attr}'")
    funciones = [n for n in arbol.body if isinstance(n, ast.FunctionDef)]
    nombres = [f.name for f in funciones if f.name.startswith("test_")]
    if not nombres:
        problemas.append("No hay ninguna función test_*")
    repetidas = sorted({n for n in nombres if nombres.count(n) > 1})
    if repetidas:
        problemas.append(f"Funciones de prueba con nombre repetido (la segunda pisaría a la primera): {', '.join(repetidas)}")
    for f in funciones:
        if f.name == "api" or any("fixture" in ast.dump(d) for d in f.decorator_list):
            problemas.append(f"No definas fixtures ni redefinas 'api' ({f.name}): ya existen")
    return list(dict.fromkeys(problemas))  # sin duplicados, en orden


def limpiar_codigo(texto: str) -> str:
    """Algunos modelos envuelven el código en un bloque de markdown aunque se les pida que no."""
    texto = (texto or "").strip()
    coincidencia = re.fullmatch(r"```(?:python|py)?\s*\n(.*?)\n?```", texto, flags=re.DOTALL)
    return (coincidencia.group(1) if coincidencia else texto).strip("\n")


def declarar_fixture_api(codigo: str) -> str:
    """Si una prueba usa `api` pero no la declara como parámetro, se la añade (regla de código, sin IA).
    Sin el parámetro, `api` es la función fixture y no el cliente: la prueba falla aunque la lógica sea correcta.
    Es lo que pasó en la primera medición real (28 de 29 pruebas inválidas por este motivo)."""
    try:
        arbol = ast.parse(codigo)
    except SyntaxError:
        return codigo
    lineas = codigo.split("\n")
    for f in arbol.body:
        if not (isinstance(f, ast.FunctionDef) and f.name.startswith("test_")):
            continue
        a = f.args
        if a.args or a.posonlyargs or a.vararg or a.kwonlyargs or a.kwarg:
            continue
        if any(isinstance(n, ast.Name) and n.id == "api" for n in ast.walk(f)):
            linea = lineas[f.lineno - 1]
            lineas[f.lineno - 1] = re.sub(r"\(\s*\)", "(api)", linea, count=1)
    return "\n".join(lineas)


def armar_archivo(codigo: str) -> str:
    return CABECERA + "\n" + declarar_fixture_api(codigo).strip("\n") + "\n"


def id_de_caso(nombre_prueba: str) -> str | None:
    """test_cp_003_monto_minimo -> CP-003"""
    m = re.match(r"test_([a-z]+)_(\d+)", nombre_prueba)
    return f"{m.group(1).upper()}-{m.group(2)}" if m else None


# ----------------------------------------------------------------------------- ejecución aislada
def _entorno_aislado(errores: set[str]) -> dict:
    """El entorno del subproceso: sin claves ni credenciales, con la selección de errores y la ruta del proyecto."""
    entorno = {k: v for k, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL", k, re.I)}
    entorno.update(DEMO_ERRORES=",".join(sorted(errores)), PYTHONPATH=str(RAIZ), PYTHONDONTWRITEBYTECODE="1",
                   PYTHONIOENCODING="utf-8", QA_IGNORAR_ENV="1")
    return entorno


def _mensaje_de_falla(nodo) -> str:
    """El mensaje de pytest; si es genérico ("collection failure"), la línea de la excepción del detalle."""
    mensaje = " ".join((nodo.get("message") or "").split())
    if mensaje in ("", "collection failure"):
        lineas = [l.strip()[1:].strip() for l in (nodo.text or "").splitlines() if l.strip().startswith("E ")]
        mensaje = " ".join(lineas[-2:]) or mensaje
    return mensaje[:300]


def ejecutar(archivo: Path, errores: set[str] | None = None, tiempo_limite: int = TIEMPO_LIMITE) -> dict:
    """Corre el archivo de pruebas contra la API con los errores indicados activados.

    Devuelve {"pruebas": {nombre: {"estado": ok|fallo|error|omitida, "mensaje": texto}}, "codigo": int, "cola": texto}.
    """
    errores = set(errores or ())
    with tempfile.TemporaryDirectory() as tmp:
        xml_ruta = Path(tmp) / "resultado.xml"
        try:
            proceso = subprocess.run(
                [sys.executable, "-m", "pytest", str(archivo), "-q", "--no-header", "-p", "no:cacheprovider", f"--junitxml={xml_ruta}"],
                cwd=RAIZ, env=_entorno_aislado(errores), capture_output=True, timeout=tiempo_limite,
                encoding="utf-8", errors="replace",  # el subproceso escribe UTF-8; la consola de Windows usa cp1252
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"Las pruebas superaron el tiempo límite de {tiempo_limite} s (¿bucle infinito?)") from None
        pruebas: dict[str, dict] = {}
        if xml_ruta.exists():
            for caso in ET.parse(xml_ruta).getroot().iter("testcase"):
                nombre, estado, mensaje = caso.get("name", "?"), "ok", ""
                for etiqueta, destino in (("failure", "fallo"), ("error", "error"), ("skipped", "omitida")):
                    nodo = caso.find(etiqueta)
                    if nodo is not None:
                        estado, mensaje = destino, _mensaje_de_falla(nodo)
                        break
                pruebas[nombre] = {"estado": estado, "mensaje": mensaje}
    return {"pruebas": pruebas, "codigo": proceso.returncode, "cola": (proceso.stdout + proceso.stderr)[-600:]}


# ----------------------------------------------------------------------------- el detector objetivo
def evaluar_errores(archivo: Path, catalogo: dict | None = None, tiempo_limite: int = TIEMPO_LIMITE) -> dict:
    """Mide cuántos errores sembrados detecta el conjunto de pruebas, sin usar IA."""
    catalogo = catalogo or CATALOGO_ERRORES
    # Las ejecuciones son independientes (cada una con su API y su proceso): se hacen en paralelo.
    trabajos = {"__base__": set(), **{id_error: {id_error} for id_error in catalogo}, "__completa__": set(catalogo)}
    with ThreadPoolExecutor(max_workers=min(4, len(trabajos))) as pool:
        futuros = {clave: pool.submit(ejecutar, archivo, errores, tiempo_limite) for clave, errores in trabajos.items()}
        corridas = {clave: futuro.result()["pruebas"] for clave, futuro in futuros.items()}

    crudo = corridas["__base__"]
    base = {n: r for n, r in crudo.items() if n.startswith("test")}  # un error al importar el archivo no es una prueba
    if not base:
        detalle = next((r["mensaje"] for r in crudo.values() if r["mensaje"]), "")
        raise RuntimeError("El archivo no produjo ninguna prueba ejecutable (¿error de importación o de sintaxis?)"
                           + (f": {detalle}" if detalle else ""))
    validas = [n for n, r in base.items() if r["estado"] == "ok"]
    omitidas = [n for n, r in base.items() if r["estado"] == "omitida"]
    invalidas = {n: r["mensaje"] for n, r in base.items() if r["estado"] in ("fallo", "error")}

    por_error = {}
    for id_error, datos in catalogo.items():
        detectores = [n for n in validas if corridas[id_error].get(n, {}).get("estado") in ("fallo", "error")]
        por_error[id_error] = {**datos, "detectado": bool(detectores), "detectores": detectores}

    completa = corridas["__completa__"]
    fallas_build = {n: completa[n]["mensaje"] for n in validas if completa.get(n, {}).get("estado") in ("fallo", "error")}
    detectados = sum(1 for e in por_error.values() if e["detectado"])
    return {
        "resumen": {"errores_detectados": detectados, "errores_totales": len(catalogo), "pruebas": len(base),
                    "validas": len(validas), "invalidas": len(invalidas), "omitidas": len(omitidas)},
        "por_error": por_error, "invalidas": invalidas, "omitidas": omitidas, "fallas_build_completa": fallas_build,
    }


# ----------------------------------------------------------------------------- generación con el modelo
ESQUEMA_PRUEBAS = {
    "type": "object",
    "properties": {
        "codigo": {"type": "string", "description": "Solo las funciones de prueba pytest, en texto Python válido y sin markdown."},
        "notas": {"type": "array", "items": {"type": "string"}, "description": "Supuestos, casos omitidos y límites."},
    },
    "required": ["codigo", "notas"],
}

ORDEN_PRIORIDAD = {"alta": 0, "media": 1, "baja": 2}


def seleccionar_casos(resultado: dict, maximo: int = 30) -> list[dict]:
    """Casos de la capa API, de más a menos prioridad, con un tope para acotar el costo."""
    casos = [c for c in resultado.get("casos", []) if c.get("capa") == "api"]
    casos.sort(key=lambda c: (ORDEN_PRIORIDAD.get(c.get("prioridad"), 3), 0 if c.get("origen") == "ia" else 1, str(c.get("id"))))
    return casos[:maximo]


def _mensaje_usuario(historia: str, especificacion: str, casos: list[dict], problemas: list[str] | None) -> str:
    resumen = [{k: c.get(k) for k in ("id", "titulo", "prioridad", "precondiciones", "pasos", "datos_prueba", "resultado_esperado")} for c in casos]
    texto = (f"# Historia de usuario\n\n{historia}\n\n# Contrato de la API (OpenAPI)\n\n{especificacion}\n\n"
             f"# Casos de prueba a automatizar ({len(casos)})\n\n{json.dumps(resumen, ensure_ascii=False, indent=1)}")
    if problemas:
        texto += "\n\n# Corrección necesaria\n\nTu respuesta anterior no se aceptó por estos problemas. Corrígelos y devuelve el código completo:\n"
        texto += "\n".join(f"- {p}" for p in problemas)
    return texto


def generar_pruebas(cliente, proveedor: str, historia: str, casos: list[dict], especificacion: str, reintentos: int = 1) -> dict:
    """Pide al modelo el código de pruebas, lo revisa y, si hace falta, le pide una corrección."""
    sistema = PROMPT_GENERADOR.read_text(encoding="utf-8")
    problemas: list[str] | None = None
    tokens = {"entrada": 0, "salida": 0}
    for intento in range(1, reintentos + 2):
        salida = q.llamar_json(cliente, proveedor, sistema, _mensaje_usuario(historia, especificacion, casos, problemas), ESQUEMA_PRUEBAS, max_salida=16000)
        for clave in tokens:
            tokens[clave] += salida.get("_uso_tokens", {}).get(clave, 0)
        codigo = limpiar_codigo(salida.get("codigo", ""))
        problemas = revisar_codigo(codigo)
        if not problemas:
            return {"codigo": codigo, "notas": salida.get("notas", []), "intentos": intento, "_uso_tokens": tokens}
    raise PruebasRechazadas("El código generado no pasó la revisión tras "
                            f"{reintentos + 1} intentos: " + "; ".join(problemas))


# ----------------------------------------------------------------------------- informe de defectos
ESQUEMA_DEFECTOS = {
    "type": "object",
    "properties": {"defectos": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "titulo": {"type": "string"},
            "severidad": {"type": "string", "enum": ["critica", "alta", "media", "baja"]},
            "resumen": {"type": "string"},
            "pasos_para_reproducir": {"type": "array", "items": {"type": "string"}},
            "esperado": {"type": "string"},
            "obtenido": {"type": "string"},
            "causa_probable": {"type": "string"},
            "impacto": {"type": "string"},
            "sugerencia": {"type": "string"},
            "pruebas_relacionadas": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["titulo", "severidad", "resumen", "pasos_para_reproducir", "esperado", "obtenido",
                     "causa_probable", "impacto", "sugerencia", "pruebas_relacionadas"],
    }}},
    "required": ["defectos"],
}


def fuente_de_pruebas(archivo_texto: str) -> dict[str, str]:
    arbol = ast.parse(archivo_texto)
    return {n.name: ast.get_source_segment(archivo_texto, n) or "" for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}


def redactar_defectos(cliente, proveedor: str, fallas: dict[str, str], archivo_texto: str, especificacion: str) -> dict:
    """Pide al modelo que agrupe las fallas en defectos y los redacte, usando solo la evidencia de las pruebas."""
    fuentes = fuente_de_pruebas(archivo_texto)
    evidencia = [{"prueba": n, "mensaje_de_la_falla": m, "codigo_de_la_prueba": fuentes.get(n, "")} for n, m in fallas.items()]
    contenido = f"# Contrato de la API\n\n{especificacion}\n\n# Pruebas que fallaron\n\n{json.dumps(evidencia, ensure_ascii=False, indent=1)}"
    return q.llamar_json(cliente, proveedor, PROMPT_INFORME.read_text(encoding="utf-8"), contenido, ESQUEMA_DEFECTOS, max_salida=12000)


def generar_informe(evaluacion: dict, contexto: dict, defectos_ia: dict | None = None) -> str:
    r = evaluacion["resumen"]
    L = ["# Informe del agente de pruebas", "",
         f"- **Fecha:** {contexto.get('fecha', '')} · **Modelo:** {contexto.get('modelo', 'archivo existente (sin modelo)')}",
         f"- **Historia:** {contexto.get('historia', '')} · **Casos de API recibidos:** {contexto.get('casos', '—')}", "",
         "## Resultado en el banco de pruebas", "",
         f"**Errores sembrados detectados: {r['errores_detectados']} de {r['errores_totales']}**", "",
         "| Error | Severidad | ¿Detectado? | Pruebas que lo detectan |", "|---|---|---|---|"]
    for id_error, e in evaluacion["por_error"].items():
        detectores = ", ".join(f"`{d}`" for d in e["detectores"][:4]) + (" …" if len(e["detectores"]) > 4 else "")
        L.append(f"| {id_error}: {e['titulo']} | {e['severidad']} | {'sí' if e['detectado'] else '**NO**'} | {detectores or '—'} |")
    L += ["", "## Calidad de las pruebas generadas", "",
          f"- Pruebas escritas: **{r['pruebas']}** · válidas (pasan en la versión correcta): **{r['validas']}** · "
          f"inválidas: **{r['invalidas']}** · omitidas: **{r['omitidas']}**"]
    if evaluacion["invalidas"]:
        L += ["", "Pruebas inválidas: fallan en la versión CORRECTA, es decir, esperaban algo que el contrato no dice. No cuentan para la detección:", ""]
        L += [f"- `{n}`: {m}" for n, m in evaluacion["invalidas"].items()]
    L += ["", "## Fallas en la versión bajo prueba (con todos los errores activos)", ""]
    if evaluacion["fallas_build_completa"]:
        L += ["| Prueba | Evidencia |", "|---|---|"] + [f"| `{n}` | {m or '—'} |" for n, m in evaluacion["fallas_build_completa"].items()]
    else:
        L.append("Ninguna prueba válida falló.")
    if defectos_ia:
        L += ["", "## Defectos redactados por el modelo", "",
              "> Redactados a partir de la evidencia de las pruebas, sin ver el código del sistema. La causa probable es una hipótesis.", ""]
        for i, d in enumerate(defectos_ia.get("defectos", []), 1):
            L += [f"### {i}. {d['titulo']} ({d['severidad']})", "", d["resumen"], "", "**Pasos para reproducir**", ""]
            L += [f"{j}. {p}" for j, p in enumerate(d["pasos_para_reproducir"], 1)]
            L += ["", f"- **Esperado:** {d['esperado']}", f"- **Obtenido:** {d['obtenido']}", f"- **Causa probable (hipótesis):** {d['causa_probable']}",
                  f"- **Impacto:** {d['impacto']}", f"- **Sugerencia:** {d['sugerencia']}",
                  "- **Pruebas relacionadas:** " + ", ".join(f"`{p}`" for p in d["pruebas_relacionadas"]), ""]
    if contexto.get("notas"):
        L += ["", "## Notas del generador", ""] + [f"- {n}" for n in contexto["notas"]]
    L += ["", "## Límites de esta medición", "",
          "- Los errores los sembró el autor del proyecto en una API pequeña: detectar k de 5 no generaliza a un sistema real.",
          "- El detector es objetivo (una prueba detecta un error si pasa en la versión correcta y falla en la variante), "
          "pero solo mide errores que alguien sembró, no los que no se le ocurrieron.",
          "- Las pruebas se ejecutan en un subproceso con revisión estática y tiempo límite, no en un sandbox completo."]
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------- línea de comandos
def imprimir_resumen(evaluacion: dict) -> None:
    r = evaluacion["resumen"]
    print(f"\nErrores sembrados detectados: {r['errores_detectados']} de {r['errores_totales']}")
    for id_error, e in evaluacion["por_error"].items():
        print(f"  [{'x' if e['detectado'] else ' '}] {id_error}: {e['titulo']}")
    print(f"Pruebas: {r['pruebas']} ({r['validas']} válidas, {r['invalidas']} inválidas, {r['omitidas']} omitidas)")


def main() -> int:
    ap = argparse.ArgumentParser(description="Agente de pruebas: casos de QA -> pytest -> detección de errores -> informe")
    ap.add_argument("--historia", type=Path, default=HISTORIA_POR_DEFECTO)
    ap.add_argument("--casos", type=Path, default=CASOS_POR_DEFECTO, help="JSON con el resultado del agente QA para la historia")
    ap.add_argument("--proveedor", choices=q.PROVEEDORES, default="gemini")
    ap.add_argument("--maximo-casos", type=int, default=30, help="Tope de casos de API a automatizar")
    ap.add_argument("--pruebas", type=Path, help="Evaluar un archivo de pruebas ya escrito, sin llamar a ninguna API")
    ap.add_argument("--informe-ia", action="store_true", help="Redactar los defectos con el modelo (1 solicitud más)")
    args = ap.parse_args()

    especificacion = ESPECIFICACION.read_text(encoding="utf-8")
    destino = SALIDA_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{args.proveedor if not args.pruebas else 'archivo'}"
    contexto = {"fecha": datetime.now().strftime("%Y-%m-%d %H:%M"), "historia": args.historia.stem}
    cliente = None

    if not os.getenv(q.CLAVES[args.proveedor]) and not args.pruebas:
        print(f"Falta la variable de entorno {q.CLAVES[args.proveedor]} (usa --pruebas para evaluar un archivo sin API).")
        return 1
    if args.pruebas:
        archivo_texto = args.pruebas.read_text(encoding="utf-8")
        destino.mkdir(parents=True, exist_ok=True)
        archivo = destino / "pruebas_generadas.py"
        archivo.write_text(archivo_texto, encoding="utf-8")
    else:
        casos = seleccionar_casos(json.loads(args.casos.read_text(encoding="utf-8")), args.maximo_casos)
        contexto.update(casos=len(casos), modelo=f"{args.proveedor} / {q.MODELOS[args.proveedor]}")
        print(f"Generando pruebas para {len(casos)} casos de API con {contexto['modelo']}...")
        cliente, _ = q.crear_cliente(args.proveedor)
        try:
            generado = generar_pruebas(cliente, args.proveedor, args.historia.read_text(encoding="utf-8"), casos, especificacion)
        except q.CuotaDiariaAgotada as e:
            print(f"\n[CUOTA DIARIA AGOTADA] {e}")
            return 1
        except PruebasRechazadas as e:
            print(f"\n[RECHAZADO] {e}")
            return 1
        contexto["notas"] = generado["notas"]
        archivo_texto = armar_archivo(generado["codigo"])
        destino.mkdir(parents=True, exist_ok=True)
        archivo = destino / "pruebas_generadas.py"
        archivo.write_text(archivo_texto, encoding="utf-8")
        (destino / "generacion.json").write_text(json.dumps({k: v for k, v in generado.items() if k != "codigo"}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Código aceptado en {generado['intentos']} intento(s); tokens: {generado['_uso_tokens']}")

    print("Ejecutando las pruebas contra la versión correcta y contra cada variante con un error...")
    try:
        evaluacion = evaluar_errores(archivo)
    except RuntimeError as e:
        print(f"\n[ERROR] {e}")
        return 1
    (destino / "evaluacion.json").write_text(json.dumps(evaluacion, ensure_ascii=False, indent=2), encoding="utf-8")
    imprimir_resumen(evaluacion)

    defectos = None
    if args.informe_ia and evaluacion["fallas_build_completa"]:
        if cliente is None:
            cliente, _ = q.crear_cliente(args.proveedor)
        print("Redactando los defectos con el modelo...")
        try:
            defectos = redactar_defectos(cliente, args.proveedor, evaluacion["fallas_build_completa"], archivo_texto, especificacion)
        except q.CuotaDiariaAgotada as e:
            print(f"[CUOTA DIARIA AGOTADA] {e}\nSe genera el informe sin la redacción del modelo.")
    informe = destino / "informe.md"
    informe.write_text(generar_informe(evaluacion, contexto, defectos), encoding="utf-8")
    print(f"\nResultados en: {destino}\nInforme: {informe}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
