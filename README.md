# Agente QA · Fase 1: el cerebro

Recibe una historia de usuario y genera casos de prueba (API y web) con
ambigüedades, supuestos y prioridades. Los resultados salen en JSON y en CSV
(se abre directo en Excel).

## Estructura

```
agente-qa/
├── prompts/qa_system_prompt.md   ← el "cerebro": aquí entrenas al agente
├── historias/                    ← historias de prueba (agrega las tuyas)
├── resultados/                   ← cada ejecución crea una carpeta con fecha
├── qa_agent.py                   ← el script
└── requirements.txt
```

## Instalación

```bash
cd agente-qa
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Crea tu clave de API en https://console.anthropic.com y configúrala:

```bash
export ANTHROPIC_API_KEY="tu-clave"         # Mac / Linux
setx ANTHROPIC_API_KEY "tu-clave"           # Windows (abre otra terminal después)
```

Nunca pongas la clave dentro del código ni la subas a GitHub.

## Uso

```bash
python qa_agent.py historias/ --dry-run                  # ver qué se envía, sin gastar
python qa_agent.py historias/02_crear_producto_api.md    # una historia
python qa_agent.py historias/                            # todas
```

Para cambiar de modelo: `export QA_MODEL="claude-haiku-5-5"` (más barato y rápido).
Procesar las 5 historias cuesta unos pocos centavos de dólar.

## Ejercicios de esta fase

La meta no es que el código funcione (ya funciona), sino que entiendas qué
cambia el comportamiento del agente. Anota todo en `BITACORA.md`.

1. **Línea base.** Ejecuta las 5 historias. Abre los CSV y lee los casos como si
   fueras el QA que los va a ejecutar. ¿Cuáles son útiles? ¿Cuáles sobran? ¿Qué
   le faltó?
2. **La historia ambigua.** Revisa `05_reportes_ambigua`. ¿Detectó que la
   historia es mala y preguntó lo correcto, o inventó requisitos?
3. **Un cambio a la vez.** Modifica una sola cosa del prompt y vuelve a
   ejecutar. Ideas: quita la sección "Ejemplo de un buen caso"; agrega "máximo 12
   casos"; borra la regla "No inventes requisitos". Compara con la línea base.
4. **Consistencia.** Ejecuta la misma historia 3 veces. ¿Los casos importantes
   aparecen siempre o a veces sí y a veces no? Esto te prepara para la Fase 3.
5. **Modelo.** Compara Sonnet contra Haiku en calidad, tiempo y tokens.
6. **Tus historias.** Agrega 2 o 3 historias reales de tu trabajo o de un
   proyecto que conozcas. Son las que más te van a enseñar.
7. **El esquema.** Agrega un campo nuevo al esquema en `qa_agent.py`, por
   ejemplo `"automatizable": boolean`, y observa cómo el modelo lo llena.

## Plantilla de bitácora

```markdown
## Experimento N - fecha
- Cambio: (qué modifiqué)
- Hipótesis: (qué espero que pase)
- Resultado: (qué pasó, con números si se puede: casos, tokens, avisos)
- Conclusión: (lo mantengo o lo revierto, y por qué)
```

## Lo que viene

- **Fase 2:** interfaz sencilla y exportación a Excel con formato.
- **Fase 3:** conjunto de evaluación con puntaje automático (el "entrenamiento" real).
- **Fase 4–5:** el agente genera pruebas en pytest (API) y Playwright (web), las
  ejecuta y redacta los reportes de bugs.
