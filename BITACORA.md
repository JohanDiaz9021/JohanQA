# Bitácora · Agente QA

Modelo de las pruebas: `gemini-2.5-flash` (capa gratuita). Fecha de los experimentos: 2026-12-01.
Los tokens de "salida" de Gemini incluyen su pensamiento interno. Casi todo el gasto está ahí.

> Muestras pequeñas (1 a 2 corridas por configuración) y el modelo varía bastante entre
> corridas: los números son orientativos, no definitivos.

---

## Experimento 1 · Línea base (modo completo, historia 01)
- **Cambio:** ninguno. La IA genera todos los casos.
- **Resultado:** 3 corridas de la misma historia dieron **12, 20 y 13 casos** y **4.708, 7.125 y 4.909** tokens de salida.
- **Hallazgos al leerlos como QA:**
  - Resultados esperados ambiguos ("podría", "ej.", "o"): no se pueden dar por pasados o fallados.
  - Inventa requisitos aunque el prompt lo prohíbe (texto del mensaje de bloqueo, reinicio del contador).
  - Mezcla capas (códigos HTTP en una historia web).
  - Ignora las reglas web del prompt: doble clic, botón atrás, móvil, teclado.
  - Falta el límite clave: 4 intentos no bloquean, 5 sí.
  - `validar()` no detecta "podría" ni "o" (solo busca "funciona correctamente").
- **Conclusión:** punto de partida. La inconsistencia entre corridas es justo lo que la Fase 3 debe medir.

## Experimento 2 · Modo completo vs híbrido (historia 01)
- **Cambio:** modo híbrido: la IA declara los campos y escribe solo los casos específicos; `plantillas.py` genera los genéricos por campo.
- **Hipótesis:** menos casos escritos por la IA, menos tokens.
- **Resultado:** completo 13 casos / 4.909 tokens; híbrido 21 casos (10 de plantilla) / 5.695 tokens (entrada +41%).
- **Conclusión:** **la hipótesis de ahorro NO se confirmó.** El gasto está en el pensamiento de Gemini, no en escribir los casos. En cambio la **cobertura mejoró**: apareció el caso de 4 contra 5 intentos, doble clic, XSS y SQL.

## Experimento 3 · Presupuesto de pensamiento (`GEMINI_THINKING`, híbrido)
- **Cambio:** limitar el pensamiento de Gemini.
- **Resultado:** tokens de salida promedio: automático 5.695 (1 corrida), 1024 → 3.819 (**-33%**), 0 → 2.868 (**-50%**).
- **Calidad:** el límite 4/5, el bloqueo, el desbloqueo y el enlace "Olvidé" se mantuvieron. Se perdieron casos web genéricos (doble clic solo apareció con pensamiento automático; botón atrás en 1 de 4).
- **Defecto detectado:** con pensamiento 0, en **1 de 4 corridas** Gemini cambió tildes y ñ por saltos de línea en 30 de 31 campos (texto ilegible).
- **Conclusión:** ahorro real y probable. Se usa 1024 como punto seguro. Falta probar un presupuesto pequeño (ej. 256).

## Experimento 4 · Plantillas de usabilidad web y texto dañado
- **Cambio:** 5 plantillas web fijas (doble clic, atrás, recargar, teclado, móvil) cuando la historia es web. Regla de código que detecta texto dañado y repite la llamada (hasta 3 veces).
- **Resultado:** 15 casos de plantilla por historia web (10 de campos + 5 web), cobertura web ahora determinista. La detección se probó con el archivo dañado real y respuestas simuladas.
- **Conclusión:** mantener. Principio confirmado: lo repetitivo va en código, no en IA.

## Experimento 5 · Línea base híbrida (5 historias, pensamiento 1024) y la historia ambigua
- **Resultado inicial:**

| Historia | Casos | De plantilla | Tokens salida |
|---|---|---|---|
| 01 login web | 24 | 15 | 3.786 |
| 02 crear producto API | 27 | 18 | 3.310 |
| 03 transferencia API | 29 | 18 | 5.007 |
| 04 búsqueda web | 41 | 25 | 5.373 |
| 05 reportes (ambigua) | **48** | **41** | 4.359 |

