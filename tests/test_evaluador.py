"""El evaluador: búsqueda de palabras clave, puntaje, validez del conjunto y flujo completo con un agente simulado."""

import json

import pytest
from conftest import hacer_caso

import evaluar as E
import qa_agent as q


# ----------------------------------------------------------------------------- palabras clave
@pytest.mark.parametrize("fragmento, texto, esperado", [
    ("bloque", "la cuenta se bloquea", True),            # fragmento largo: coincide como parte de una palabra
    ("Contraseña", "contrasena incorrecta", True),        # ignora tildes y mayúsculas
    ("ip", "bloqueo por direccion ip", True),             # corto (3 letras o menos): palabra completa
    ("ip", "tipo de caso", False),                        # ...y no dentro de otra palabra
    ("=autor", "el autor del comentario", True),          # "=": palabra completa a la fuerza
    ("=autor", "usuario autorizado", False),
    ("4", "4 intentos", True), ("4", "14 intentos", False),   # los números no coinciden dentro de otros
    ("50", "cantidad: 50", True),
])
def test_coincidencia_de_fragmentos(fragmento, texto, esperado):
    assert E._coincide(fragmento, E.normalizar(texto)) is esperado


def test_una_alternativa_exige_todos_sus_fragmentos_y_el_item_acepta_cualquiera():
    item = {"buscar": [["cupon", "vencido"], ["expirado"]]}
    assert E.buscar_item(item, [("C1", "cupon valido")]) is None
    assert E.buscar_item(item, [("C1", "cupon vencido")]) == "C1"
    assert E.buscar_item(item, [("C1", "el codigo esta expirado")]) == "C1"


# ----------------------------------------------------------------------------- el conjunto de evaluación
def test_el_conjunto_de_evaluacion_es_valido():
    assert E.validar_conjunto() == []


def test_hay_15_historias_con_su_lista_de_esperados():
    nombres = E.listar_historias()
    assert len(nombres) == 15 and all((E.ESPERADOS_DIR / f"{n}.json").exists() for n in nombres)
    assert {E.cargar_esperado(n)["tipo_historia"] for n in nombres} == {"web", "api", "ambigua"}


def perfecto(esperado):
    """Un resultado construido con las propias palabras clave del esperado."""
    casos, ambs = [], []
    for it in esperado["items"]:
        texto = " ".join(f.lstrip("=") for f in it["buscar"][0])
        (casos if it["clase"] == "caso" else ambs).append(texto)
    return {"casos": [hacer_caso(f"C{i}", titulo=t) for i, t in enumerate(casos)], "ambiguedades": [{"pregunta": t, "impacto": ""} for t in ambs]}


@pytest.mark.parametrize("nombre", E.listar_historias())
def test_un_resultado_perfecto_saca_100_y_uno_vacio_saca_0(nombre):
    esperado = E.cargar_esperado(nombre)
    assert E.puntuar(perfecto(esperado), esperado)["puntaje"] == 100.0
    assert E.puntuar({"casos": [], "ambiguedades": []}, esperado)["puntaje"] == 0.0


def test_el_puntaje_pondera_por_importancia():
    esperado = {"items": [
        {"id": "1", "clase": "caso", "importancia": "critica", "descripcion": "a", "buscar": [["alfa"]]},
        {"id": "2", "clase": "caso", "importancia": "deseable", "descripcion": "b", "buscar": [["beta"]]}]}
    solo_critico = {"casos": [hacer_caso(titulo="alfa")], "ambiguedades": []}
    solo_deseable = {"casos": [hacer_caso(titulo="beta")], "ambiguedades": []}
    assert E.puntuar(solo_critico, esperado)["puntaje"] == 75.0     # pesa 3 de 4
    assert E.puntuar(solo_deseable, esperado)["puntaje"] == 25.0    # pesa 1 de 4


def test_las_ambiguedades_se_buscan_solo_en_la_pregunta_no_en_el_impacto():
    esperado = {"items": [{"id": "1", "clase": "ambiguedad", "importancia": "critica", "descripcion": "x", "buscar": [["zona horaria"]]}]}
    en_impacto = {"casos": [], "ambiguedades": [{"pregunta": "¿Algo?", "impacto": "puede fallar por zona horaria"}]}
    en_pregunta = {"casos": [], "ambiguedades": [{"pregunta": "¿Qué zona horaria se usa?", "impacto": ""}]}
    assert E.puntuar(en_impacto, esperado)["puntaje"] == 0.0 and E.puntuar(en_pregunta, esperado)["puntaje"] == 100.0


def test_marca_cuando_una_historia_ambigua_excede_el_maximo_de_casos():
    esperado = {"maximo_casos": 2, "items": [{"id": "1", "clase": "caso", "importancia": "critica", "descripcion": "x", "buscar": [["a"]]}]}
    p = E.puntuar({"casos": [hacer_caso(f"C{i}") for i in range(3)], "ambiguedades": []}, esperado)
    assert p["excede_maximo"] is True


