# R4: 10 before / after answers (explain first, D6)

Requests that are not in any evaluation set (max char 5-gram Jaccard 0.25 to the reserved cases). One turn each, seed 0, fresh session, `qwen3.5:9b`. **Before:** `dev` cd1ec3b. **After:** `feat/R4-explain-first` 827a1a4. Measured 2026-12-13. Everything SPADE produces is simulated.

R4 did **not** pass its pre-registered criteria (see `r4_explain_first_results.md`); these pairs are for Luciano to read, not a verdict.

## 1. What does the Alert History page let me do? (en)

**Before**

> The Alert History page lets you review past alerts in a filterable and exportable log.

**After**

> The Alert History page (or component) in SPADE allows you to view and manage alerts generated during simulation runs. Specifically, it provides: 1. **Alert tracking**: Shows active alerts with their severity levels (e.g., CRITICAL, WARNING) 2. **Acknowledgement capability**: You can acknowledge alerts by operators without resolving them

## 2. ¿Para qué sirve la página Alert History? (es)

**Before**

> Según la documentación de SPADE, la página **Alert History** (Historial de alertas) se utiliza para mostrar una tabla con el historial de alertas del sistema.

**After**

> La página **Alert History** (Historial de alertas) en SPADE sirve para mostrar una tabla con el historial de alertas activas y pasadas del sistema. Según la documentación, esta tabla (`ServerAgent.alert_history`) registra eventos de monitoreo como detección de anomalías, confirmación por parte del operador y resolución de alertas. En particular: - Permite ver el estado de cada alerta (activa, reconocida, resuelta). - Ayuda a rastrear la evolución de los eventos críticos durante una simulación. Esta información es clave para el diagnóstico y la gestión del estado del sistema en tiempo real dentro de SPADE.

## 3. How does SPADE keep a run reproducible? (en)

**Before**

> SPADE ensures reproducibility by simulating every result without real hardware.

**After**

> Each run is recorded in a durable job queue with its exact command line and environment state, so it can be re-executed identically. The system uses frozen dataclasses with strict schema validation to prevent accidental changes between runs.

## 4. ¿Cómo hace SPADE para que una corrida sea reproducible? (es)

**Before**

> No encontré documentación específica sobre cómo SPADE garantiza la reproducibilidad de las corridas en los resultados de búsqueda.

**After**

> SPADE no tiene documentación explícita sobre los mecanismos específicos que utiliza para garantizar la reproducibilidad de las corridas de simulación (como semillas aleatorias o seeds). En general, para lograr reproducibilidad en simulaciones electrónicas, se suelen fijar parámetros como: - Semillas aleatorias (random seeds) para procesos estocásticos - Parámetros de simulación fijos (paso de tiempo, tolerancias) - Configuraciones deterministas de los controladores Si necesitas simular algo concreto con SPADE, puedo ayudarte a configurar la planta y los parámetros.

## 5. Why does a PI controller need an anti-windup clamp? (en)

**Before**

