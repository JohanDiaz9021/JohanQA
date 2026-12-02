# Agente QA

![Pruebas](https://github.com/JohanDiaz9021/JohanQA/actions/workflows/pruebas.yml/badge.svg)

**Convierte una historia de usuario en un plan de pruebas priorizado, señala lo que la historia no aclara y lo
exporta para que una persona de QA lo revise.** Además escribe y ejecuta pruebas automatizadas de APIs, y todo se
mide con un evaluador para saber si es confiable. La IA propone y una persona decide.

El problema: en muchos equipos, QA recibe historias de usuario y diseña a mano todos los casos de prueba. Es
trabajo repetitivo y es fácil olvidar los casos borde (un monto en cero, un usuario viendo datos de otro, un doble
clic en "Pagar"). Esta herramienta hace el trabajo pesado y deja a la persona de QA lo que más valor tiene: el criterio.

## Qué demuestra este proyecto

- **IA donde hace falta criterio, código donde basta una regla.** El modelo analiza la historia, detecta ambigüedades y
  escribe los casos propios; el código genera los casos genéricos por campo, calcula los tiempos, valida el resultado y
  puntúa. Nada de eso se le pide al modelo.
- **Medir en lugar de adivinar.** Un evaluador puntúa al agente contra 15 historias con lo que un buen QA debería
  detectar, repite las corridas, separa las historias "vistas" de las "no vistas" para no memorizar el examen y fija el
  criterio de éxito **antes** de medir. La [bitácora](BITACORA.md) registra también lo que salió mal.
- **Una persona siempre decide.** La descarga exige marcar que se revisaron los casos; el agente propone y no impone.
- **Rigor de ingeniería.** Más de 260 pruebas automáticas que no llaman a ninguna API, verificadas con mutaciones
  (romper el código a propósito y comprobar que las pruebas lo detectan), integración continua y comprobación en un clon limpio.
- **Honestidad sobre los límites.** Cada número dice qué se midió, con cuántas corridas y qué falta (ver
  [Estado: qué está medido y qué no](#estado-qué-está-medido-y-qué-no)).

## Pruébalo en 2 minutos, sin clave

```bash
pip install -r requirements.txt
streamlit run app.py
```

Sin ninguna clave configurada, la app arranca en **modo demo**: carga resultados reales que el agente (Gemini) generó
para 5 historias de ejemplo, sin llamar a ninguna API ni gastar cuota. Puedes revisar los casos, editarlos, ver el
tiempo estimado y descargar el Excel. Las validaciones en código sí se ejecutan en el momento.

![Inicio de la app en modo demo: historia, resumen y métricas](docs/capturas/01_inicio.png)

![Tabla de casos editable con el tiempo estimado como rango](docs/capturas/02_casos.png)

![Exportación habilitada tras la revisión humana: Excel, Gherkin, CSV de Jira y de Xray](docs/capturas/03_exportar.png)

## Cómo funciona

```mermaid
flowchart LR
    H[Historia de usuario] --> A["Agente QA<br/>IA + plantillas en código"]
    A --> C["Casos, ambigüedades,<br/>supuestos y tiempo"]
    C --> V["Validaciones en código<br/>(sin IA)"]
    V --> R["Revisión humana<br/>en la app"]
    R --> X["Excel · Gherkin ·<br/>CSV Jira y Xray"]
    C --> P["Agente de pruebas<br/>escribe pytest"]
    P --> D["Detector objetivo<br/>con errores sembrados"]
    D --> I[Informe de defectos]
    E["Evaluador<br/>15 historias, 173 ítems"] -. mide .-> A
```

## Estado: qué está medido y qué no

| Área | Estado | Qué se sabe |
|---|---|---|
| Casos de prueba | Funciona | 5 resultados reales en la demo. Medición **parcial** (5 historias, 1 corrida): cubre el 95 % de los casos esperados. |
| Ambigüedades | **Punto débil medido** | 52 % en la misma medición parcial. Hay un experimento diseñado para mejorarlo, **pendiente de ejecutar**. |
| Evaluador | Construido y calibrado | 15 historias, 173 ítems esperados. Un resultado ajeno puntúa ~16 % (el "piso" de las palabras clave). La medición completa está pendiente por la cuota de la API. |
| Agente de pruebas | Construido y calibrado | Con suites escritas a mano, el banco detecta 5 de 5, 0 de 5 y 2 de 5 errores sembrados, como debe. Con Gemini 2.5 Flash (una sola corrida) detectó **4 de 5** y escribió un 14 % de pruebas inválidas; la primera corrida dio 0 de 5 por un defecto de mi prompt, ya corregido (ver `BITACORA.md`, experimento 9). |
| Tiempos de ejecución | **Provisional, calibrado con una muestra pequeña** | 6 casos cronometrados por una persona (2 por nivel); las plantillas son una estimación, no se cronometraron. |
| Generador de historias | **Construido, sin medir con el modelo real** | Propone historias y preguntas a partir de la descripción de un proyecto; las validaciones en código y la interfaz se probaron con modelos falsos. Los criterios de medición están fijados de antemano en `docs/diseno_generador_historias.md`. |
| Exportación | Excel, Gherkin, CSV Jira y Xray | Los CSV de Jira y Xray **no se probaron contra una instalación real**. |
| Calidad del código | Más de 330 pruebas y CI en verde | Verificado también en un clon limpio. |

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

La forma más cómoda es un archivo `.env` en la raíz del proyecto:

```bash
cp .env.example .env        # Windows: copy .env.example .env
# edita .env y completa GEMINI_API_KEY=...
```

`.env` está en `.gitignore`, así que nunca se sube a git, y las variables que ya estén definidas en tu
terminal tienen prioridad sobre el archivo. También puedes definirlas solo para la sesión:

```powershell
$env:GEMINI_API_KEY = "tu-clave"     # PowerShell, solo para esta terminal
```

Nunca pongas la clave dentro del código, en `.env.example` ni en una conversación o ticket: si se
expone, revócala y crea otra.

## Uso

```bash
python qa_agent.py historias/ --dry-run                   # ver qué se envía, sin gastar
python qa_agent.py historias/02_crear_producto_api.md     # una historia
python qa_agent.py historias/                             # todas
python qa_agent.py historias/ --proveedor claude          # usar Claude
python qa_agent.py historias/ --modo completo             # la IA hace todo (línea base)
python qa_agent.py historias/ --sin-cache                 # forzar una llamada nueva al modelo
```

**Caché:** si repites la misma historia con el mismo modelo, modo, prompt y pensamiento, el agente reutiliza la respuesta
guardada en `.cache_resultados/` y no gasta ninguna solicitud (la app lo avisa, y se puede desmarcar). Se guarda la
respuesta cruda del modelo: las plantillas, los tiempos y las validaciones se recalculan siempre con el código actual.
El evaluador **no** la usa, porque repite consultas a propósito para medir la variabilidad.

### Interfaz web

```bash
streamlit run app.py
```

Se abre en el navegador. Pegas o eliges una historia, el agente genera los casos, tú los revisas en una tabla editable
(editar, descartar con «Incluir», agregar los tuyos) y exportas a un Excel con hojas *Resumen*, *Casos*,
*Ambigüedades* y *Supuestos*. La descarga se habilita solo después de marcar que revisaste los casos. Para analizar
tus propias historias, configura una clave (ver Instalación); sin clave se usa el modo demo.

### Formatos de exportación

Además del Excel, la interfaz exporta los casos revisados para integrarlos al flujo de un equipo:

| Formato | Para qué | Cómo queda |
|---|---|---|
| **Gherkin** (`.feature`) | Equipos que usan BDD (Cucumber, Behave...) | Un escenario por caso, en español: `Dado` (precondiciones), `Cuando` y `Y` (pasos), `Entonces` (resultado esperado), con etiquetas de prioridad, tipo, capa y complejidad. Las ambigüedades y los supuestos van como comentarios. |
| **CSV para Jira** | Importar los casos como incidencias de tipo *Test* | Una fila por caso; los pasos van en la descripción con el marcado de Jira; prioridad traducida a High/Medium/Low; el tiempo estimado en *Original Estimate*. |
| **CSV para Xray** | Importar pruebas manuales con pasos | Una fila por paso (acción, datos, resultado esperado). |

La línea de comandos también guarda un `.feature` junto al JSON y el CSV.

Dos advertencias honestas: los pasos se copian tal como los escribió el agente (en infinitivo, por ejemplo
"Cuando navegar a la sección..."), sin reconjugarlos; y **los CSV de Jira y Xray no se probaron contra una
instalación real**. Siguen las convenciones de columnas de cada herramienta, pero revisa el mapeo en el
asistente de importación antes de cargar muchos casos.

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
| `QA_EXTRAS` | Variantes del prompt para experimentos (archivos de `prompts/extras/`). |

### Tiempo estimado de ejecución

Cada caso se clasifica en **complejidad** y el código convierte el nivel en un **rango de minutos** con una escala
(`RANGO_POR_COMPLEJIDAD` en `plantillas.py`). El total se muestra como rango ("entre 3 h 29 min y 4 h 56 min"), porque
un número exacto aparentaría saber más de lo que sabemos:

| Complejidad | Rango | Ejemplo |
|---|---|---|
| fácil | 5 a 8 min | una validación simple: un campo, un mensaje, una respuesta |
| media | 10 a 12 min | flujo de varios pasos, varias precondiciones o verificaciones |
| compleja | 35 a 40 min | seguridad, concurrencia, integración o esperas largas |
| *plantilla, en lote* | 5 a 8 min (fácil) · 8 a 10 min (media) | validaciones repetidas sobre la misma pantalla: se prepara una vez y se prueban en serie |

**Es una escala provisional, calibrada con una muestra pequeña.** Los rangos de la IA salen de 6 casos cronometrados por
una sola persona (2 fáciles de 8 y 5 min, 2 medios de 10 y 10, 2 complejos de 35 y 40), cada uno ejecutado una vez, en un sistema
que no es el de la historia. Los dos complejos los propuso el asistente porque el agente aún no ha generado ninguno. Los de
plantilla (5 a 10 min según la dificultad) son una estimación de esa persona, no se cronometraron. La primera escala
(15, 30 y 60) era entre 1,5 y 3,5 veces mayor que lo medido. Los valores viven en `RANGO_POR_COMPLEJIDAD` y `RANGO_PLANTILLA`
(`plantillas.py`); cambiarlos actualiza la interfaz, el Excel y los reportes, y la interfaz y el Excel la marcan como
provisional. Con 2 mediciones por nivel es una orientación, no una estadística.

La IA solo clasifica (no inventa minutos). En la interfaz la complejidad se edita en la tabla y el total se
recalcula en vivo; el Excel trae las columnas de tiempo mínimo y máximo, un total con fórmula para cada una y, en el
resumen, el rango total más un margen sugerido del 25 % (supuesto ajustable en `exportar.py`) para reportar defectos
y repetir pruebas. Es una estimación para planificar, no una medición.

### Validaciones en código (sin IA)

Después de generar, `validar()` avisa de: casos sin pasos, complejidades no válidas, IDs repetidos, falta de
casos felices o negativos, resultados esperados vagos, texto dañado (Gemini a veces
cambia tildes por saltos de línea y se repite la llamada automáticamente) y
**posibles datos inventados** (endpoints, nombres de archivo o cifras que la
historia no menciona).

## Evaluador: medir si el agente es confiable (Fase 3)

`evaluar.py` corre el agente sobre 15 historias (6 web, 6 API y 3 deliberadamente ambiguas), busca en lo que
generó cada cosa que un buen QA debería detectar (173 ítems con importancia crítica, importante o deseable) y calcula
un puntaje ponderado. Es código normal, sin IA. Repite cada historia, separa las historias que ya se habían visto al
diseñar un cambio de las que no, y permite comparar dos mediciones.

```bash
python evaluar.py --dry-run                              # valida el conjunto, sin gastar
python evaluar.py --etiqueta base -n 3 --no-vistas       # medición con 3 repeticiones de las historias no vistas
python evaluar.py --comparar <carpeta_A> <carpeta_B>     # "antes vs ahora"
```

Método, límites y el plan para repartir una medición en varios días con la capa gratuita (20 solicitudes por día)
están en [`evaluacion/README.md`](evaluacion/README.md).

## Agente de pruebas: de los casos al código y a los defectos (Fases 4 y 5, versión mínima)

El agente QA propone *qué* probar; este paso escribe el código de las pruebas, lo ejecuta y reporta lo que
encuentra. Para poder **medirlo** hay un banco de pruebas: una API de transferencias (`demo_bugs/`) con
**cinco errores sembrados** a propósito (un mínimo mal comparado, un límite diario que no se acumula, una
cuenta ajena que se puede usar, un saldo exacto que se rechaza y montos negativos aceptados).

```bash
pip install -r requirements-dev.txt                  # incluye Flask, necesario para el banco de pruebas
python agente_pruebas.py                             # genera con el modelo (1 solicitud) y evalúa
python agente_pruebas.py --informe-ia                # además redacta los defectos con el modelo (1 solicitud más)
python agente_pruebas.py --pruebas mi_archivo.py     # evalúa pruebas ya escritas, sin llamar a ninguna API
```

Cómo funciona:
1. Toma los casos de API que diseñó el agente QA y el contrato OpenAPI (`demo_bugs/openapi.json`) y pide al
   modelo el código `pytest` (`prompts/generador_pruebas.md`). Anclarlo al contrato reduce los endpoints inventados.
2. **Revisa el código antes de ejecutarlo** (imports, `open`, `eval`, acceso a atributos internos, nombres
   repetidos...) y, si hay problemas, pide una corrección; si persisten, no lo ejecuta.
3. Lo ejecuta en un subproceso **sin tus claves** y con tiempo límite.
4. **Detector objetivo, sin IA:** una prueba *detecta* un error si pasa en la versión correcta y falla en la
   variante que tiene ese error. Las que fallan en la versión correcta son *inválidas* (el modelo esperó algo que
   el contrato no dice) y no cuentan. Resultado: "errores detectados: k de 5" y cuántas pruebas eran inválidas.
5. Redacta un informe (`demo_bugs/salida/<fecha>/informe.md`); con `--informe-ia`, el modelo agrupa las fallas en
   defectos con pasos, esperado, obtenido, causa probable (como hipótesis, porque no ve el código), impacto y sugerencia.

**El banco de pruebas está calibrado:** una suite completa escrita a mano detecta 5 de 5, una débil que solo
prueba lo obvio detecta 0 y una intermedia con una prueba inválida detecta 2 (las pruebas automáticas lo verifican).

Límites honestos: los errores los sembró el autor en una API pequeña, así que "k de 5" no generaliza a un sistema
real; la revisión estática y el subproceso **no son un sandbox completo**, por lo que no debe usarse con una API
real ni con código de un modelo que no controlas; y **todavía no se midió con el modelo real** (ver `BITACORA.md`).

## Pruebas automáticas

El proyecto se prueba a sí mismo: más de 260 pruebas con `pytest` que **no llaman a ninguna API** (el agente se
simula) y que corren solas en GitHub Actions en cada push.

```bash
pip install -r requirements-dev.txt
pytest -q
```

Cubren las plantillas, las validaciones (incluida la regla de datos inventados), los reintentos y la
cuota diaria de Gemini, la exportación a Excel, Gherkin, Jira y Xray, el evaluador completo (puntaje, reanudar,
re-puntuar, comparar), la interfaz de Streamlit en modo normal y en modo demo, y el agente de pruebas con su banco de
errores sembrados. Se comprobó con pruebas de mutación (romper el código a propósito) que las pruebas detectan los
fallos, y existe una prueba que falla si algún archivo necesario queda oculto por el `.gitignore`.

## Límites y privacidad

**Lo que esta herramienta NO es**
- El agente QA no ejecuta pruebas: propone casos, ambigüedades y una estimación de tiempo. El agente de
  pruebas sí genera y ejecuta pytest, pero solo para APIs y probado en un banco de pruebas pequeño; Playwright
  (web) todavía no está hecho.
- No sustituye a una persona de QA. La interfaz exige marcar que se revisaron los casos antes de exportar,
  y esa revisión es parte del diseño, no un trámite.
- No conoce tu aplicación: trabaja solo con el texto de la historia. Si la historia es pobre, lo dice con
  preguntas y evita inventar, pero puede equivocarse.

**Calidad medida, con sus límites** (ver `BITACORA.md` y `evaluacion/`)
- Es fuerte proponiendo casos y más débil planteando ambigüedades de fondo (medición parcial: 95 % en
  casos, 52 % en ambigüedades). Esa brecha es el trabajo de entrenamiento en curso.
- El modelo varía entre corridas: la misma historia puede dar 12 o 20 casos. Por eso el evaluador repite
  cada historia y muestra rangos.
- La regla que avisa de datos inventados solo cubre rutas, nombres de archivo y cifras con unidad; no
  detecta todos los inventos.
- Los tiempos son una estimación provisional para planificar, mostrada como rango y calibrada solo con
  6 casos cronometrados por una persona. Con el modo híbrido una historia puede sumar muchas horas porque genera muchos casos.
- El evaluador puntúa por palabras clave: puede no reconocer un sinónimo.

**Privacidad y datos**
- El texto de cada historia se envía al proveedor que elijas (Google o Anthropic). **No pegues historias
  confidenciales** de un cliente o de tu empresa sin revisar antes los términos de ese proveedor.
- Las capas gratuitas de algunos proveedores pueden usar los datos para mejorar sus productos; revisa los
  términos vigentes. Para trabajo real conviene un plan de pago con términos de no entrenamiento o un
  modelo local.
- Las claves viven en variables de entorno o en `.env`, que no se sube. Los resultados (`resultados/`,
  `evaluacion/resultados/`) tampoco. Los archivos de `demo/` son salidas sobre historias ficticias.

## Estructura

```
JohanQA/
├── prompts/
│   ├── qa_system_prompt.md      ← el "cerebro": aquí entrenas al agente
│   ├── modo_hibrido.md          ← reglas extra del modo híbrido
│   ├── generador_pruebas.md     ← prompt del agente de pruebas
│   ├── informe_defectos.md      ← prompt del informe de defectos
│   └── extras/                  ← variantes de prompt para experimentos
├── historias/                   ← historias de ejemplo (agrega las tuyas)
├── cache_resultados.py          ← caché de respuestas del modelo (sin IA; carpeta ignorada por git)
├── demo/                        ← resultados reales guardados para probar sin clave
├── evaluacion/                  ← 15 historias, lo esperado de cada una y reportes de medición
├── demo_bugs/                   ← API de transferencias con 5 errores sembrados y su contrato OpenAPI
├── tests/                       ← pruebas automáticas (pytest)
├── resultados/                  ← cada ejecución crea una carpeta (no se sube a git)
├── qa_agent.py                  ← el agente: prompt, salida estructurada, reintentos, validaciones
├── plantillas.py                ← casos genéricos y escala de tiempos, en código (sin IA)
├── evaluar.py                   ← el evaluador con puntaje (Fase 3)
├── agente_pruebas.py            ← escribe, ejecuta y evalúa pruebas pytest (Fases 4 y 5)
├── app.py                       ← interfaz web (Streamlit): navegación entre páginas
├── app_pages/                   ← portada, «Historia → casos» y «Generar historias»
├── generador_historias.py       ← de la descripción de un proyecto a historias (la IA propone, el código valida)
├── demo.py                      ← carga de la demo
├── exportar.py                  ← exportación a Excel con formato
├── exportar_formatos.py         ← exportación a Gherkin y CSV para Jira y Xray
├── BITACORA.md                  ← experimentos y aprendizajes
├── .env.example                 ← plantilla para tus claves
└── LICENSE
```

## Estado de las fases

- **Fase 1 (lista):** el cerebro: prompt, salida estructurada, validaciones y modo híbrido.
- **Fase 2 (lista):** interfaz con Streamlit, exportación a Excel con formato y a Gherkin, Jira y Xray.
- **Fase 3 (construida, medición completa pendiente):** conjunto de evaluación y evaluador con puntaje.
- **Fases 4 y 5 (versión mínima construida, medición con el modelo real pendiente):** el agente genera pruebas pytest
  para APIs, las ejecuta y redacta un informe de defectos. Playwright (web) está por hacer.

## Aprender con este proyecto

La meta es entender qué cambia el comportamiento del agente. Anota todo en `BITACORA.md`.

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