- **Falla encontrada:** la 05 no define ningún campo, pero la IA **inventó 8 campos** (duplicados en API y web) y las plantillas generaron 41 casos sobre ellos. En una historia ambigua se debía producir pocas pruebas y muchas preguntas.
- **Corrección:** (1) el esquema pide `explicito: true/false` por campo y solo los explícitos reciben plantillas; (2) se eliminan campos duplicados ("Fecha de Inicio" = "fecha_inicio"); (3) el prompt pide no rellenar historias vagas.
- **Resultado tras corregir (historia 05):** **13 casos** (5 de plantilla, 8 de IA), 9 ambigüedades relevantes (tipos de reporte, formatos, qué es "rápida", ¿web o API?), 4.010 tokens. Pasó de 48 a 13.
- **Pendiente:** la IA todavía **inventa datos concretos** en 8 casos: endpoint `/api/reports/sales`, nombre de archivo `Reporte_Ventas_[fecha].pdf`, "1000 registros", umbral "5 segundos". El prompt reduce el problema pero no lo elimina.
- **Conclusión:** mantener. Un prompt no basta: hace falta una regla de código que detecte datos inventados (ver siguientes pasos).

## Experimento 6 · Regla de código para datos inventados
- **Cambio:** `datos_inventados()` en `validar()`, sin IA. En los casos escritos por la IA busca endpoints (`/api/...`), nombres de archivo (`.csv`, `.pdf`...) y cifras con unidad (`5 segundos`, `1000 registros`) que no aparezcan en el texto de la historia, y emite un `[AVISO]` por caso.
- **Prueba:** se aplicó offline a los resultados reales ya guardados (sin gastar tokens).
- **Resultado:** historia 05: **10 avisos** en 15 casos de IA, todos los datos inventados que habíamos visto (`/api/reports/sales`, `Reporte_Ventas_[fecha].pdf`, `1000 registros`, `5 segundos`). Historias 02, 03 y 04: **0 avisos** (sin falsos positivos). Historia 01: 1 aviso (`10 segundos`), un falso positivo leve: es un margen de espera del caso, no un requisito inventado.
- **Límites conocidos:** solo detecta tres tipos de dato (rutas, archivos, cifras con unidad). No detecta otros inventos, como nombres de roles o textos de mensajes. Es un aviso para revisión humana, no un bloqueo.
- **Conclusión:** mantener. El prompt reduce los datos inventados y el código los hace visibles: dos capas. Es la semilla del evaluador de la Fase 3.

## Cambio · Tiempos como rango y plantillas más baratas (escala PROVISIONAL, pendiente de medir con cronómetro)
- **Por qué:** con la escala de 15, 30 y 60 minutos, las 5 historias de la demo sumaban 40 horas de ejecución manual
  (11 h 15 min el registro de usuario). Subir los minutos por nivel, como se propuso (fácil 15 a 20, media 35 a 40),
  habría llevado el total a unas 48 horas: el problema no eran los minutos por caso sino su cantidad, porque en el
  registro de usuario 24 de 33 casos eran plantillas triviales sobre la misma pantalla y cobraban 15 minutos cada una.
- **Cambio:** (1) el tiempo es un rango, no un número, y el total se muestra como "entre X y Y"; (2) escala de trabajo
  fácil 15 a 20, media 35 a 40, compleja 60; (3) los casos de plantilla cuestan 5 a 10 (fácil) y 10 a 15 (media) porque van
  en lote sobre la misma pantalla. Todo vive en `plantillas.py` y se marca como provisional en la interfaz y en el Excel.
- **Efecto sobre los mismos datos:** las 5 historias pasaron de 40 h a entre 24 h 20 min y 33 h 45 min; el registro de
  usuario, de 11 h 15 min a entre 6 h 15 min y 9 h.
- **Qué NO está validado:** ni los rangos de la IA ni la suposición de las plantillas se han medido. La decisión de
  usar rangos y plantillas más baratas la tomó el autor del proyecto y la suposición del descuento por lote es mía.
- **Siguiente paso:** cronometrar unos 6 casos reales (2 fáciles, 2 medios, 1 complejo y un lote de 4 validaciones del
  mismo campo), anotar los tiempos aquí y ajustar los rangos con esos datos. (Hecho: ver el cambio siguiente.)

## Cambio · Escala de tiempos calibrada con una muestra pequeña (2026-12-02)
- **Qué se midió:** una persona (la autora del proyecto, QA junior) cronometró 6 casos de la historia de registro de
  usuario, una ejecución cada uno, contando preparar datos, ejecutar y anotar el resultado: fáciles CP-003 8 min y CP-008
  5 min; medios CP-006 10 min y CP-007 10 min; complejos 35 min (registro simultáneo con el mismo correo) y 40 min
  (registro con confirmación por correo). Los dos complejos los propuse yo porque el agente nunca los ha generado: en
  las 5 historias de la demo no hay ni un caso clasificado como complejo.
