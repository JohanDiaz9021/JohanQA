# Retiro de efectivo (API)

**Como** titular de una cuenta
**quiero** retirar efectivo desde un cajero
**para** disponer de mi dinero cuando lo necesite.

## Criterios de aceptación
1. POST /api/retiros descuenta el monto de la cuenta del usuario.
2. El monto debe ser múltiplo de 10.
3. El monto mínimo es 20 y el máximo por operación es 500.
4. No se puede retirar más que el saldo disponible.
5. El límite diario acumulado de retiros es 1,000.
6. Cada retiro exitoso genera un comprobante con un número único.
7. Solo el titular autenticado puede retirar de su cuenta.
