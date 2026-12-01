# Transferencia entre cuentas (API)

**Como** cliente del banco
**quiero** transferir dinero a otra cuenta
**para** pagarle a otras personas.

## Criterios de aceptación
1. POST /api/transferencias recibe cuenta_origen, cuenta_destino y monto.
2. No se puede transferir más del saldo disponible.
3. El monto mínimo es 1.00 y el máximo diario es 5,000.00.
4. La cuenta de origen debe pertenecer al usuario autenticado.
5. Al completar, se descuenta el monto del origen y se suma al destino.
