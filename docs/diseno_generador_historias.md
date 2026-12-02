# Diseño: generador de historias y portada

Estado: **diseño y núcleo hechos, sin medir con el modelo real.** La interfaz (portada y pestaña) está pendiente de aprobar este documento.

## Para qué

Hoy el agente QA empieza en la historia de usuario. Pero una persona de QA a veces llega a un proyecto que no tiene historias
escritas. Este paso toma la **descripción del proyecto** (por ejemplo: «sistema de costos: login, asignar proyecto, registrar
horas…») y propone las historias, con sus criterios de aceptación y las preguntas que haría al equipo. Las historias, una vez
revisadas, entran al agente QA.

```
descripción del proyecto → [Generador de historias] → historias + preguntas → revisión humana → [Agente QA] → casos → Excel
```

## Reglas de diseño (las del proyecto, aplicadas aquí)

| Regla | Cómo se cumple |
|---|---|
| La IA propone, la persona decide | Toda historia sale con estado `propuesta`; no pasa al agente QA sin aprobarla |
| No usar IA donde basta el código | Ids, estado, estructura, criterios verificables y datos inventados los valida el código |
| No inventar | El prompt prohíbe cifras, rutas, roles y mensajes que el contexto no menciona; lo que falte se marca `[POR DEFINIR]` y se convierte en pregunta |
| Medir en vez de suponer | Criterios fijados abajo, antes de medir |
| Cada fase termina con algo que funciona | Primero el núcleo (hecho), luego la interfaz, luego la medición |

## Por qué no es un chat

Un chat abierto gasta una solicitud por mensaje y el límite gratuito es de 20 al día. El flujo es **una entrada, una salida
editable**: la persona describe el proyecto una vez; el modelo devuelve preguntas, supuestos e historias en una sola
solicitud; la persona edita. Con la caché, repetir la misma descripción no gasta cuota. Si algún día se quiere conversar para
refinar, será una segunda etapa, medida aparte.

## Qué devuelve el modelo

`resumen` · `preguntas` (cada una con su `impacto`) · `supuestos` · `historias` (título, rol, quiero, para, capa, prioridad,
criterios). El **código** asigna `HU-001…` y el estado: no se confía en que el modelo numere bien.

## Qué valida el código (sin IA)

- Estructura: título, rol, quiero y para presentes; entre 2 y 8 criterios por historia; títulos no repetidos.
- Criterios verificables: avisa de «funciona correctamente», «es rápido», etc.
- **Datos inventados:** rutas, archivos y cifras con unidad que la descripción no menciona. A diferencia de un caso de prueba,
  aquí no hay excusa de «valor límite»: 9 horas cuando el contexto dice 8 también es un invento.
- Datos `[POR DEFINIR]` pendientes: aviso de resolverlos con el equipo antes de generar pruebas.
- Cero preguntas: aviso de «¿de verdad estaba todo definido?».

## Portada y navegación (pendiente de aprobar)

Una pantalla de inicio con la caja de texto al centro y atajos debajo. **Cada atajo hace algo real**; lo que no exista se
muestra deshabilitado y marcado «pendiente», no fingido.

```
        ¿Qué quieres probar hoy?
   ┌──────────────────────────────────────────────┐
   │ Describe tu proyecto o pega una historia…  ↑ │
   └──────────────────────────────────────────────┘
   [Historia → casos]  [Generar historias]  [Revisar y exportar]  [Agente de pruebas*]  [Demo]
                                                                   * pendiente en la app
```

Decisión: **portada que lleva a la pantalla actual**, no sustituto. La pantalla actual y sus pruebas no cambian. Se implementa
con `st.navigation`: `app.py` pasa a ser la portada y la pantalla actual se mueve a su propia página.

Riesgos que hay que probar al construirla: que `AppTest` soporte `st.navigation` (las pruebas de interfaz actuales dependen de
él), que el estado de sesión sobreviva al cambio de página, y que el comando `streamlit run app.py` no cambie.

## Medición (criterios fijados ANTES de medir)

**Conjunto:** 4 descripciones de proyecto distintas (dominio, tamaño y capa), cada una con una lista de **flujos esperados**
(lo que cualquier analista incluiría) y de **huecos esperados** (reglas que la descripción deja sin definir a propósito). Las
escribe la autora del proyecto o se redactan y ella las revisa. 3 repeticiones por proyecto = 12 solicitudes. Puntuación por
palabras clave, como en el evaluador.

| Medida | Criterio de éxito |
|---|---|
| Cobertura de flujos esperados | 80 % o más |
| Historias de más (que no corresponden a nada descrito) | 1 o menos por proyecto |
| Datos inventados (avisos del código) | 1 o menos por proyecto |
| Huecos esperados que aparecen en las preguntas | 50 % o más, y al menos 3 preguntas por proyecto |
| Historias con 2 a 8 criterios verificables | 90 % o más |

**Si no se cumple:** se anota igual, con la causa probable. Cualquier cambio de prompt después de ver resultados se vuelve a
medir con un proyecto nuevo que no se haya usado para ajustar.

## Límites conocidos de antemano

- La IA no conoce el negocio: sus historias son un **borrador** para acelerar, no un requisito validado.
- Las pruebas generadas desde historias inventadas por la IA comprueban la historia, no la necesidad real. Por eso la
  aprobación humana de la historia es obligatoria y la interfaz lo hará visible.
- Las descripciones de proyectos reales de una empresa **no se suben al repositorio**: la evaluación usa proyectos inventados.

## Avance

- [x] Prompt (`prompts/generador_historias.md`)
- [x] Núcleo: esquema, generación con caché, validaciones, salida en el formato del agente QA (`generador_historias.py`)
- [x] 30 pruebas con modelos falsos, con comprobación de mutación
- [ ] Pestaña «Generar historias» y portada
- [ ] Conjunto de 4 proyectos con flujos y huecos esperados
- [ ] Medición con el modelo real y registro en la bitácora
