# Reservar una sala (API)

**Como** empleado
**quiero** reservar una sala de reuniones
**para** asegurar un espacio en el horario que necesito.

## Criterios de aceptación
1. POST /api/reservas crea una reserva con sala_id, fecha, hora_inicio y hora_fin.
2. Solo los usuarios autenticados pueden reservar.
3. Una sala no puede tener dos reservas que se solapen en el mismo horario.
4. La duración mínima de una reserva es de 30 minutos y la máxima de 4 horas.
5. No se puede reservar en el pasado.
6. La respuesta exitosa devuelve 201 con el id de la reserva.