def test_las_plantillas_cuentan_como_deteccion():
    esperado = {"items": [{"id": "1", "clase": "caso", "importancia": "critica", "descripcion": "x", "buscar": [["xss"]]}]}
    resultado = {"casos": [hacer_caso(titulo="Correo: intento de XSS", origen="plantilla")], "ambiguedades": []}
    assert E.puntuar(resultado, esperado)["puntaje"] == 100.0


def test_validar_conjunto_detecta_un_esperado_mal_formado(monkeypatch, tmp_path):
    (tmp_path / "historias").mkdir(); (tmp_path / "esperados").mkdir()
    (tmp_path / "historias" / "X01.md").write_text("# h", encoding="utf-8")
    (tmp_path / "esperados" / "X01.json").write_text(json.dumps({"tipo_historia": "rara", "items": [
        {"id": "a", "clase": "mala", "importancia": "x", "buscar": []}, {"id": "a", "clase": "caso", "importancia": "critica", "buscar": [["ok"]]}]}), encoding="utf-8")
    monkeypatch.setattr(E, "HISTORIAS_DIR", tmp_path / "historias")
    monkeypatch.setattr(E, "ESPERADOS_DIR", tmp_path / "esperados")
    problemas = " | ".join(E.validar_conjunto())
    for esperado in ("tipo_historia", "repetidos", "clase inválida", "importancia inválida", "'buscar'"):
        assert esperado in problemas


# ----------------------------------------------------------------------------- flujo completo con agente simulado
@pytest.fixture
def entorno(monkeypatch, tmp_path):
    monkeypatch.setattr(E, "RESULTADOS_DIR", tmp_path / "resultados")
    monkeypatch.setattr(E, "REPORTES_DIR", tmp_path / "reportes")
    monkeypatch.setattr(E.q, "crear_cliente", lambda p: (object(), (Exception,)))
    estado = {"llamadas": 0, "falla_en": None}

    def agente(cliente, historia, proveedor, modo):
        estado["llamadas"] += 1
        if estado["falla_en"] == estado["llamadas"]:
            raise q.CuotaDiariaAgotada("Se agotó la cuota diaria; se restablece en 15h")
        nombre = next(n for n in E.listar_historias() if (E.HISTORIAS_DIR / f"{n}.md").read_text(encoding="utf-8") == historia)
        res = perfecto(E.cargar_esperado(nombre))
        res["_uso_tokens"] = {"entrada": 1, "salida": 100}
        return res

    monkeypatch.setattr(E.q, "analizar_historia", agente)
    return estado, tmp_path


def correr(*argumentos, monkeypatch):
    monkeypatch.setattr("sys.argv", ["evaluar.py", "--pausa", "0", *argumentos])
    return E.main()


def test_medicion_completa_genera_puntaje_y_reporte(entorno, monkeypatch):
    estado, tmp = entorno
    assert correr("--etiqueta", "t", "-n", "2", "--solo", "E01,E13", monkeypatch=monkeypatch) == 0
    carpeta = next((tmp / "resultados").iterdir())
    assert estado["llamadas"] == 4 and len(list((carpeta / "crudo").glob("*.json"))) == 4
    puntaje = json.loads((carpeta / "puntaje.json").read_text(encoding="utf-8"))
    assert puntaje["global"]["puntaje"] == 100.0 and puntaje["config"]["repeticiones"] == 2
    assert "Puntaje global" in next((tmp / "reportes").iterdir()).read_text(encoding="utf-8")


def test_reanudar_no_repite_llamadas(entorno, monkeypatch):
    estado, tmp = entorno
    correr("--etiqueta", "t", "-n", "1", "--solo", "E01,E02", monkeypatch=monkeypatch)
    carpeta = next((tmp / "resultados").iterdir())
    antes = estado["llamadas"]
    correr("--etiqueta", "t", "-n", "1", "--solo", "E01,E02", "--carpeta", str(carpeta), monkeypatch=monkeypatch)
    assert estado["llamadas"] == antes


def test_repuntuar_no_llama_a_la_api(entorno, monkeypatch):
    estado, tmp = entorno
    correr("--etiqueta", "t", "-n", "1", "--solo", "E01", monkeypatch=monkeypatch)
    carpeta = next((tmp / "resultados").iterdir())
    antes = estado["llamadas"]
    correr("--puntuar", str(carpeta), "--solo", "E01", monkeypatch=monkeypatch)
    assert estado["llamadas"] == antes
    assert "reevaluado" in json.loads((carpeta / "puntaje.json").read_text(encoding="utf-8"))["config"]


def test_la_cuota_diaria_corta_la_medicion_y_la_marca_incompleta(entorno, monkeypatch, capsys):
    estado, tmp = entorno
    estado["falla_en"] = 3
    correr("--etiqueta", "t", "-n", "2", "--solo", "E01,E02,E03", monkeypatch=monkeypatch)
    salida = capsys.readouterr().out
    assert estado["llamadas"] == 3                       # se detuvo: no siguió llamando
    assert "CUOTA DIARIA AGOTADA" in salida and "--carpeta" in salida
    assert "Medición incompleta" in next((tmp / "reportes").iterdir()).read_text(encoding="utf-8")


