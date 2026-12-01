# Pago con tarjeta (API)

**Como** cliente
**quiero** pagar mi orden con tarjeta
**para** completar mi compra.

## Criterios de aceptación
1. POST /api/pagos recibe orden_id y el token de la tarjeta (nunca el número completo).
2. El monto cobrado es el total de la orden.
3. Una orden ya pagada no puede pagarse de nuevo.
4. Si la pasarela rechaza la tarjeta, la orden sigue pendiente y se devuelve 402.
5. Si la misma petición se reenvía por un fallo de red, no se debe cobrar dos veces.
6. Solo el dueño de la orden puede pagarla.
