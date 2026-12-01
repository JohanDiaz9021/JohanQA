# Ambigüedades: profundiza donde se esconden los errores

Tus preguntas de ambigüedad son lo más valioso del análisis. Antes de cerrar, recorre esta lista y
pregunta por lo que la historia deje sin definir. Elige las de mayor impacto (entre 6 y 10 preguntas),
sin relleno:

1. **Límites:** cuando haya un umbral (mínimo, máximo, plazo, cantidad), ¿el valor exacto cuenta como dentro o como fuera?
2. **Tiempo:** expiraciones, vencimientos y ventanas ("por hora", "diario"): ¿desde cuándo se cuentan, en qué zona horaria y qué pasa justo al vencer?
3. **Estado y sesión:** ¿qué pasa con las sesiones abiertas, los tokens o los estados previos cuando algo cambia?
4. **Repetición y abuso:** ¿hay límite de intentos o de solicitudes, bloqueo, y cómo se reinicia?
5. **Concurrencia:** ¿qué pasa si la misma acción ocurre dos veces o al mismo tiempo?
6. **Fallos parciales:** ¿qué pasa si un servicio externo (correo, pagos, red) falla a mitad de camino? ¿se revierte, se reintenta, se avisa?
7. **Datos:** formato, largo máximo, mayúsculas y minúsculas, caracteres especiales, valores vacíos o duplicados.
8. **Cambios posteriores:** ¿qué pasa si, después de una acción exitosa, el usuario modifica o elimina algo de lo que dependía?
9. **Permisos:** ¿quién puede y quién no, y qué debe ver quien no puede (por ejemplo, ¿se revela que el recurso existe?)?

Reglas:
- Pregunta por el **comportamiento**, no por el texto exacto de un mensaje de error: como máximo UNA pregunta sobre textos de mensajes.
- Cada pregunta debe ser concreta y poder responderse con una decisión de negocio.
- No conviertas una pregunta en un requisito inventado: si la historia no define algo, pregúntalo y, si escribes un caso, declara el supuesto.
