"""Carga de claves desde .env y archivos de configuración del repositorio."""

import pytest
from conftest import RAIZ

import qa_agent as q


@pytest.fixture
def entorno_limpio(monkeypatch):
    for nombre in ("PRUEBA_A", "PRUEBA_B", "PRUEBA_C", "PRUEBA_D", "PRUEBA_E"):
        monkeypatch.delenv(nombre, raising=False)
    monkeypatch.delenv("QA_IGNORAR_ENV", raising=False)  # estas pruebas sí quieren leer el archivo
    return monkeypatch


def escribir(tmp_path, texto):
    ruta = tmp_path / ".env"
    ruta.write_text(texto, encoding="utf-8")
    return ruta


def test_lee_variables_con_comillas_comentarios_y_export(tmp_path, entorno_limpio):
    q.cargar_env(escribir(tmp_path, '# comentario\n\nPRUEBA_A=uno\nPRUEBA_B="dos con espacios"\nexport PRUEBA_C=\'tres\'\nlinea sin igual\n'))
    import os
    assert (os.environ["PRUEBA_A"], os.environ["PRUEBA_B"], os.environ["PRUEBA_C"]) == ("uno", "dos con espacios", "tres")


def test_no_pisa_una_variable_que_ya_existe(tmp_path, entorno_limpio):
    entorno_limpio.setenv("PRUEBA_A", "del-entorno")
    q.cargar_env(escribir(tmp_path, "PRUEBA_A=del-archivo\nPRUEBA_D=nueva"))
    import os
    assert os.environ["PRUEBA_A"] == "del-entorno" and os.environ["PRUEBA_D"] == "nueva"


def test_un_valor_con_signo_igual_se_conserva_entero(tmp_path, entorno_limpio):
    q.cargar_env(escribir(tmp_path, "PRUEBA_E=abc=def=="))
    import os
    assert os.environ["PRUEBA_E"] == "abc=def=="


def test_si_no_hay_archivo_no_falla(tmp_path):
    q.cargar_env(tmp_path / "no_existe.env")


def test_se_puede_desactivar_para_las_pruebas(tmp_path, entorno_limpio):
    entorno_limpio.setenv("QA_IGNORAR_ENV", "1")
    q.cargar_env(escribir(tmp_path, "PRUEBA_A=no-deberia-cargarse"))
    import os
    assert "PRUEBA_A" not in os.environ


# ----------------------------------------------------------------------------- el repositorio
def test_el_archivo_de_ejemplo_no_trae_claves_y_env_esta_ignorado():
    ejemplo = (RAIZ / ".env.example").read_text(encoding="utf-8")
    for linea in ejemplo.splitlines():
        if linea.startswith("GEMINI_API_KEY=") or linea.startswith("ANTHROPIC_API_KEY="):
            assert linea.split("=", 1)[1].strip() == "", "el ejemplo no debe contener claves reales"
    assert ".env" in (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()


def test_hay_una_licencia():
    assert "MIT License" in (RAIZ / "LICENSE").read_text(encoding="utf-8")


# ----------------------------------------------------------------------------- lo que el repositorio necesita para funcionar
def test_ningun_archivo_necesario_esta_oculto_por_gitignore():
    """Lección aprendida: el patrón 'resultados/' también ignoraba demo/resultados/, y como en la máquina de quien
    desarrolla los archivos existían, las pruebas pasaban localmente pero fallaban en GitHub (y la demo salía vacía)."""
    import shutil
    import subprocess

    if shutil.which("git") is None or not (RAIZ / ".git").exists():
        pytest.skip("no es un repositorio git")
    necesarios = [p for carpeta in ("demo", "demo_bugs/ejemplo", "evaluacion/historias", "evaluacion/esperados", "prompts", "historias")
                  for p in (RAIZ / carpeta).rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    assert necesarios, "no se encontraron archivos para revisar"
    ignorados = subprocess.run(["git", "check-ignore", "--stdin"], cwd=RAIZ, input="\n".join(str(p.relative_to(RAIZ)) for p in necesarios),
                               capture_output=True, text=True, encoding="utf-8").stdout.split()
    assert not ignorados, f"estos archivos son necesarios pero git los ignora y no se subirían: {ignorados}"
