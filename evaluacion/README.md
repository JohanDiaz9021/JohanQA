# Evaluación del agente (Fase 3)

Mide qué tan bien detecta el agente lo que un buen QA detectaría, para que cada cambio al
prompt, al modelo o a las plantillas se compare con números en vez de impresiones.

## Cómo funciona

1. `historias/`: 15 historias de usuario (6 web, 6 API, 3 deliberadamente ambiguas). Son distintas de
   las 5 de ejemplo de `historias/`.
2. `esperados/`: por cada historia, la lista de lo que se debería detectar. Cada ítem tiene:
   - `clase`: `caso` (una prueba que debe aparecer) o `ambiguedad` (una pregunta que debe hacerse).
   - `importancia`: `critica` (peso 3), `importante` (2) o `deseable` (1).
   - `buscar`: alternativas de palabras clave; basta que una se cumpla, y todos los fragmentos de una
     alternativa deben aparecer en el mismo caso. Se ignoran tildes y mayúsculas.
3. `evaluar.py` corre el agente, busca cada ítem en lo que generó y calcula el **puntaje ponderado**:
   porcentaje del peso de los ítems esperados que se detectaron.

El evaluador es código normal, sin IA (regla del proyecto: no usar IA donde basta una regla simple).
Cada historia se corre varias veces (3 por defecto) porque el modelo varía entre corridas.

## Comandos

```bash
python evaluar.py --dry-run                               # valida el conjunto, no gasta tokens
python evaluar.py --etiqueta base                         # medición completa: 15 historias x 3 corridas
python evaluar.py --etiqueta rapida -n 1 --solo E01,E07   # prueba rápida
python evaluar.py --puntuar evaluacion/resultados/<carpeta>   # re-puntuar sin llamar a la API
python evaluar.py --comparar <carpeta_A> <carpeta_B>      # "antes vs ahora"
```

La configuración que se mide sale del entorno: `--proveedor`, `--modo` y la variable `GEMINI_THINKING`.
Cada medición guarda el commit, el hash del prompt y el de las plantillas, así que se sabe con qué
versión se obtuvo cada número.

- `resultados/`: salidas crudas de cada corrida (no se versionan).
- `reportes/`: reportes resumidos en Markdown (sí se versionan).

## Probar un cambio de prompt sin memorizar el examen

Las variantes de prompt viven en `prompts/extras/` y se activan con `--extras nombre` (o la variable
`QA_EXTRAS`); el prompt base no cambia, así que dos mediciones son comparables. Cada reporte guarda el
extra usado y el hash del prompt.

`calibracion.json` lista las historias que ya se vieron al diseñar un cambio. El reporte separa los
resultados en **vistas** y **no vistas**, y solo la mejora que aparece en las no vistas es creíble.
El criterio de éxito de cada experimento se fija en la bitácora antes de medir.

## Cuota de la API (importante)

Una medición completa son 15 historias x 3 repeticiones = **45 solicitudes**. La capa gratuita de
Gemini 2.5 Flash permite solo **20 solicitudes por día y por proyecto** (el error 429 dice "per day"
y pide esperar unas 15 horas), así que no alcanza para una medición completa en un día. Opciones:

- Medir por partes en varios días: `--solo E01,E02,E03` y retomar con `--carpeta`.
- Activar la facturación de Google (la medición completa cuesta del orden de centavos; verifica
  los precios vigentes) o usar `--proveedor claude`.
- Probar otro modelo con `GEMINI_MODEL`, que suele tener su propio cupo diario.

Si se agota la cuota, `evaluar.py` se detiene, guarda lo avanzado y muestra el comando exacto para
reanudar sin repetir llamadas. El reporte marca la medición como **incompleta**.

## Plan de 4 días para la capa gratuita (experimento de ambigüedades)

La capa gratuita permite 20 solicitudes por día. El experimento necesita 60 (10 historias no vistas x 3
repeticiones x 2 variantes). Se reparte alternando la base y la variante **cada día**, para que ambas se midan con el
modelo en las mismas condiciones. Cada comando retoma donde quedó, así que se repite igual todos los días.

Antes, pon tu clave en un archivo `.env` (ver README) con `GEMINI_API_KEY=...` y `GEMINI_THINKING=1024`.

```bash
# Día 1 (reserva 2 solicitudes para el agente de pruebas, por eso 9 + 9)
python agente_pruebas.py --informe-ia
python evaluar.py --etiqueta base -n 3 --no-vistas --max-llamadas 9 --carpeta evaluacion/resultados/exp_base
python evaluar.py --etiqueta ambiguedades -n 3 --no-vistas --max-llamadas 9 --carpeta evaluacion/resultados/exp_variante --extras ambiguedades_borde

# Días 2, 3 y 4 (los mismos dos comandos, con 10; el día 4 solo queda 1 solicitud de cada uno)
python evaluar.py --etiqueta base -n 3 --no-vistas --max-llamadas 10 --carpeta evaluacion/resultados/exp_base
python evaluar.py --etiqueta ambiguedades -n 3 --no-vistas --max-llamadas 10 --carpeta evaluacion/resultados/exp_variante --extras ambiguedades_borde

# Cuando ambas muestren 30 de 30 corridas completadas:
python evaluar.py --comparar evaluacion/resultados/exp_base evaluacion/resultados/exp_variante
```

Con facturación activa se hace todo de una vez quitando `--max-llamadas`. Si la cuota se agota antes de tiempo, el
script se detiene limpio y se retoma al día siguiente. Mientras una medición esté **parcial**, el reporte y la
comparación lo avisan: no se concluye nada hasta que ambas estén completas.

## Qué mide y qué no

- **Mide cobertura:** si el agente propone el caso o la pregunta que se espera.
- **No mide calidad de redacción**, ni si los pasos son ejecutables, ni que el resultado esperado sea
  correcto. Para eso sigue haciendo falta la revisión de una persona.
- **Penalizaciones aparte:** el reporte muestra los avisos de datos inventados y marca si una historia
  ambigua produce más casos del máximo razonable (`maximo_casos`).

## Honestidad del método

- Las listas de esperados se redactaron a partir de cada historia y de criterio de QA estándar, **sin
  mirar salidas del agente**. Excepción: la historia E01 ya se había probado en la interfaz antes de
  escribir su lista, aunque los ítems se redactaron antes de ver la salida.
- **Calibración:** las palabras clave son una aproximación y pueden fallar con sinónimos. Para
  controlarlo se hicieron dos comprobaciones sin llamar a la API: (1) un resultado construido a partir
  de las propias palabras clave debe dar 100 % y uno vacío 0 %; (2) resultados reales de *otras*
  historias puntuados contra estos esperados dan en promedio ~16 %. Ese es el piso: parte de los
  casos genéricos (campo vacío, XSS, 401, doble clic) cuenta en casi cualquier historia.
- Tras la primera medición real hay que revisar los ítems "nunca detectados" para distinguir un hueco
  del agente de una palabra clave demasiado estricta. Solo se ajustan las **palabras clave**, nunca lo
  que se espera detectar.
- 3 repeticiones por historia dan una medición creíble pero no definitiva: mira el rango (mín–máx)
  de cada historia y la cantidad de ítems inestables, no solo el promedio.
