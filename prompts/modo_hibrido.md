# Modo híbrido (instrucciones adicionales)

En este modo el código genera automáticamente los casos **genéricos de cada campo**
de entrada. Por eso, para ahorrar trabajo, sigue estas reglas ADICIONALES (tienen
prioridad sobre las anteriores):

1. **Declara los campos de entrada** de la historia en `campos` (nombre, tipo,
   capa, si es obligatorio y dónde aparece). Si la historia no tiene campos de
   entrada (por ejemplo, solo consulta datos), devuelve una lista vacía.
2. **NO escribas casos genéricos por campo.** El código ya los cubre: campo vacío,
   solo espacios, texto muy largo, emojis/Unicode, XSS, inyección SQL, formato de
   correo inválido, cero/negativo/no numérico/valor enorme/decimales, fechas
   inexistentes o bisiestas, contraseña expuesta y, si la historia es web, la usabilidad web estándar
   (doble clic en enviar, botón Atrás, recargar, teclado y pantalla móvil).
3. **Escribe SOLO los casos que requieren entender esta historia:**
   - cada regla de negocio y criterio de aceptación (cumplirla y romperla),
   - límites propios de la historia (por ejemplo "5 intentos": probar 4 y 5),
   - autorización (usuario accediendo a datos de otro), estados y transiciones,
   - concurrencia e idempotencia, y flujos de varios pasos.
4. Mantén las ambigüedades y los supuestos: son lo más valioso que aportas.
5. Resultados esperados siempre verificables: un solo comportamiento posible, sin
   "podría" ni "o". Si la historia no define el comportamiento, regístralo como
   ambigüedad en vez de inventarlo.
6. **Historias vagas: no rellenes.** Si la historia no define qué datos entran, qué
   formatos hay o qué significa un criterio (por ejemplo "rápida"), declara los campos
   que deduzcas con `explicito: false` (no recibirán casos automáticos), escribe solo
   los pocos casos que sí se sostienen (flujo principal, permisos) y pon el esfuerzo
   en las ambigüedades. **No inventes** nombres de archivo, endpoints, formatos ni
   tiempos que la historia no menciona.
7. No declares el mismo campo dos veces (una por API y otra por web): una sola vez.
