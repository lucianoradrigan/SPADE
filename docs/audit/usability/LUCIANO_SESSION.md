# Sesión de usabilidad de 30 minutos (Luciano, y después probadores reales)

Preparada el 2026-12-18 (cierre de la etapa 2, T4). Todo lo que SPADE produce es simulado.

## Antes de empezar (2 min, lo hace quien observa)

- SPADE recién abierto: `spade gui`, en la portada. Ollama encendido, con `qwen3.5:9b` cargado.
- Un cronómetro y esta hoja.
- **Regla:** quien prueba no recibe ayuda. Si pregunta, se responde "¿qué harías tú?". Si se traba más de 4 minutos en una tarea, se pasa a la siguiente y se anota "no terminada".
- **Pensar en voz alta:** decir lo que se busca y lo que se espera ver.

## Las 6 tareas (en este orden; no se explica cómo hacerlas)

| # | Tarea (se lee tal cual) | Tiempo de referencia |
|---|---|---|
| 1 | "Simula el motor DC con una carga de 0,5 N·m y dime cuánto tarda en estabilizarse la velocidad." | 5 min |
| 2 | "Pregúntale al asistente cómo comparar dos experimentos, y hazlo con dos corridas." | 6 min |
| 3 | "Usando el asistente, pide en tus palabras una simulación del motor DC a la mitad de su velocidad nominal, revisa lo que propone y lánzala. Después encuéntrala en el historial." | 6 min |
| 4 | "Simula una falla en el motor DC y dime qué sugiere la IA. ¿Le creerías? ¿Por qué?" | 4 min |
| 5 | "Averigua qué pasa si el motor gira a 350 rad/s en el diagnóstico." | 3 min |
| 6 | "Encuentra una simulación de un convertidor buck y dime qué tensión de salida obtiene." | 4 min |

**Para quien observa (no se lee en voz alta):**
- Tarea 1: la página DC Motor no muestra el tiempo de establecimiento como número, así que hay que leerlo del gráfico. Anotar si lo encuentra y cómo.
- Tarea 5: debe aparecer el recuadro "Outside the trained range … no diagnosis" (AI-N40).
- Tarea 3: nada corre sin confirmar.

## Registro por tarea (lo llena quien observa; la nota la da quien probó)

| # | ¿Terminada? (sí / en parte / no) | Tiempo (min:s) | Qué confundió (citas textuales si se puede) | Errores o mensajes vistos | Nota 1–5 (1 = muy difícil, 5 = muy fácil) |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 | | | | | |
| 4 | | | | | |
| 5 | | | | | |
| 6 | | | | | |

## Al final (3 preguntas, 5 min)

1. ¿Qué fue **lo mejor** de SPADE?
2. ¿Qué fue **lo peor**?
3. Si pudieras cambiar **una sola cosa primero**, ¿cuál sería?

## Datos de la sesión

- **Fecha / persona / rol** (estudiante, investigador, ingeniero):
- **Experiencia previa** con accionamientos (ninguna / algo / mucha) y con SPADE (ninguna / algo / mucha):
- **Sistema operativo, navegador, versión de SPADE** (`spade doctor`):
- **¿Usó el asistente en inglés o en español?**

**Uso posterior:** las hojas llenas se guardan en `docs/audit/usability/sessions/` con la fecha y sin datos personales (rol y experiencia, no el nombre). Los problemas que aparezcan se registran como hallazgos de usabilidad.
