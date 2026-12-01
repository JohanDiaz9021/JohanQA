# Listar pedidos (API)

**Como** cliente
**quiero** consultar la lista de mis pedidos
**para** conocer el estado de mis compras.

## Criterios de aceptación
1. GET /api/pedidos devuelve los pedidos del usuario autenticado.
2. Soporta paginación con los parámetros page y size; size vale 10 por defecto y 50 como máximo.
3. Se puede filtrar por estado: pendiente, enviado o entregado.
4. Se puede filtrar por rango de fechas con los parámetros desde y hasta.
5. Los resultados se ordenan del más reciente al más antiguo.
6. Un usuario solo puede ver sus propios pedidos.
