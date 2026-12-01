"""Evaluador del agente QA (Fase 3).

Corre el agente sobre el conjunto de historias de `evaluacion/historias/`, compara lo que genera
con lo que un buen QA debería detectar (`evaluacion/esperados/`) y calcula un puntaje.
Es código normal, sin IA: cada ítem esperado se busca con grupos de palabras clave.

Uso:
    python evaluar.py --dry-run                              # valida el conjunto, no llama a la API
    python evaluar.py --etiqueta base                        # 3 repeticiones por historia (por defecto)
    python evaluar.py --etiqueta rapida -n 1 --solo E01,E07  # una prueba rápida de 2 historias
    python evaluar.py --puntuar evaluacion/resultados/<carpeta>   # re-puntuar sin gastar tokens
    python evaluar.py --comparar <carpeta_A> <carpeta_B>     # "antes vs ahora"

Sintaxis de `buscar` en los archivos esperados: lista de alternativas (basta una); cada alternativa
es una lista de fragmentos que deben aparecer TODOS en el mismo caso. Se ignoran tildes y mayúsculas.
Un fragmento de 3 letras o menos, o que empieza con "=", debe aparecer como palabra completa.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

import qa_agent as q

RAIZ = Path(__file__).parent
EVAL_DIR = RAIZ / "evaluacion"
HISTORIAS_DIR = EVAL_DIR / "historias"
ESPERADOS_DIR = EVAL_DIR / "esperados"
RESULTADOS_DIR = EVAL_DIR / "resultados"  # salidas crudas (no se versionan)
REPORTES_DIR = EVAL_DIR / "reportes"  # reportes resumidos (sí se versionan)

PESOS = {"critica": 3, "importante": 2, "deseable": 1}
CLASES = ("caso", "ambiguedad")
TIPOS_HISTORIA = ("web", "api", "ambigua")


# ----------------------------------------------------------------------------- búsqueda de palabras clave
def normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")


def _coincide(fragmento: str, texto: str) -> bool:
    f = normalizar(fragmento)
    if f.startswith("="):
        return re.search(rf"(?<!\w){re.escape(f[1:])}(?!\w)", texto) is not None
    if len(f) <= 3:
        return re.search(rf"(?<!\w){re.escape(f)}(?!\w)", texto) is not None
    return f in texto


def _alternativa_ok(alternativa: list[str], texto: str) -> bool:
    return all(_coincide(f, texto) for f in alternativa)


def buscar_item(item: dict, textos: list[tuple[str, str]]) -> str | None:
    """Devuelve el identificador del primer texto que cumple alguna alternativa, o None."""
    for ident, texto in textos:
        if any(_alternativa_ok(alt, texto) for alt in item["buscar"]):
            return ident
    return None


def texto_caso(c: dict) -> str:
    partes = [c.get("titulo", ""), c.get("precondiciones", ""), " ".join(c.get("pasos", [])),
              c.get("datos_prueba", ""), c.get("resultado_esperado", ""), c.get("criterio_relacionado", "")]
    return normalizar(" ".join(str(p) for p in partes))


def texto_ambiguedad(a: dict) -> str:
    # Solo la pregunta: el "impacto" suele repetir palabras genéricas (riesgo, seguridad...) y daría falsos positivos.
    return normalizar(str(a.get("pregunta", "")))


# ----------------------------------------------------------------------------- puntuación
def _porcentaje(detectado: float, total: float) -> float | None:
    return round(100 * detectado / total, 1) if total else None


def puntuar(resultado: dict, esperado: dict, historia: str = "") -> dict:
    casos = [(c.get("id", "?"), texto_caso(c)) for c in resultado.get("casos", [])]
    ambs = [(f"A{i}", texto_ambiguedad(a)) for i, a in enumerate(resultado.get("ambiguedades", []), 1)]
    items = []
    for it in esperado["items"]:
        evidencia = buscar_item(it, casos if it["clase"] == "caso" else ambs)
        items.append({"id": it["id"], "clase": it["clase"], "importancia": it["importancia"],
                      "descripcion": it["descripcion"], "detectado": evidencia is not None, "evidencia": evidencia})

    def ponderado(filtro) -> float | None:
        sel = [i for i in items if filtro(i)]
        return _porcentaje(sum(PESOS[i["importancia"]] for i in sel if i["detectado"]),
                           sum(PESOS[i["importancia"]] for i in sel))

    n_casos = len(resultado.get("casos", []))
    n_plantilla = sum(1 for c in resultado.get("casos", []) if c.get("origen") == "plantilla")
    maximo = esperado.get("maximo_casos")
    return {
        "puntaje": ponderado(lambda i: True),
        "puntaje_casos": ponderado(lambda i: i["clase"] == "caso"),
        "puntaje_ambiguedades": ponderado(lambda i: i["clase"] == "ambiguedad"),
        "items": items,
        "n_casos": n_casos,
        "n_plantilla": n_plantilla,
        "n_ia": n_casos - n_plantilla,
        "n_ambiguedades": len(resultado.get("ambiguedades", [])),
        "avisos_inventados": len(q.datos_inventados(resultado, historia)) if historia else 0,
        "excede_maximo": bool(maximo and n_casos > maximo),
        "tokens_salida": resultado.get("_uso_tokens", {}).get("salida", 0),
        "tiempo_min": q.tiempo_total(resultado.get("casos", [])),
        "texto_corrupto": bool(resultado.get("_texto_corrupto")),
    }


def _media(valores: list) -> float | None:
    valores = [v for v in valores if v is not None]
    return round(statistics.mean(valores), 1) if valores else None


def historias_vistas() -> set[str]:
    """Historias que se vieron al diseñar un cambio (evaluacion/calibracion.json). Una mejora solo es creíble
    si también aparece en las NO vistas: así se evita memorizar el examen."""
    ruta = EVAL_DIR / "calibracion.json"
    return set(json.loads(ruta.read_text(encoding="utf-8")).get("historias_vistas", [])) if ruta.exists() else set()


def _por_grupo(por_historia: dict) -> dict:
    vistas = historias_vistas()
    grupos = {}
    for nombre, etiqueta in (("vistas", True), ("no_vistas", False)):
        hs = [h for n, h in por_historia.items() if (n in vistas) is etiqueta]
        if hs and vistas:
            grupos[nombre] = {"historias": len(hs), "puntaje": _media([h["puntaje"] for h in hs]),
                              "puntaje_casos": _media([h["puntaje_casos"] for h in hs]),
                              "puntaje_ambiguedades": _media([h["puntaje_ambiguedades"] for h in hs])}
    return grupos


def resumir(registros: list[dict], config: dict, esperadas: int | None = None) -> dict:
    """registros: [{historia, tipo, run, puntuacion}] solo de corridas exitosas."""
    por_historia: dict[str, dict] = {}
    for nombre in sorted({r["historia"] for r in registros}):
        rs = [r for r in registros if r["historia"] == nombre]
        punt = [r["puntuacion"] for r in rs]
        tasas: dict[str, dict] = {}
        for it in punt[0]["items"]:
            detectados = sum(1 for p in punt for i in p["items"] if i["id"] == it["id"] and i["detectado"])
            tasas[it["id"]] = {"tasa": round(detectados / len(punt), 2), "clase": it["clase"],
                               "importancia": it["importancia"], "descripcion": it["descripcion"]}
        por_historia[nombre] = {
            "tipo": rs[0]["tipo"], "corridas": len(punt),
            "puntaje": _media([p["puntaje"] for p in punt]),
            "puntaje_min": min(p["puntaje"] for p in punt), "puntaje_max": max(p["puntaje"] for p in punt),
            "puntaje_casos": _media([p["puntaje_casos"] for p in punt]),
            "puntaje_ambiguedades": _media([p["puntaje_ambiguedades"] for p in punt]),
            "casos": _media([p["n_casos"] for p in punt]), "casos_ia": _media([p["n_ia"] for p in punt]),
            "avisos_inventados": _media([p["avisos_inventados"] for p in punt]),
            "excede_maximo": sum(1 for p in punt if p["excede_maximo"]),
            "tokens_salida": _media([p["tokens_salida"] for p in punt]),
            "tiempo_min": _media([p.get("tiempo_min", 0) for p in punt]),
            "items": tasas,
        }
    h = list(por_historia.values())
    por_tipo = {}
    for tipo in TIPOS_HISTORIA:
        hs = [x for x in h if x["tipo"] == tipo]
        if hs:
            por_tipo[tipo] = {"historias": len(hs), "puntaje": _media([x["puntaje"] for x in hs])}
    todos = [i for x in h for i in x["items"].values()]
    return {
        "config": config,
        "global": {
            "puntaje": _media([x["puntaje"] for x in h]),
            "puntaje_casos": _media([x["puntaje_casos"] for x in h]),
            "puntaje_ambiguedades": _media([x["puntaje_ambiguedades"] for x in h]),
            "casos": _media([x["casos"] for x in h]),
            "avisos_inventados": _media([x["avisos_inventados"] for x in h]),
            "tokens_salida": _media([x["tokens_salida"] for x in h]),
            "tiempo_min": _media([x.get("tiempo_min") for x in h]),
            "corridas": {"completadas": len(registros), "esperadas": esperadas or len(registros)},
            "items_inestables": sum(1 for i in todos if 0 < i["tasa"] < 1),
            "items_nunca": sum(1 for i in todos if i["tasa"] == 0),
            "items_total": len(todos),
        },
        "por_tipo": por_tipo,
        "por_grupo": _por_grupo(por_historia),
        "por_historia": por_historia,
    }


# ----------------------------------------------------------------------------- conjunto de evaluación
def cargar_esperado(nombre: str) -> dict:
    return json.loads((ESPERADOS_DIR / f"{nombre}.json").read_text(encoding="utf-8"))


def listar_historias(solo: list[str] | None = None) -> list[str]:
    nombres = sorted(p.stem for p in HISTORIAS_DIR.glob("*.md"))
    if solo:
        nombres = [n for n in nombres if any(n == s or n.startswith(s + "_") for s in solo)]
    return nombres


def validar_conjunto() -> list[str]:
    """Revisa que cada historia tenga su archivo de esperados y que estos estén bien formados."""
    problemas = []
    historias = {p.stem for p in HISTORIAS_DIR.glob("*.md")}
    esperados = {p.stem for p in ESPERADOS_DIR.glob("*.json")}
    for n in sorted(historias - esperados):
        problemas.append(f"{n}: la historia no tiene archivo de esperados")
    for n in sorted(esperados - historias):
        problemas.append(f"{n}: hay esperados sin historia")
    for n in sorted(historias & esperados):
        try:
            e = cargar_esperado(n)
        except json.JSONDecodeError as ex:
            problemas.append(f"{n}: JSON inválido ({ex})")
            continue
        if e.get("tipo_historia") not in TIPOS_HISTORIA:
            problemas.append(f"{n}: tipo_historia debe ser uno de {TIPOS_HISTORIA}")
        ids = [i.get("id") for i in e.get("items", [])]
        if len(ids) != len(set(ids)):
            problemas.append(f"{n}: ids de ítems repetidos")
        if not e.get("items"):
            problemas.append(f"{n}: no tiene ítems")
        for i in e.get("items", []):
            if i.get("clase") not in CLASES:
                problemas.append(f"{n}/{i.get('id')}: clase inválida")
            if i.get("importancia") not in PESOS:
                problemas.append(f"{n}/{i.get('id')}: importancia inválida")
            b = i.get("buscar")
            if not b or not all(isinstance(a, list) and a and all(isinstance(f, str) and f for f in a) for a in b):
                problemas.append(f"{n}/{i.get('id')}: 'buscar' debe ser una lista de listas de textos no vacíos")
    return problemas


# ----------------------------------------------------------------------------- configuración y reportes
def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _hash_archivos(rutas: list[Path]) -> str:
    h = hashlib.sha1()
    for r in rutas:
        if r.exists():
            h.update(r.read_bytes())
    return h.hexdigest()[:8]


def config_actual(proveedor: str, modo: str, repeticiones: int, etiqueta: str) -> dict:
    extras = q.extras_activos()
    prompts = [q.PROMPT_PATH] + ([q.PROMPT_HIBRIDO_PATH] if modo == "hibrido" else []) + [q.EXTRAS_DIR / f"{e}.md" for e in extras]
    return {
        "etiqueta": etiqueta, "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"), "proveedor": proveedor,
        "modelo": q.MODELOS[proveedor], "modo": modo, "pensamiento": os.getenv("GEMINI_THINKING", "automático"),
        "extras": ", ".join(extras) or "ninguno",
        "repeticiones": repeticiones, "commit": (_git("rev-parse", "--short", "HEAD") or "?")
        + ("+cambios" if _git("status", "--porcelain") else ""),
        "hash_prompt": _hash_archivos(prompts), "hash_plantillas": _hash_archivos([RAIZ / "plantillas.py"]),
    }


def _fmt(v, sufijo: str = "") -> str:
    return "—" if v is None else f"{v}{sufijo}"


def generar_reporte(resumen: dict, fallos: list[str]) -> str:
    c, g = resumen["config"], resumen["global"]
    L = [f"# Evaluación: {c['etiqueta']}", "",
         f"- **Fecha:** {c['fecha']} · **Commit:** `{c['commit']}`",
         f"- **Modelo:** {c['proveedor']} / `{c['modelo']}` · **Modo:** {c['modo']} · **Pensamiento:** {c['pensamiento']} · **Extras de prompt:** {c.get('extras', 'ninguno')}",
         f"- **Repeticiones por historia:** {c['repeticiones']} · **Hash del prompt:** `{c['hash_prompt']}` · "
         f"**Hash de plantillas:** `{c['hash_plantillas']}`", "",
         *(["> **Medición incompleta:** %d corridas fallaron; el puntaje cubre solo las historias que terminaron." % len(fallos), ""] if fallos else []),
         *(["> **Medición parcial:** %d de %d corridas completadas; no se debe comparar hasta completarla." % (
             g["corridas"]["completadas"], g["corridas"]["esperadas"]), ""]
           if g.get("corridas") and g["corridas"]["completadas"] < g["corridas"]["esperadas"] else []),
         "## Puntaje global", "",
         f"**{_fmt(g['puntaje'], ' %')}** de lo que un buen QA debería detectar "
         f"(casos: {_fmt(g['puntaje_casos'], ' %')} · ambigüedades: {_fmt(g['puntaje_ambiguedades'], ' %')}).", "",
         f"- Casos por historia (promedio): {_fmt(g['casos'])} · Tokens de salida (promedio): {_fmt(g['tokens_salida'])}",
         f"- Avisos de datos inventados por corrida (promedio): {_fmt(g['avisos_inventados'])}",
         f"- Tiempo estimado de ejecución por historia (promedio): {q.minutos_a_texto(g['tiempo_min']) if g.get('tiempo_min') else '—'}",
         f"- Ítems detectados de forma inestable (a veces sí, a veces no): {g['items_inestables']} de {g['items_total']}",
         f"- Ítems que nunca se detectaron: {g['items_nunca']} de {g['items_total']}", "",
         "## Por tipo de historia", "", "| Tipo | Historias | Puntaje |", "|---|---|---|"]
    for tipo, d in resumen["por_tipo"].items():
        L.append(f"| {tipo} | {d['historias']} | {_fmt(d['puntaje'], ' %')} |")
    if resumen.get("por_grupo"):
        L += ["", "## Historias vistas y no vistas al diseñar el cambio", "",
              "Una mejora solo es creíble si también aparece en las **no vistas** (evita memorizar el examen).", "",
              "| Grupo | Historias | Puntaje | Casos | Ambigüedades |", "|---|---|---|---|---|"]
        for nombre, d in resumen["por_grupo"].items():
            L.append(f"| {nombre.replace('_', ' ')} | {d['historias']} | {_fmt(d['puntaje'], ' %')} | "
                     f"{_fmt(d['puntaje_casos'], ' %')} | {_fmt(d['puntaje_ambiguedades'], ' %')} |")
    L += ["", "## Por historia", "",
          "| Historia | Puntaje | Rango | Casos | Ambigüedades % | Avisos | Tokens | Tiempo est. |", "|---|---|---|---|---|---|---|---|"]
    for n, h in resumen["por_historia"].items():
        extra = " ⚠ excede el máximo" if h["excede_maximo"] else ""
        L.append(f"| {n} | {_fmt(h['puntaje'], ' %')} | {h['puntaje_min']}–{h['puntaje_max']} | {_fmt(h['casos'])}{extra} "
                 f"| {_fmt(h['puntaje_ambiguedades'], ' %')} | {_fmt(h['avisos_inventados'])} | {_fmt(h['tokens_salida'])} "
                 f"| {q.minutos_a_texto(h['tiempo_min']) if h.get('tiempo_min') else '—'} |")
    nunca = [(n, i, d) for n, h in resumen["por_historia"].items() for i, d in h["items"].items() if d["tasa"] == 0]
    nunca.sort(key=lambda x: -PESOS[x[2]["importancia"]])
    L += ["", "## Lo que el agente nunca detectó", ""]
    L += [f"- **{i}** ({d['importancia']}, {d['clase']}): {d['descripcion']}" for _, i, d in nunca] or ["Nada: se detectó todo al menos una vez."]
    flojos = [(n, i, d) for n, h in resumen["por_historia"].items() for i, d in h["items"].items() if 0 < d["tasa"] < 1]
    flojos.sort(key=lambda x: -PESOS[x[2]["importancia"]])
    L += ["", "## Detecciones inestables", ""]
    L += [f"- **{i}** ({d['importancia']}): {d['descripcion']}: detectado en {round(d['tasa'] * 100)} % de las corridas"
          for _, i, d in flojos] or ["Ninguna."]
    if fallos:
        L += ["", "## Corridas que fallaron", ""] + [f"- {f}" for f in fallos]
    return "\n".join(L) + "\n"


def comparar(a: dict, b: dict) -> str:
    ga, gb = a["global"], b["global"]

    def fila(nombre, va, vb, sufijo=""):
        if va is None or vb is None:
            return f"| {nombre} | {_fmt(va, sufijo)} | {_fmt(vb, sufijo)} | — |"
        return f"| {nombre} | {va}{sufijo} | {vb}{sufijo} | {vb - va:+.1f}{sufijo} |"

    ca, cb = a["config"], b["config"]
    L = [f"# Comparación: {ca['etiqueta']} → {cb['etiqueta']}", "",
         f"- **A:** {ca['fecha']} · `{ca['commit']}` · {ca['modo']} · pensamiento {ca['pensamiento']} · extras: {ca.get('extras', 'ninguno')}",
         f"- **B:** {cb['fecha']} · `{cb['commit']}` · {cb['modo']} · pensamiento {cb['pensamiento']} · extras: {cb.get('extras', 'ninguno')}", "",
         "| Métrica | A | B | Cambio |", "|---|---|---|---|",
         fila("Puntaje global", ga["puntaje"], gb["puntaje"], " %"),
         fila("Puntaje de casos", ga["puntaje_casos"], gb["puntaje_casos"], " %"),
         fila("Puntaje de ambigüedades", ga["puntaje_ambiguedades"], gb["puntaje_ambiguedades"], " %"),
         fila("Casos por historia", ga["casos"], gb["casos"]),
         fila("Tokens de salida", ga["tokens_salida"], gb["tokens_salida"]),
         fila("Avisos de datos inventados", ga["avisos_inventados"], gb["avisos_inventados"]), "",
         ]
    avisos = [f"> **Atención:** la medición {nombre} está incompleta ({c['completadas']} de {c['esperadas']} corridas); "
              "la comparación no es concluyente."
              for nombre, d in (("A", a), ("B", b)) if (c := d["global"].get("corridas")) and c["completadas"] < c["esperadas"]]
    if avisos:
        L = L[:5] + avisos + [""] + L[5:]
    ga_g, gb_g = a.get("por_grupo", {}), b.get("por_grupo", {})
    if ga_g and gb_g:
        L += ["## Historias vistas y no vistas (la mejora creíble es la de las no vistas)", "",
              "| Grupo y métrica | A | B | Cambio |", "|---|---|---|---|"]
        for grupo in ("vistas", "no_vistas"):
            if grupo in ga_g and grupo in gb_g:
                for clave, nombre in (("puntaje", "puntaje"), ("puntaje_ambiguedades", "ambigüedades"), ("puntaje_casos", "casos")):
                    L.append(fila(f"{grupo.replace('_', ' ')}: {nombre}", ga_g[grupo][clave], gb_g[grupo][clave], " %"))
        L.append("")
    L += ["## Por historia", "", "| Historia | A | B | Cambio |", "|---|---|---|---|"]
    for n in sorted(set(a["por_historia"]) & set(b["por_historia"])):
        L.append(fila(n, a["por_historia"][n]["puntaje"], b["por_historia"][n]["puntaje"], " %"))
    mejoran, empeoran = [], []
    for n in sorted(set(a["por_historia"]) & set(b["por_historia"])):
        for i, d in b["por_historia"][n]["items"].items():
            antes = a["por_historia"][n]["items"].get(i)
            if antes and abs(d["tasa"] - antes["tasa"]) >= 0.34:
                (mejoran if d["tasa"] > antes["tasa"] else empeoran).append(
                    f"- **{i}** ({d['importancia']}): {d['descripcion']}: {round(antes['tasa'] * 100)} % → {round(d['tasa'] * 100)} %")
    L += ["", "## Ahora se detecta mejor", ""] + (mejoran or ["Nada relevante."])
    L += ["", "## Ahora se detecta peor", ""] + (empeoran or ["Nada relevante."])
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------- ejecución
def imprimir_seguro(texto: str) -> None:
    """La consola de Windows (cp1252) no soporta algunos símbolos (→, ⚠): se reemplazan en pantalla, nunca fallan."""
    codificacion = sys.stdout.encoding or "utf-8"
    print(texto.encode(codificacion, errors="replace").decode(codificacion))


def _registros_desde_crudo(carpeta: Path, nombres: list[str]) -> tuple[list[dict], list[str]]:
    registros, fallos = [], []
    for nombre in nombres:
        esperado = cargar_esperado(nombre)
        historia = (HISTORIAS_DIR / f"{nombre}.md").read_text(encoding="utf-8")
        for archivo in sorted((carpeta / "crudo").glob(f"{nombre}__r*.json")):
            run = int(archivo.stem.split("__r")[1])
            resultado = json.loads(archivo.read_text(encoding="utf-8"))
            registros.append({"historia": nombre, "tipo": esperado["tipo_historia"], "run": run,
                              "puntuacion": puntuar(resultado, esperado, historia)})
    return registros, fallos


def generar(args: argparse.Namespace, nombres: list[str]) -> Path:
    if not os.getenv(q.CLAVES[args.proveedor]):
        sys.exit(f"Falta la variable de entorno {q.CLAVES[args.proveedor]} (revisa el README).")
    cliente, _ = q.crear_cliente(args.proveedor)
    carpeta = args.carpeta or RESULTADOS_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{args.etiqueta}"
    (carpeta / "crudo").mkdir(parents=True, exist_ok=True)
    fallos: list[str] = []
    total = len(nombres) * args.repeticiones
    hecho = 0
    llamadas = 0
    cortar = False
    for run in range(1, args.repeticiones + 1):
        if cortar:
            break  # por repetición: si se corta, las primeras quedan completas
        for nombre in nombres:
            hecho += 1
            destino = carpeta / "crudo" / f"{nombre}__r{run}.json"
            if destino.exists():
                print(f"[{hecho}/{total}] {nombre} r{run}: ya existe, se omite")
                continue
            if args.max_llamadas and llamadas >= args.max_llamadas:
                print(f"\nSe alcanzó el máximo de {args.max_llamadas} solicitudes de esta sesión. Para continuar (por ejemplo, "
                      "mañana), repite el mismo comando: retoma donde quedó sin repetir llamadas.")
                cortar = True
                break
            historia = (HISTORIAS_DIR / f"{nombre}.md").read_text(encoding="utf-8")
            llamadas += 1
            try:
                resultado = q.analizar_historia(cliente, historia, args.proveedor, args.modo)
            except q.CuotaDiariaAgotada as e:  # reintentar no sirve: se guarda lo avanzado y se corta
                fallos.append(f"{nombre} r{run}: {e}")
                print(f"\n[CUOTA DIARIA AGOTADA] {e}")
                print("Lo avanzado quedó guardado. Para continuar luego sin repetir llamadas:")
                print(f'  python evaluar.py --etiqueta {args.etiqueta} -n {args.repeticiones} --carpeta "{carpeta}"')
                cortar = True
                break
            except Exception as e:  # una historia que falla no debe tumbar toda la medición
                fallos.append(f"{nombre} r{run}: {e}")
                print(f"[{hecho}/{total}] {nombre} r{run}: ERROR {str(e)[:120]}")
                continue
            resultado["_texto_corrupto"] = q.texto_corrupto(resultado)
            destino.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
            p = puntuar(resultado, cargar_esperado(nombre), historia)
            print(f"[{hecho}/{total}] {nombre} r{run}: {p['puntaje']} %  ({p['n_casos']} casos, "
                  f"{p['avisos_inventados']} avisos, {p['tokens_salida']} tokens)")
            time.sleep(args.pausa)
    (carpeta / "fallos.json").write_text(json.dumps(fallos, ensure_ascii=False, indent=2), encoding="utf-8")
    return carpeta


def puntuar_carpeta(carpeta: Path, args: argparse.Namespace, nombres: list[str], reevaluando: bool = False) -> None:
    registros, _ = _registros_desde_crudo(carpeta, nombres)
    if not registros:
        sys.exit(f"No hay resultados crudos en {carpeta / 'crudo'}")
    fallos_previos = json.loads((carpeta / "fallos.json").read_text(encoding="utf-8")) if (carpeta / "fallos.json").exists() else []
    config_previa = json.loads((carpeta / "puntaje.json").read_text(encoding="utf-8"))["config"] if (carpeta / "puntaje.json").exists() else {}
    config = config_actual(args.proveedor, args.modo, max(r["run"] for r in registros), args.etiqueta)
    if config_previa:  # al re-puntuar se conserva la configuración con la que SE GENERÓ
        config = {**config_previa, "reevaluado": config["fecha"], "commit_evaluador": config["commit"]} if reevaluando else config_previa
    resumen = resumir(registros, config, esperadas=len(nombres) * int(config.get("repeticiones") or 1))
    (carpeta / "puntaje.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")
    REPORTES_DIR.mkdir(parents=True, exist_ok=True)
    ruta = REPORTES_DIR / f"{carpeta.name}.md"
    ruta.write_text(generar_reporte(resumen, fallos_previos), encoding="utf-8")
    g = resumen["global"]
    corridas = g.get("corridas", {})
    if corridas.get("completadas", 0) < corridas.get("esperadas", 0):
        print(f"\nMEDICIÓN PARCIAL: {corridas['completadas']} de {corridas['esperadas']} corridas. "
              "No compares todavía: espera a completarla.")
    print(f"\nPuntaje global: {g['puntaje']} %  (casos {g['puntaje_casos']} % · ambigüedades {g['puntaje_ambiguedades']} %)")
    print(f"Ítems inestables: {g['items_inestables']} · nunca detectados: {g['items_nunca']} de {g['items_total']}")
    if fallos_previos:
        print(f"ATENCIÓN: medición incompleta, {len(fallos_previos)} corridas fallaron (detalle en el reporte).")
    print(f"Reporte: {ruta}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Evaluador del agente QA")
    ap.add_argument("--etiqueta", default="medicion", help="Nombre de esta medición (ej. base, thinking1024)")
    ap.add_argument("-n", "--repeticiones", type=int, default=3, help="Veces que corre cada historia (por defecto 3)")
    ap.add_argument("--proveedor", choices=q.PROVEEDORES, default="gemini")
    ap.add_argument("--modo", choices=q.MODOS, default="hibrido")
    ap.add_argument("--solo", help="Solo estas historias, separadas por coma (ej. E01,E07)")
    ap.add_argument("--pausa", type=float, default=2.0, help="Segundos de espera entre llamadas")
    ap.add_argument("--carpeta", type=Path, help="Reanudar en una carpeta de resultados existente")
    ap.add_argument("--puntuar", type=Path, help="Re-puntuar una carpeta ya generada, sin llamar a la API")
    ap.add_argument("--comparar", nargs=2, type=Path, metavar=("A", "B"), help="Comparar dos mediciones")
    ap.add_argument("--dry-run", action="store_true", help="Valida el conjunto sin llamar a la API")
    ap.add_argument("--extras", help="Variantes del prompt a probar (archivos de prompts/extras/, separados por coma)")
    ap.add_argument("--max-llamadas", type=int, help="Máximo de solicitudes a la API en esta sesión (para repartir una medición "
                                                     "grande entre varios días en la capa gratuita)")
    ap.add_argument("--no-vistas", action="store_true", help="Solo las historias que NO se vieron al diseñar un cambio (calibracion.json)")
    args = ap.parse_args()
    if args.extras is not None:
        os.environ["QA_EXTRAS"] = args.extras

    if args.comparar:
        a, b = (json.loads((c / "puntaje.json").read_text(encoding="utf-8")) for c in args.comparar)
        texto = comparar(a, b)
        imprimir_seguro(texto)
        REPORTES_DIR.mkdir(parents=True, exist_ok=True)
        (REPORTES_DIR / f"comparacion_{args.comparar[0].name}__vs__{args.comparar[1].name}.md").write_text(texto, encoding="utf-8")
        return 0

    problemas = validar_conjunto()
    nombres = listar_historias(args.solo.split(",") if args.solo else None)
    if args.no_vistas:
        vistas = historias_vistas()
        nombres = [n for n in nombres if n not in vistas]
    if args.dry_run:
        items = sum(len(cargar_esperado(n)["items"]) for n in nombres if (ESPERADOS_DIR / f"{n}.json").exists())
        print(f"{len(nombres)} historias, {items} ítems esperados. Llamadas a la API: {len(nombres) * args.repeticiones}"
              + (f" (máximo {args.max_llamadas} por sesión)" if args.max_llamadas else "") + ".")
        for p in problemas:
            print(f"  [PROBLEMA] {p}")
        print("Conjunto válido." if not problemas else f"{len(problemas)} problemas.")
        return 1 if problemas else 0
    if problemas:
        print("El conjunto de evaluación tiene problemas (usa --dry-run para verlos):", *problemas[:5], sep="\n  ")
        return 1
    if not nombres:
        print("No hay historias que evaluar.")
        return 1

    if args.puntuar:
        puntuar_carpeta(args.puntuar, args, nombres, reevaluando=True)
        return 0
    carpeta = generar(args, nombres)
    if not any((carpeta / "crudo").glob("*.json")):
        print("\nNo se completó ninguna solicitud, así que no hay nada que puntuar.")
        if args.carpeta is None:  # carpeta recién creada y vacía: no dejar basura
            shutil.rmtree(carpeta, ignore_errors=True)
        return 1
    # La configuración se guarda al generar, para que --puntuar la conserve
    (carpeta / "puntaje.json").write_text(
        json.dumps({"config": config_actual(args.proveedor, args.modo, args.repeticiones, args.etiqueta)}, ensure_ascii=False),
        encoding="utf-8")
    puntuar_carpeta(carpeta, args, nombres)
    return 0


if __name__ == "__main__":
    sys.exit(main())