- **Resultado:** la escala anterior (15 a 20, 35 a 40, 60) estaba entre 1,5 y 3,5 veces por encima, sobre todo en los
  niveles bajos. Nueva escala: fácil 5 a 8, media 10 a 12, compleja 35 a 40. Se ensanchó la media de 10 a 12 para no
  aparentar precisión con dos datos iguales.
- **Plantillas:** NO se cronometraron. Una primera respuesta de 30 min para dos casos de plantilla resultó ser una
  lectura equivocada del enunciado; la corrección fue una estimación de 5 a 10 min según la dificultad, que se fijó como
  fácil 5 a 8, media 8 a 10, compleja 10. La regla del código pasó de «el máximo de la plantilla no supera el mínimo de la
  IA» a «no supera el máximo de la IA del mismo nivel», porque con la escala medida los rangos se solapan.
- **Efecto sobre los mismos datos:** registro de usuario de 6 h 15 min – 9 h a 3 h 29 min – 4 h 56 min; las 5 historias de
  24 h 20 min – 33 h 45 min a 12 h 22 min – 17 h 14 min. Casi todo el efecto viene de bajar fácil y media.
- **Límites:** una persona, 6 casos, una ejecución cada uno, sin repetir; un sistema distinto al de la historia; los
  complejos son casos hipotéticos; las plantillas son estimación. La etiqueta sigue siendo PROVISIONAL, ahora con la nota
  de que está calibrada con una muestra pequeña. Para quitarla haría falta medir casos reales de más personas y repetir.

## Cambio · Tiempo estimado por caso (pendiente de medir con el modelo real)
- **Cambio:** cada caso lleva `complejidad` (fácil, media o compleja). La IA solo clasifica y el código asigna los
  minutos con una tabla fija: 15, 30 y 60. Las plantillas llevan su nivel en código. El total se muestra en la
  interfaz (se recalcula al editar) y en el Excel (con fórmula y un margen sugerido del 25 %, supuesto ajustable).
- **Decisión de diseño:** primero la IA estimaba minutos sueltos (escala 2 a 60). Se cambió a tres niveles fijos
  porque es más consistente, más fácil de defender ante un jefe y deja la regla en código y no en el modelo.
- **Efecto a tener en cuenta:** con esta escala, 4 campos más la usabilidad web (24 casos de plantilla, 18 fáciles
  y 6 medios) suman 7 h 30 min; con la escala anterior eran 1 h 12 min. Los 15 minutos de "fácil" incluyen
  preparar, ejecutar y documentar. Si resulta alto para casos triviales, se ajusta en un solo lugar.
- **Verificado sin API:** mapeo de complejidad a minutos, plantillas, validación, Excel e interfaz.
- **Pendiente:** correr con Gemini y revisar si clasifica con honestidad (que lo simple vaya como fácil). El prompt
  base cambió, así que el hash del prompt de las mediciones anteriores ya no coincide.

## Experimento 7 · Primera medición real del evaluador (parcial) y la cuota de Gemini
- **Cambio:** primera corrida real de `evaluar.py` (1 repetición, pensamiento 1024, modo híbrido).
- **Resultado:** solo terminaron 5 de 15 historias (E01 a E04 y E06). Las otras 10 fallaron por la cuota diaria de
  la capa gratuita de Gemini (20 solicitudes por día y por modelo) y una por una caída momentánea de DNS.
  Con las 5 que terminaron: **puntaje 86,1 %**, con **casos 95,3 %** pero **ambigüedades 52,4 %**.
- **Lectura:** el agente es fuerte proponiendo casos y flojo planteando las ambigüedades de fondo. Hizo 4 a 6
  preguntas por historia, muchas sobre el "mensaje exacto", y se le escaparon las de borde y de contexto:
  si 18 años exactos cuentan, zona horaria de vencimiento, qué pasa con las sesiones, bloqueo por intentos y
  qué pasa al quitar productos. Esa es la primera oportunidad de entrenamiento con números.
- **Calibración del examen:** de las ambigüedades "no detectadas", solo una era una palabra clave demasiado
  estricta (E03-11: el agente preguntó por el límite anti-abuso con otras palabras) y se corrigió; el resto eran
  huecos reales. Se reportó la medición como incompleta.
