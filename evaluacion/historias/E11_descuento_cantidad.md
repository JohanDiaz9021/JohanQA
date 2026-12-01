# Cotización con descuento por cantidad (API)

**Como** cliente mayorista
**quiero** cotizar una compra con descuento por cantidad
**para** conocer el total antes de comprar.

## Criterios de aceptación
1. POST /api/cotizaciones recibe una lista de items con producto_id y cantidad.
2. Por cada producto: de 1 a 9 unidades no hay descuento; de 10 a 49 unidades, 5 %; de 50 unidades en adelante, 10 %.
3. La cantidad debe ser un entero mayor que 0.
4. El total se redondea a 2 decimales.
5. Si algún producto no existe, se devuelve 404 y no se calcula nada.
