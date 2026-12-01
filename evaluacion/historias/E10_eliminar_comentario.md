# Eliminar un comentario (API)

**Como** usuario de la plataforma
**quiero** poder eliminar comentarios
**para** retirar contenido que no debería estar publicado.

## Criterios de aceptación
1. DELETE /api/comentarios/{id} elimina un comentario.
2. El autor del comentario puede eliminarlo.
3. Un moderador puede eliminar cualquier comentario.
4. Cualquier otro usuario recibe 403.
5. Si el comentario no existe se devuelve 404.
6. La eliminación es lógica: el comentario queda marcado como eliminado y deja de mostrarse.
7. Solo los usuarios autenticados pueden usar el endpoint.