- **Fallos propios encontrados:** (1) la regla de datos inventados marcaba como invento los datos de prueba que
  elige el QA (`foto_grande.jpg`, `1.5 MB`): ahora archivos y cifras solo se vigilan en el título y el resultado
  esperado (7 avisos pasaron a 1); (2) "2.1 MB" se leía como 21 al quitar separadores de miles: ahora se
  distinguen miles y decimales; (3) `</h1>` se tomaba por una ruta; (4) reintentar ante la cuota diaria hacía
  esperar minutos en vano: ahora se detecta y se corta con un mensaje claro, y se reintenta ante caídas de red.
- **Dato de planificación:** con la escala de 15, 30 y 60 min, estas historias dan entre 6 h 45 min y 11 h 15 min
  de ejecución manual, porque el modo híbrido genera 18 a 33 casos por historia.
- **Siguiente experimento:** reforzar en el prompt las ambigüedades de borde (límites inclusivos, tiempo y zona
  horaria, sesiones, límites de intentos, cambios de estado) y medir si sube el 52,4 %.

## Experimento 8 · Reforzar las ambigüedades de borde (DISEÑO, pendiente de medir)
- **Problema medido:** en la medición parcial (experimento 7) las ambigüedades puntuaron 52,4 % frente a 95,3 % de los
  casos. Las preguntas se quedaban en "¿cuál es el mensaje exacto?" y se escapaban las de límites, tiempo, sesiones,
  intentos y fallos parciales.
- **Cambio:** variante de prompt `prompts/extras/ambiguedades_borde.md` (se activa con `--extras ambiguedades_borde`):
  una lista general de QA (límites, tiempo, estado y sesión, abuso, concurrencia, fallos parciales, datos, cambios
  posteriores, permisos) y la regla de preguntar por comportamiento y no por el texto de los mensajes. El prompt base
  no se modifica, así que A y B son comparables.
- **Riesgo reconocido: memorizar el examen.** Ya había visto qué ambigüedades fallaron en E01, E02, E03, E04 y E06.
  Por eso esas 5 historias se registran en `evaluacion/calibracion.json` y el reporte separa **vistas** de **no
  vistas**. Una mejora solo cuenta si aparece en las 10 no vistas. El extra es una lista general y una prueba
  automática impide que mencione los ejemplos del examen.
- **Criterio de éxito (fijado antes de medir):** se conserva el cambio solo si, en las historias **no vistas**,
  (1) las ambigüedades suben al menos 10 puntos, (2) el puntaje de casos no baja más de 3 puntos y (3) los avisos de
  datos inventados por corrida no suben más de 1. Si la mejora aparece solo en las vistas, se considera memorización y
  se descarta o se reformula.
- **Procedimiento (ajustado a la capa gratuita):** solo las 10 historias no vistas (`--no-vistas`), 3 repeticiones por
  variante, mismo modelo, mismo pensamiento (1024) y mismo modo. Son 60 solicitudes repartidas en 4 días con
  `--max-llamadas`, alternando base y variante cada día. Los comandos exactos están en `evaluacion/README.md`.
  Se mide solo en las no vistas porque son las que cuentan para el criterio de éxito.
- **Limitaciones previstas:** 3 repeticiones dan una estimación, no una certeza; las palabras clave del evaluador pueden
  subestimar sinónimos; y la capa gratuita de Gemini (20 solicitudes por día) no permite hacer esto sin facturación.

## Experimento 9 · Agente de pruebas con errores sembrados (medición real limpia: 4 de 5 detectados y 14 % de pruebas inválidas; una sola corrida)
- **Qué se construyó:** `agente_pruebas.py`, que toma casos de API del agente QA y el contrato OpenAPI, pide al modelo el
  código `pytest`, lo revisa estáticamente, lo ejecuta aislado y mide cuántos de 5 errores sembrados detecta
  (`demo_bugs/`, historia de transferencias). El detector no usa IA: una prueba detecta un error si pasa en la versión
  correcta y falla en la variante con ese error; las que fallan en la correcta se marcan inválidas.
- **Calibración del banco de pruebas (sin modelo):** suite completa hecha a mano 5/5, suite débil 0/5, suite
  intermedia con una prueba inválida 2/5 (la inválida no cuenta). Si el detector no distinguiera estos niveles, la
  medición no valdría nada.
- **Hallazgos al construirlo:** (1) el subproceso fallaba al decodificar salidas con acentos en la consola de Windows;
  (2) un archivo que no se puede importar se contaba como una prueba más; (3) con los 5 errores activos a la vez, B1
  "enmascara" a B2 en una prueba (pasa por casualidad), lo que confirma que conviene medir cada error por separado.
- **Hipótesis y criterio (fijados antes de medir):** con una sola solicitud al modelo, esperaba que escriba pruebas
  ejecutables y detecte al menos 3 de 5 errores, con no más del 20 % de pruebas inválidas. Si detecta menos o escribe
  muchas pruebas inválidas, el cuello de botella será la calidad del contrato y de los casos de entrada, no el generador.
