# Evaluación: ambiguedades

- **Fecha:** 2026-12-02 11:13 · **Commit:** `e30f803+cambios`
- **Modelo:** gemini / `gemini-2.5-flash` · **Modo:** hibrido · **Pensamiento:** automático · **Extras de prompt:** ambiguedades_borde
- **Repeticiones por historia:** 3 · **Hash del prompt:** `7ea56a9b` · **Hash de plantillas:** `72ff6fc4`

> **Medición parcial:** 9 de 30 corridas completadas; no se debe comparar hasta completarla.

## Puntaje global

**75.9 %** de lo que un buen QA debería detectar (casos: 73.6 % · ambigüedades: 57.8 %).

- Casos por historia (promedio): 18.1 · Tokens de salida (promedio): 1842.1
- Avisos de datos inventados por corrida (promedio): 0.6
- Tiempo estimado de ejecución por historia (promedio): 4 h 10 min
- Ítems detectados de forma inestable (a veces sí, a veces no): 0 de 103
- Ítems que nunca se detectaron: 29 de 103

## Por tipo de historia

| Tipo | Historias | Puntaje |
|---|---|---|
| web | 1 | 88.5 % |
| api | 6 | 77.2 % |
| ambigua | 2 | 65.7 % |

## Historias vistas y no vistas al diseñar el cambio

Una mejora solo es creíble si también aparece en las **no vistas** (evita memorizar el examen).

| Grupo | Historias | Puntaje | Casos | Ambigüedades |
|---|---|---|---|---|
| no vistas | 9 | 75.9 % | 73.6 % | 57.8 % |

## Por historia

| Historia | Puntaje | Rango | Casos | Ambigüedades % | Avisos | Tokens | Tiempo est. |
|---|---|---|---|---|---|---|---|
| E05_formulario_contacto | 88.5 % | 88.5–88.5 | 27 | 75.0 % | 0 | 1602 | 5 h 50 min |
| E07_reserva_sala | 65.5 % | 65.5–65.5 | 29 | 50.0 % | 0 | 2890 | 5 h 38 min |
| E08_listar_pedidos | 65.5 % | 65.5–65.5 | 25 | 50.0 % | 0 | 1961 | 4 h 58 min |
| E09_pago_tarjeta | 74.2 % | 74.2–74.2 | 17 | 40.0 % | 0 | 1899 | 4 h 40 min |
| E10_eliminar_comentario | 76.0 % | 76.0–76.0 | 11 | 20.0 % | 5 | 1449 | 2 h 53 min |
| E11_descuento_cantidad | 82.1 % | 82.1–82.1 | 19 | 50.0 % | 0 | 2310 | 4 h 13 min |
| E12_retiro_cajero | 100.0 % | 100.0–100.0 | 23 | 100.0 % | 0 | 3118 | 6 h 35 min |
| E13_busqueda_rapida | 62.5 % | 62.5–62.5 | 5 | 66.7 % | 0 | 537 | 53 min |
| E14_notificaciones | 68.8 % | 68.8–68.8 | 7 | 68.8 % | 0 | 813 | 1 h 48 min |

## Lo que el agente nunca detectó

- **E07-04** (critica, caso): Borde: reservas contiguas (una termina cuando otra empieza) sí se permiten
- **E07-08** (critica, caso): Concurrencia: dos usuarios reservan el mismo horario al mismo tiempo
- **E08-01** (critica, caso): Autorización: un usuario no ve los pedidos de otro
- **E08-04** (critica, caso): Borde de size: 50 aceptado y 51 rechazado o ajustado
- **E09-09** (critica, caso): Concurrencia: dos pagos simultáneos de la misma orden
- **E11-10** (critica, ambiguedad): ¿El descuento aplica a todas las unidades o solo a las que exceden el tramo?
- **E05-06** (importante, caso): Pasada la hora, el correo vuelve a poder enviar mensajes
- **E07-10** (importante, caso): Sala inexistente
- **E08-09** (importante, caso): Rango de fechas invertido (desde posterior a hasta)
- **E09-10** (importante, caso): No se exponen datos de la tarjeta en respuestas ni mensajes de error
- **E09-11** (importante, ambiguedad): ¿Qué pasa si la pasarela no responde (timeout) y el estado del cobro es incierto?
- **E10-06** (importante, caso): Eliminar dos veces el mismo comentario
- **E10-09** (importante, ambiguedad): ¿Qué pasa con las respuestas (hilos) de un comentario eliminado?
- **E11-08** (importante, caso): Lista de items vacía
- **E13-03** (importante, ambiguedad): ¿Qué se busca (productos, usuarios, documentos) y en qué campos?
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
- **E13-07** (deseable, ambiguedad): ¿Es una búsqueda web, de API o ambas?
- **E13-08** (deseable, caso): Búsqueda sin resultados
- **E14-07** (deseable, ambiguedad): ¿Se agrupan en resúmenes? ¿Cuál es el contenido e idioma?

## Detecciones inestables

Ninguna.
