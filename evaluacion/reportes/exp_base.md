# Evaluación: base

- **Fecha:** 2026-12-02 11:11 · **Commit:** `e30f803`
- **Modelo:** gemini / `gemini-2.5-flash` · **Modo:** hibrido · **Pensamiento:** automático · **Extras de prompt:** ninguno
- **Repeticiones por historia:** 3 · **Hash del prompt:** `0da24e75` · **Hash de plantillas:** `72ff6fc4`

> **Medición parcial:** 9 de 30 corridas completadas; no se debe comparar hasta completarla.

## Puntaje global

**75.7 %** de lo que un buen QA debería detectar (casos: 78.1 % · ambigüedades: 42.6 %).

- Casos por historia (promedio): 17 · Tokens de salida (promedio): 1573.8
- Avisos de datos inventados por corrida (promedio): 0.6
- Tiempo estimado de ejecución por historia (promedio): 4 h 3 min
- Ítems detectados de forma inestable (a veces sí, a veces no): 0 de 103
- Ítems que nunca se detectaron: 31 de 103

## Por tipo de historia

| Tipo | Historias | Puntaje |
|---|---|---|
| web | 1 | 88.5 % |
| api | 6 | 79.0 % |
| ambigua | 2 | 59.4 % |

## Historias vistas y no vistas al diseñar el cambio

Una mejora solo es creíble si también aparece en las **no vistas** (evita memorizar el examen).

| Grupo | Historias | Puntaje | Casos | Ambigüedades |
|---|---|---|---|---|
| no vistas | 9 | 75.7 % | 78.1 % | 42.6 % |

## Por historia

| Historia | Puntaje | Rango | Casos | Ambigüedades % | Avisos | Tokens | Tiempo est. |
|---|---|---|---|---|---|---|---|
| E05_formulario_contacto | 88.5 % | 88.5–88.5 | 27 | 75.0 % | 0 | 1443 | 5 h 28 min |
| E07_reserva_sala | 75.9 % | 75.9–75.9 | 30 | 50.0 % | 0 | 2752 | 6 h 38 min |
| E08_listar_pedidos | 86.2 % | 86.2–86.2 | 25 | 50.0 % | 0 | 1919 | 4 h 58 min |
| E09_pago_tarjeta | 67.7 % | 67.7–67.7 | 17 | 0.0 % | 0 | 1642 | 4 h 40 min |
| E10_eliminar_comentario | 76.0 % | 76.0–76.0 | 11 | 20.0 % | 5 | 1461 | 2 h 53 min |
| E11_descuento_cantidad | 71.4 % | 71.4–71.4 | 17 | 0.0 % | 0 | 1597 | 3 h 58 min |
| E12_retiro_cajero | 96.7 % | 96.7–96.7 | 13 | 66.7 % | 0 | 1972 | 4 h 30 min |
| E13_busqueda_rapida | 50.0 % | 50.0–50.0 | 6 | 53.3 % | 0 | 664 | 1 h 10 min |
| E14_notificaciones | 68.8 % | 68.8–68.8 | 7 | 68.8 % | 0 | 714 | 2 h 8 min |

## Lo que el agente nunca detectó

- **E07-04** (critica, caso): Borde: reservas contiguas (una termina cuando otra empieza) sí se permiten
- **E09-09** (critica, caso): Concurrencia: dos pagos simultáneos de la misma orden
- **E11-10** (critica, ambiguedad): ¿El descuento aplica a todas las unidades o solo a las que exceden el tramo?
- **E05-06** (importante, caso): Pasada la hora, el correo vuelve a poder enviar mensajes
- **E07-10** (importante, caso): Sala inexistente
- **E08-09** (importante, caso): Rango de fechas invertido (desde posterior a hasta)
- **E09-10** (importante, caso): No se exponen datos de la tarjeta en respuestas ni mensajes de error
- **E09-11** (importante, ambiguedad): ¿Qué pasa si la pasarela no responde (timeout) y el estado del cobro es incierto?
- **E09-12** (importante, ambiguedad): ¿Cómo se identifica "la misma petición" (clave de idempotencia) y cuánto dura?
- **E10-06** (importante, caso): Eliminar dos veces el mismo comentario
- **E10-09** (importante, ambiguedad): ¿Qué pasa con las respuestas (hilos) de un comentario eliminado?
- **E11-08** (importante, caso): Lista de items vacía
- **E11-11** (importante, ambiguedad): Si el mismo producto aparece dos veces en la lista, ¿se suman las cantidades?
- **E13-04** (importante, ambiguedad): ¿Con qué volumen de datos y usuarios concurrentes se mide?
- **E13-05** (importante, ambiguedad): ¿Se toleran errores de escritura, sinónimos o tildes?
- **E13-06** (importante, ambiguedad): ¿Cuál es la línea base actual? "Más rápida" que qué
- **E14-05** (importante, ambiguedad): ¿Quién las recibe (todos los usuarios o solo suscritos / afectados)?
- **E14-06** (importante, ambiguedad): ¿Qué pasa si no se puede entregar (fallo, usuario sin conexión)?
- **E05-12** (deseable, ambiguedad): ¿Qué pasa si falla el envío o a quién llega el mensaje?
- **E07-12** (deseable, ambiguedad): ¿Se permiten reservas que cruzan la medianoche?
- **E07-13** (deseable, ambiguedad): ¿Hay horario de funcionamiento o anticipación máxima para reservar?
- **E08-13** (deseable, ambiguedad): ¿Cómo se ordena si dos pedidos tienen la misma fecha (paginación estable)?
- **E08-14** (deseable, ambiguedad): ¿Qué metadatos de paginación devuelve (total) y cómo se combinan los filtros?
- **E09-13** (deseable, ambiguedad): ¿Moneda, órdenes con total cero o reembolsos?
- **E10-11** (deseable, ambiguedad): ¿Se registra auditoría o se puede restaurar el comentario?
- **E10-12** (deseable, ambiguedad): ¿Se debe responder 403 o 404 ante un comentario ajeno (no revelar existencia)?
- **E11-12** (deseable, ambiguedad): ¿Hay cantidad máxima o validación de stock?
- **E12-12** (deseable, ambiguedad): ¿Un retiro fallido o revertido cuenta para el límite diario?
- **E13-07** (deseable, ambiguedad): ¿Es una búsqueda web, de API o ambas?
- **E13-08** (deseable, caso): Búsqueda sin resultados
- **E14-07** (deseable, ambiguedad): ¿Se agrupan en resúmenes? ¿Cuál es el contenido e idioma?

## Detecciones inestables

Ninguna.
