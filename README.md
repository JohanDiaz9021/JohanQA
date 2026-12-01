# Agente QA

![Pruebas](https://github.com/JohanDiaz9021/JohanQA/actions/workflows/pruebas.yml/badge.svg)

Recibe una historia de usuario y genera casos de prueba (API y web) con
ambigüedades, supuestos y prioridades. Los resultados salen en JSON y en CSV
(se abre directo en Excel). La IA propone y una persona revisa y decide.

## Estructura

```
JohanQA/
├── prompts/
│   ├── qa_system_prompt.md   ← el "cerebro": aquí entrenas al agente
│   └── modo_hibrido.md       ← reglas extra del modo híbrido
├── historias/                ← historias de prueba (agrega las tuyas)
├── resultados/               ← cada ejecución crea una carpeta con fecha, proveedor y modo
├── qa_agent.py               ← el script
├── plantillas.py             ← casos genéricos generados con código (sin IA)
├── app.py                    ← interfaz web (Streamlit)
├── exportar.py               ← exportación a Excel con formato
├── BITACORA.md               ← experimentos y aprendizajes
└── requirements.txt
```

## Instalación

```bash
python -m venv .venv
.venv\Scripts\activate             # Mac / Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Necesitas la clave de al menos un proveedor:

| Proveedor | Dónde se crea | Variable de entorno |
|---|---|---|
| Gemini (por defecto) | https://aistudio.google.com/apikey | `GEMINI_API_KEY` |
| Claude | https://console.anthropic.com | `ANTHROPIC_API_KEY` |

```powershell
$env:GEMINI_API_KEY = "tu-clave"     # solo para esta terminal (PowerShell)
setx GEMINI_API_KEY "tu-clave"       # permanente (abre otra terminal después)
```

Nunca pongas la clave dentro del código ni la subas a GitHub.

## Uso

```bash
python qa_agent.py historias/ --dry-run                   # ver qué se envía, sin gastar
python qa_agent.py historias/02_crear_producto_api.md     # una historia
python qa_agent.py historias/                             # todas
python qa_agent.py historias/ --proveedor claude          # usar Claude
python qa_agent.py historias/ --modo completo             # la IA hace todo (línea base)
```

### Interfaz web (Fase 2)

```bash
streamlit run app.py
```

Se abre en el navegador. Pegas o eliges una historia, el agente genera los casos,
tú los revisas en una tabla editable (editar, descartar con «Incluir», agregar los
tuyos) y exportas a un Excel con hojas *Resumen*, *Casos*, *Ambigüedades* y
*Supuestos*. La descarga se habilita solo después de marcar que revisaste los casos.
Antes de abrirla, configura la clave del proveedor (ver Instalación).

### Modos

- **`hibrido` (por defecto):** la IA analiza la historia, declara los campos de
  entrada, detecta ambigüedades y escribe los casos propios de esa historia. El
  código (`plantillas.py`) agrega los casos genéricos de cada campo (vacío, muy
  largo, XSS, SQL, formato, límites numéricos...) y, en historias web, la
  usabilidad estándar (doble clic, atrás, recargar, teclado, móvil). Cada caso
  tiene una columna `origen` (`ia` o `plantilla`).
- **`completo`:** la IA escribe todos los casos. Sirve como línea base para comparar.

### Variables opcionales

| Variable | Para qué |
|---|---|
| `GEMINI_MODEL` | Cambia el modelo de Gemini (por defecto `gemini-2.5-flash`). |
| `QA_MODEL` | Cambia el modelo de Claude (por defecto `claude-sonnet-5-5`). |
| `GEMINI_THINKING` | Tokens máximos de "pensamiento" de Gemini: `0` = ninguno, `1024` = recomendado, sin definir = automático. Bajarlo ahorra tokens (ver bitácora). |

### Tiempo estimado de ejecución

Cada caso se clasifica en **complejidad** y el código convierte el nivel en minutos con una tabla fija
(`TIEMPO_POR_COMPLEJIDAD` en `plantillas.py`):

| Complejidad | Tiempo | Ejemplo |
|---|---|---|
| fácil | 15 min | una validación simple: un campo, un mensaje, una respuesta |
| media | 30 min | flujo de varios pasos, varias precondiciones o verificaciones |
| compleja | 60 min | seguridad, concurrencia, integración o esperas largas |

La IA solo clasifica (no inventa minutos) y los casos de plantilla llevan su nivel fijo en código. En la
interfaz la complejidad se edita en la tabla y el total se recalcula en vivo; el Excel incluye las
columnas de complejidad y tiempo, un total con fórmula y, en el resumen, el tiempo total más un margen
sugerido del 25 % (supuesto ajustable en `exportar.py`) para reportar defectos y repetir pruebas.
Es una estimación para planificar, no una medición.

### Validaciones en código (sin IA)

Después de generar, `validar()` avisa de: casos sin pasos, complejidades no válidas, IDs repetidos, falta de
casos felices o negativos, resultados esperados vagos, texto dañado (Gemini a veces
cambia tildes por saltos de línea y se repite la llamada automáticamente) y
**posibles datos inventados** (endpoints, nombres de archivo o cifras que la
historia no menciona).

## Ejercicios

La meta es entender qué cambia el comportamiento del agente. Anota todo en
`BITACORA.md`.

1. **Línea base.** Ejecuta las 5 historias y lee los casos como si fueras el QA que los va a ejecutar.
2. **La historia ambigua.** Revisa `05_reportes_ambigua`: ¿preguntó lo correcto o inventó requisitos?
3. **Un cambio a la vez.** Modifica una sola cosa del prompt y compara con la línea base.
4. **Consistencia.** Ejecuta la misma historia 3 veces. ¿Los casos importantes aparecen siempre?
5. **Modelo.** Compara Gemini y Claude (o dos modelos de un mismo proveedor) en calidad, tiempo y tokens.
6. **Tus historias.** Agrega 2 o 3 historias reales. Son las que más enseñan.
7. **El esquema.** Agrega un campo al esquema (por ejemplo `"automatizable": boolean`).

Plantilla de bitácora:

```markdown
## Experimento N - fecha
- Cambio: (qué modifiqué)
- Hipótesis: (qué espero que pase)
- Resultado: (qué pasó, con números si se puede: casos, tokens, avisos)
- Conclusión: (lo mantengo o lo revierto, y por qué)
```

## Pruebas automáticas

El proyecto se prueba a sí mismo: Más de 120 pruebas con `pytest` que **no llaman a ninguna API** (el agente se
simula) y que corren solas en GitHub Actions en cada push.

```bash
pip install -r requirements-dev.txt
pytest -q
```

Cubren las plantillas, las validaciones (incluida la regla de datos inventados), los reintentos y la
cuota diaria de Gemini, la exportación a Excel, el evaluador completo (puntaje, reanudar, re-puntuar,
comparar) y la interfaz de Streamlit. Se comprobó con pruebas de mutación (romper el código a propósito)
que las pruebas detectan los fallos.

## Fases

- **Fase 1 (lista):** el cerebro: prompt, salida estructurada, validaciones y modo híbrido.
- **Fase 2 (lista):** interfaz con Streamlit y exportación a Excel con formato.
- **Fase 3:** conjunto de evaluación con puntaje automático (el "entrenamiento" real).
- **Fase 4–5:** el agente genera pruebas en pytest (API) y Playwright (web), las
  ejecuta y redacta los reportes de bugs.