- **Primera medición real (2026-12-02, gemini-2.5-flash, 29 casos, 1 solicitud de generación):** **0 de 5** errores
  detectados y 28 de 29 pruebas inválidas. Según el criterio fijado antes, eso es un fracaso. Pero la causa NO fue la
  capacidad del modelo: las 28 fallaban con `AttributeError: 'FixtureFunctionDefinition' object has no attribute 'post'`.
  El modelo escribió `def test_x():` en vez de `def test_x(api):`, porque mi prompt decía "usa la fixture `api`" sin decir
  que hay que recibirla como parámetro. Defecto del sistema, no del modelo.
- **Corrección:** (1) el prompt pide ahora `def test_cp_001_algo(api):`; (2) una regla de código
  (`declarar_fixture_api`) añade el parámetro si falta, porque es mecánico y no necesita IA. Reevaluando SIN API el mismo
  código que escribió Gemini, con la corrección: **5 de 5 detectados, 27 válidas, 1 inválida, 1 omitida**.
- **Por qué esto NO cuenta todavía como resultado:** la corrección la hice después de ver el fallo y la apliqué al mismo
  código; es un diagnóstico, no una medición limpia. Además el criterio (≥3/5, ≤20 % inválidas) se fijó antes de saber
  que el sistema tenía este defecto. La medición válida es una generación NUEVA con el sistema ya corregido.
- **Medición limpia (2026-12-02, gemini-2.5-flash, generación nueva con el sistema corregido, 1 corrida):**
  **4 de 5** errores detectados (B1, B3, B4, B5; falla B2) y **4 de 29 pruebas inválidas (14 %)**, 24 válidas y 1
  omitida. Criterio fijado antes: ≥3/5 y ≤20 % inválidas. **Cumplido.**
- **Qué falló y por qué:** B2 (límite diario acumulado) no se detectó porque su prueba (`test_cp_006`) usaba importes
  que no alcanzan el límite y esperaba 422 donde la API correcta responde 201. Las otras inválidas esperaban cosas que
  el contrato no define (400/422 con una cuenta vacía, donde la API responde 404; rechazar transferir a la misma
  cuenta). Es decir, son vacíos del contrato y de los casos de entrada, no sintaxis rota.
- **Hallazgo sobre los informes de defectos:** el defecto nº 4 del informe atribuye a «límite diario» lo que en
  realidad es B4 (no se puede transferir el saldo exacto): la prueba `test_cp_005_monto_maximo_diario` lo detectó por
  accidente y el modelo explicó una causa que no es. La detección es objetiva y vale; la causa redactada es una
  hipótesis, y aquí fue errónea. Los informes necesitan revisión humana.
- **Límites:** una sola corrida (la variabilidad entre corridas no está medida), un solo modelo, errores sembrados por
  el autor. No se debe leer «4 de 5» como una tasa estable.
- **Pendiente:** repetir 2 o 3 veces para ver la variabilidad, y probar con otro modelo.

---

## Aprendizajes
1. **Medir antes de creer.** Mi hipótesis de ahorro era razonable y falsa. Solo el experimento la desmintió.
2. **Dónde está el costo.** En Gemini 2.5 son los tokens de pensamiento; entender eso cambió la estrategia de optimización.
3. **Híbrido = código para lo repetitivo, IA para lo que exige criterio.** Pero el código amplifica los errores de la IA: campos inventados se convirtieron en 41 casos falsos.
4. **Los modelos fallan de formas nuevas** (tildes como saltos de línea) y hay que validarlo con código, no con confianza.
5. **La variabilidad es alta**: una corrida no basta para decidir. Esto motiva el evaluador de la Fase 3.

## Siguientes pasos
- [x] Regla de código en `validar()`: avisar si un caso contiene endpoints, nombres de archivo o cifras que no aparecen en la historia (datos inventados). Ver experimento 6.
- [ ] Probar presupuesto de pensamiento 256.
- [ ] Repetir la línea base 3 veces por historia y comparar con modo completo en las 5 historias.
- [ ] Comparar con Claude (`--proveedor claude`) y con un modelo más barato.
- [ ] Agregar 2 o 3 historias reales propias.
- [ ] Fase 2: interfaz (Streamlit) y exportación a Excel.
- [ ] Fase 3: conjunto de 15 a 20 historias con lista de lo que un buen QA debe detectar, y evaluador con puntaje.