def test_si_la_primera_solicitud_ya_falla_no_queda_basura_ni_se_intenta_puntuar(entorno, monkeypatch, capsys):
    estado, tmp = entorno
    estado["falla_en"] = 1
    assert correr("--etiqueta", "t", "-n", "1", "--solo", "E01,E02", monkeypatch=monkeypatch) == 1
    salida = capsys.readouterr().out
    assert estado["llamadas"] == 1 and "nada que puntuar" in salida and "No hay resultados crudos" not in salida
    assert not list((tmp / "resultados").iterdir())          # la carpeta vacía se borró
    assert not (tmp / "reportes").exists() or not list((tmp / "reportes").iterdir())


def test_comparar_dos_mediciones_muestra_la_diferencia(entorno, monkeypatch, capsys):
    estado, tmp = entorno
    correr("--etiqueta", "A", "-n", "1", "--solo", "E01", monkeypatch=monkeypatch)
    carpeta_a = next((tmp / "resultados").iterdir())
    puntaje = json.loads((carpeta_a / "puntaje.json").read_text(encoding="utf-8"))
    peor = json.loads(json.dumps(puntaje))
    peor["config"]["etiqueta"] = "peor"
    peor["global"]["puntaje"] = 60.0
    peor["por_historia"]["E01_registro_usuario"]["puntaje"] = 60.0
    carpeta_b = tmp / "resultados" / "b"
    carpeta_b.mkdir()
    (carpeta_b / "puntaje.json").write_text(json.dumps(peor), encoding="utf-8")
    capsys.readouterr()
    correr("--comparar", str(carpeta_a), str(carpeta_b), monkeypatch=monkeypatch)
    assert "-40.0" in capsys.readouterr().out.replace("−", "-")


# ----------------------------------------------------------------------------- repartir una medición en varios días
def test_el_maximo_de_llamadas_corta_la_sesion_y_se_reanuda_sin_repetir(entorno, monkeypatch, capsys):
    estado, tmp = entorno
    carpeta = tmp / "medicion"
    comun = ("--etiqueta", "t", "-n", "2", "--solo", "E01,E02,E03", "--carpeta", str(carpeta), "--max-llamadas", "2")

    correr(*comun, monkeypatch=monkeypatch)
    assert estado["llamadas"] == 2 and len(list((carpeta / "crudo").glob("*.json"))) == 2
    salida = capsys.readouterr().out
    assert "máximo de 2 solicitudes" in salida and "MEDICIÓN PARCIAL: 2 de 6" in salida

    correr(*comun, monkeypatch=monkeypatch)                                   # al día siguiente
    correr(*comun, monkeypatch=monkeypatch)
    assert estado["llamadas"] == 6 and len(list((carpeta / "crudo").glob("*.json"))) == 6      # ninguna repetida
    assert "MEDICIÓN PARCIAL" not in capsys.readouterr().out.split("máximo de 2 solicitudes")[-1].split("Puntaje global")[-1]


def test_la_medicion_parcial_se_marca_en_el_puntaje_y_en_el_reporte(entorno, monkeypatch):
    estado, tmp = entorno
    correr("--etiqueta", "t", "-n", "2", "--solo", "E01,E02", "--max-llamadas", "1", monkeypatch=monkeypatch)
    carpeta = next((tmp / "resultados").iterdir())
    assert json.loads((carpeta / "puntaje.json").read_text(encoding="utf-8"))["global"]["corridas"] == {"completadas": 1, "esperadas": 4}
    assert "**Medición parcial:** 1 de 4 corridas" in next((tmp / "reportes").iterdir()).read_text(encoding="utf-8")


def test_comparar_avisa_si_alguna_medicion_esta_incompleta(entorno, monkeypatch, capsys):
    estado, tmp = entorno
    correr("--etiqueta", "A", "-n", "1", "--solo", "E01,E02", monkeypatch=monkeypatch)
    carpeta_a = next((tmp / "resultados").iterdir())
    correr("--etiqueta", "B", "-n", "2", "--solo", "E01,E02", "--max-llamadas", "1", monkeypatch=monkeypatch)
    carpeta_b = [c for c in (tmp / "resultados").iterdir() if c != carpeta_a][0]
    capsys.readouterr()
    correr("--comparar", str(carpeta_a), str(carpeta_b), monkeypatch=monkeypatch)
    salida = capsys.readouterr().out
    assert "la medición B está incompleta (1 de 4 corridas)" in salida and "la medición A está incompleta" not in salida


def test_no_vistas_deja_solo_las_historias_que_no_se_vieron_al_disenar_el_cambio(monkeypatch, capsys):
    correr("--dry-run", "--no-vistas", "-n", "3", "--max-llamadas", "10", monkeypatch=monkeypatch)
    salida = capsys.readouterr().out
    assert "10 historias" in salida and "Llamadas a la API: 30 (máximo 10 por sesión)" in salida
    correr("--dry-run", "--no-vistas", "--solo", "E01,E05", monkeypatch=monkeypatch)       # E01 se vio, E05 no
    assert "1 historias" in capsys.readouterr().out
