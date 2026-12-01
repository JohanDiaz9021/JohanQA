# Crear producto (API)

**Como** administrador de la tienda
**quiero** crear productos mediante la API
**para** publicarlos en el catálogo.

## Criterios de aceptación
1. POST /api/productos crea un producto con nombre, precio y stock.
2. El nombre es obligatorio y tiene máximo 100 caracteres.
3. El precio debe ser mayor a 0.
4. El stock no puede ser negativo.
5. Solo los usuarios con rol "admin" pueden crear productos.
6. La respuesta exitosa devuelve 201 con el producto creado y su id.