> General background (not SPADE's documentation):
> 
> A PI controller needs an anti-windup clamp because of integral windup: when the controller output saturates (e.g., hits actuator limits), the error persists and keeps integrating, causing the internal state to grow far beyond what's needed. When the error finally reverses sign, that accumulated integral term must be discharged before the controller can respond correctly, which creates a delay and overshoot. The anti-windup clamp prevents this by limiting or resetting the integral term when saturation is detected, ensuring faster recovery and better transient performance.
> 
> SPADE offers tuning for PI controllers with anti-windup options in its controller configuration tools.

**After**

> General background (not SPADE's documentation):
> 
> A PI (Proportional-Integral) controller needs an anti-windup clamp to prevent the integral term from accumulating excessive error when the actuator saturates. When a system output hits its physical limit—such as a motor reaching maximum voltage or current—the controller continues integrating the error, causing the internal state to "wind up." This stored excess is then released slowly once saturation ends, leading to large overshoots and slow recovery.
> Anti-windup mechanisms stop this by clamping the integral term when saturation occurs, either by back-calculation (feeding back the difference between commanded and actual output) or by limiting the integrator's range. This keeps the controller responsive and stable during transients and prevents prolonged oscillations after disturbances.

## 6. ¿Por qué un controlador PI necesita anti-windup? (es)

**Before**

> Contexto general (no es documentación de SPADE):
> 
> Un controlador PI (Proporcional-Integral) necesita anti-windup porque la acción integral acumula el error durante periodos donde la señal de salida está saturada (por ejemplo, cuando el actuador alcanza su límite físico). Sin protección, esta acumulación continúa incluso cuando la salida ya no puede aumentar más, lo que genera un "windup" o rebote excesivo al salir de la saturación, causando respuestas lentas y oscilaciones.
> 
> El anti-windup previene esto deteniendo o reduciendo la integración del error cuando la señal está en límites, permitiendo que el controlador recupere rápidamente su comportamiento normal una vez que el sistema vuelve a operar dentro de los rangos normales. Esto mejora significativamente la estabilidad y el rendimiento del sistema de control.
> 
> En cuanto a lo que ofrece SPADE sobre este tema, consultaré su documentación específica para ver si hay información adicional disponible.

**After**

> Contexto general (no es documentación de SPADE):
> 
> Un controlador PI necesita anti-windup porque cuando la señal de salida del controlador alcanza el límite físico del actuador (como un motor que no puede girar más rápido), la integral del error sigue acumulándose aunque ya no esté afectando la salida real. Esto causa que, cuando el error cambie de signo, el controlador tarde mucho tiempo en corregirse porque debe "desacumular" esa integral excedente antes de poder responder adecuadamente al nuevo error.
> El anti-windup previene esta acumulación excesiva limitando la señal de entrada a la integral cuando el actuador está saturado, o bien desviando parte del error hacia una variable interna que no afecta la salida real. Esto permite que el controlador recupere su respuesta más rápido cuando las condiciones cambian y evita picos repentinos en la salida al salir de la saturación.

## 7. What can the RL Lab benchmark against? (en)

**Before**

> From SPADE's documentation (see the card):

**After**

> From SPADE's documentation (see the card):

## 8. ¿Contra qué compara el RL Lab a sus agentes? (es)

**Before**

> Si te interesa aprender sobre aprendizaje por refuerzo (RL) en general o cómo se implementa en plataformas de control, puedo explicarte los conceptos básicos y qué ofrece SPADE en ese ámbito. ¿Te gustaría saber más sobre eso?

**After**

> Los límites de SPADE para este pedido están en la tarjeta (texto de las herramientas).

## 9. Explain what a surrogate plant is in SPADE. (en)

**Before**

> In SPADE, a **surrogate plant** is a learned model that approximates the behavior of a native (real) plant, typically for simulation purposes when PLECS or other high-fidelity models are unavailable or too slow.

**After**

> In SPADE, a **surrogate plant** is a simplified mathematical model used to approximate the behavior of a real physical system (the actual plant) during controller design and tuning. It allows engineers to test control strategies without needing access to the full, complex, or computationally expensive real-world model. The surrogate plant captures the essential dynamics relevant to the control objectives while ignoring less critical details, making simulations faster and more manageable. This approach is particularly useful when the exact parameters of the physical system are uncertain or when the real system is too complex to model directly. According to SPADE's documentation, this concept is part of its modeling philosophy for efficient controller development.

## 10. Explica qué es una planta sustituta en SPADE. (es)

**Before**

> No tengo documentado el concepto de "planta sustituta" en el catálogo de SPADE.

**After**

> No he encontrado documentación específica sobre "planta sustituta" en los archivos de SPADE después de dos búsquedas diferentes. Por lo tanto, no puedo confirmar qué es una planta sustituta según la documentación oficial de SPADE.
