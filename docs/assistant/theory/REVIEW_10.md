# Revisión de las 10 entradas de teoría más usadas (para Luciano)

Preparada el 2026-12-17 por Claude Code, a pedido de Luciano.

**Ninguna entrada está marcada `reviewed: true`:** lo hace Luciano cuando devuelve esta hoja (D5).

- **Código verificado:** rama `feat/theory-kb-agent` (código de `dev` 4733ddb, v0.3.2). Archivo:línea de ese árbol.
- **Orden:** uso en las corridas medidas (`theory_rank`).

**Leyenda:**
- ✅ con respaldo en el repo;
- ⚠️ respaldo parcial, o la frase dice más que el repo;
- ❌ sin respaldo;
- 🔎 física general: me parece dudoso o incompleto. No lo corregí.

---

## 1. `spade_stock_dc_motor` (spade_concept)

| # | Afirmación | Estado | Respaldo |
|---|---|---|---|
| 1 | Es la planta DC por defecto de SPADE, `dc_perm_ex_v2` | ⚠️ | `configs/assistant_catalog.yaml:215` ("The default DC plant of new simulations (decision E3)"). Pero el dataclass `Scenario` sigue con `dc_perm_ex_v1` por defecto (`src/driveflow/datagen/scenario.py:209`; CLAUDE.md, restricción 7). Es verdad para GUI, asistente y scripts, no para la API de Python |
| 2 | Motor DC de excitación permanente con los parámetros del port PMG 132 de gym-electric-motor | ✅ | `configs/plant_catalog.yaml:21` ("GEM, Heinzmann PMG 132 parameters"); `configs/assistant_catalog.yaml:213` ("GEM's PMG 132 port") |
| 3 | Convertidor de un cuadrante en conducción discontinua que corrige S-21 | ✅ | `configs/plant_catalog.yaml:21` ("discontinuous conduction (S-21 corrected; dcm_exact)"); `configs/assistant_catalog.yaml:214`; S-21 en `docs/SIMULATION_STABILITY_REPORT.md:316` |
| 4 | Sus controladores son un PI de velocidad y MPC | ✅ | `configs/plant_catalog.yaml:21`, `:40` (`dc_perm_ex_v2: [PI, MPC]`) |
| 5 | El catálogo lista punto nominal y límites, y el asistente los muestra en una tarjeta | ✅ | `src/driveflow/assistant/tools.py:163` (`stock_motor`: nominal_values, limits, supply_v); `src/driveflow/assistant/cards.py:46` |
| 6 | Limitación S-07: no puede frenar más rápido que la desaceleración en rueda libre | ⚠️ | La frase es literal de `configs/assistant_catalog.yaml:216`. Pero S-07 en `docs/SIMULATION_STABILITY_REPORT.md:302` dice otra cosa: las referencias negativas no se siguen (el motor queda en rueda libre) y por encima de ≈ 394 rad/s satura en 65 V. La entrada omite la saturación |
| 7 | (omisión) El catálogo también declara "Batch simulation only: no Gymnasium environment" | ⚠️ | `configs/assistant_catalog.yaml:216`; no está en la entrada |

**Nota de recuperación:** el sinónimo implícito "PMG 132" lleva a `spade_pmg132` (entrada 9), aunque este motor también tiene parámetros "PMG 132" (Heinzmann). Una pregunta "¿qué es el PMG 132?" puede confundir las dos plantas.

**Decisión:** ☐ OK ☐ cambiar: ______________________________

---

## 2. `spade_draft_and_confirmation` (spade_concept)

| # | Afirmación | Estado | Respaldo |
|---|---|---|---|
| 1 | El asistente prepara cada simulación como borrador; el panel muestra cada valor con su origen | ✅ | `src/driveflow/viz/views/assistant.py:15` ("the draft panel (each value with its origin chip)"); orígenes en `src/driveflow/assistant/draft.py:42` |
| 2 | Con el borrador completo, SPADE hace una propuesta ligada al hash de ese borrador exacto | ⚠️ | El hash sí: `src/driveflow/assistant/core/policy.py:92-93`. La propuesta, en cambio, la pide el **modelo** (herramienta `propose_*`), que solo es visible cuando el borrador está listo (`policy.py:111-113`). "SPADE hace" simplifica |
| 3 | Nada corre hasta que el usuario confirma con el botón Run o con un "sí" justo después de la propuesta | ✅ | `src/driveflow/viz/views/assistant.py:16`, `:312` (botón Run); `policy.py:153-158` (`AFFIRMATIVE`, "bare yes"); `policy.py:10-13` |
| 4 | Si el borrador cambia, la confirmación deja de coincidir y SPADE propone de nuevo | ⚠️ | La invalidación sí: `policy.py:115` (la herramienta de lanzamiento desaparece) y `policy.py:146-147` ("the draft changed after the user confirmed; propose again"). La nueva propuesta la hace el modelo, instruido por ese mensaje; no es automática |
| 5 | El modelo no tiene forma de confirmar en nombre del usuario | ✅ | `policy.py:12-13` ("set only by the interface layer … there is no tool for it"); `policy.py:140-145` |
| 6 | (omisión) Vía MCP, la confirmación se pide por elicitation | ⚠️ | `policy.py:60` y CLAUDE.md ("Only the user confirms"); no está en la entrada |

**Decisión:** ☐ OK ☐ cambiar: ______________________________

---

## 3. `buck_converter` (general_term)

Física general, sin afirmaciones sobre SPADE. **Contexto SPADE:** `buck_v1` es un buck síncrono **promediado** con cascada PI (`configs/plant_catalog.yaml:25`).

- 🔎 "La tensión de salida la fija el ciclo de trabajo": cierto en conducción continua (Vout = D·Vin). En conducción discontinua también depende de la carga. Falta esa condición.
- 🔎 "Un reductor síncrono … para reducir pérdidas": la ganancia es sobre todo a baja tensión de salida o corriente alta. Es correcto, pero general.
- 🔎 "Su control suele combinar un lazo externo de tensión con uno interno de corriente": es habitual (modo corriente). El control en modo tensión, con un solo lazo, también es común. "Suele" lo deja aceptable.
- Lo demás: sin observaciones.

**Decisión:** ☐ OK ☐ cambiar: ______________________________

---

## 4. `dpc` (general_term), **revisar con cuidado**

La entrada describe el **Direct Power Control clásico**: P y Q de un convertidor conectado a red, tabla de conmutación y frecuencia variable. *(acronym collision, AI-N68)*

- 🔎 **Posible desajuste con lo que SPADE simula.**
  - `vsc_dpc_v1` es un VSC con filtro LC y un **controlador neuronal entrenado** (`configs/plant_catalog.yaml:24`).
  - Está entrenado a 50 V, 50 Hz y **8 Ω de carga** (`src/driveflow/assistant/tools.py:62-63`), lo que sugiere un convertidor en isla que regula tensión, no uno conectado a red que regula P/Q.
  - El repo se contradice sobre la sigla:
    - `README.md:44` dice "Direct Power Control (DPC) neural network, ported from DPC4PowerElectronics"; *(acronym collision, AI-N68)*
    - `docs/design_ai_layer_transversal.md:28` dice "VSC + DPC (control predictivo diferenciable)".
  - Si el DPC de SPADE es *differentiable predictive control*, esta entrada explica otro controlador con la misma sigla. No lo verifiqué contra el repositorio original. Si se confirma, es un hallazgo nuevo (el siguiente ID libre es AI-N68).
- 🔎 "Sin lazos internos de corriente": correcto para el DPC clásico.
- 🔎 "Algunas variantes usan controladores predictivos o aprendidos": correcto, pero es justamente el caso de SPADE, y la entrada lo trata como secundario.

**Decisión:** ☐ OK ☐ cambiar: ______________________________

---

## 5. `spade_jobs_runs` (spade_concept)

| # | Afirmación | Estado | Respaldo |
|---|---|---|---|
| 1 | Las simulaciones largas corren como trabajos en una cola durable | ✅ | `src/driveflow/jobs/persistence.py:1` ("Durable job queue in SQLite"); `README.md:63` |
| 2 | Las atiende un proceso trabajador separado | ✅ | `src/driveflow/jobs/service.py:4-5` ("the worker process does"); `src/driveflow/viz/views/experiment_runs.py:6` |
| 3 | La página Experiment Runs muestra la cola y el historial | ✅ | `README.md:63`; `experiment_runs.py:74-81` |
| 4 | Cada corrida guarda el hash de su configuración y puede reproducirse | ✅ | `src/driveflow/jobs/worker.py:92` (`config_hash=spec.config_hash()`); `README.md:63` ("configuration hash, seed, versions, logs and a reproducible command") |
| 5 | Estados como en cola, en ejecución y terminado | ✅ | `src/driveflow/jobs/schemas.py:21-26`. Hay más: preparing, partially_completed, failed, cancelling, cancelled (`schemas.py:31-38`). "Como" lo deja correcto |
| 6 | El asistente informa el estado y muestra los resultados como tarjetas | ✅ | `src/driveflow/assistant/cards.py:17-18` (`get_job_status`, `summarize_results` en `CARD_TOOLS`), `cards.py:77-78` |
| 7 | (omisión útil) Un trabajo en cola no avanza si no hay un worker corriendo (botón *Start local worker*) | ⚠️ | `cards.py:85`; `README.md:131`. Es la duda más frecuente; quizá conviene agregarlo |

**Decisión:** ☐ OK ☐ cambiar: ______________________________

---

## 6. `foc` (general_term)

Sin afirmaciones sobre SPADE. **Contexto:** `pmsm_v1` usa FOC_MTPA y FOC_naive, con control de corriente dq cerca de la detención y sin lazo de velocidad (`configs/plant_catalog.yaml:23`, `:40`).

- 🔎 "Necesita el ángulo del rotor": exacto para la PMSM. En la de inducción el marco sigue el **flujo** del rotor, cuyo ángulo no es el mecánico (FOC indirecto: ángulo del rotor más deslizamiento). Mezcla los dos casos.
- 🔎 "Cada componente puede regularse con su propio PI, como una máquina DC": correcto como idea. Omite el desacople de los términos cruzados (ω·L·i).
- Lo demás: sin observaciones.

**Decisión:** ☐ OK ☐ cambiar: ______________________________

---

## 7. `mtpa` (general_term)

Sin afirmaciones sobre SPADE. **Contexto:** `pmsm_v1` es una PMSM **saliente** y compara FOC_MTPA con FOC_naive (i_d = 0) (`configs/plant_catalog.yaml:23`, `:40`; `src/driveflow/assistant/tools.py:60-61`).

- 🔎 "En una máquina con saliencia … i_d negativa": correcto para Ld < Lq (IPMSM, el caso habitual). Con Ld > Lq sería positiva. Es un matiz menor.
- 🔎 "Reduce las pérdidas en el cobre": correcto. No es lo mismo que minimizar las pérdidas totales (hierro), pero la entrada no lo afirma.
- Sin otras observaciones.

**Decisión:** ☐ OK ☐ cambiar: ______________________________

---

## 8. `mpc` (general_term)

Sin afirmaciones sobre SPADE. **Contexto:** MPC es controlador de las plantas DC (`configs/plant_catalog.yaml:21-22`).

- 🔎 Describe el MPC de horizonte con optimización continua. En electrónica de potencia es muy común el **FCS-MPC** (conjunto finito de estados de conmutación, enumeración en vez de optimización), y la entrada no lo menciona. No sé cuál implementa el MPC de SPADE sobre el motor DC; no lo verifiqué. Conviene que la entrada no contradiga a `docs/patch10_implementacion_mpc.md`.
- 🔎 "Las restricciones se manejan directamente": correcto.
- Lo demás: sin observaciones.

**Decisión:** ☐ OK ☐ cambiar: ______________________________

---

## 9. `spade_pmg132` (spade_concept)

| # | Afirmación | Estado | Respaldo |
|---|---|---|---|
| 1 | `dc_pmg132_v2`: motor DC de excitación permanente con los valores de la hoja de datos del Perm-Motor PMG 132 a 60 V | ✅ | `configs/plant_catalog.yaml:22`; `configs/assistant_catalog.yaml:224` |
| 2 | El mismo convertidor de un cuadrante en conducción discontinua que el motor de stock | ✅ | `configs/plant_catalog.yaml:21-22` (ambos `dcm_exact`, S-21 corregido) |
| 3 | Controladores PI y MPC | ✅ | `configs/plant_catalog.yaml:22`, `:40` |
| 4 | No la usan los conjuntos de diagnóstico ni los entornos Gym | ✅ | `configs/assistant_catalog.yaml:225` |
| 5 | Corre solo como simulación por lotes | ✅ | `configs/assistant_catalog.yaml:225` |
| 6 | Su v1 congelada se mantiene solo para reproducir resultados | ✅ | `configs/assistant_catalog.yaml:233` (decisión E3) |
| 7 | (omisión) Valores nominales: psi_e 0,181, 110 A, 20 N·m, 2870 min⁻¹ | — | `configs/assistant_catalog.yaml:234`. Mejor dejarlos fuera: la tarjeta de la planta los muestra desde el catálogo |

**Nota:** la misma ambigüedad "PMG 132" de la entrada 1. Una línea del tipo "no confundir con el motor de stock, que usa los parámetros PMG 132 de GEM (Heinzmann)" la evitaría.

**Decisión:** ☐ OK ☐ cambiar: ______________________________

---

## 10. `spade_simulated_label` (spade_concept)

| # | Afirmación | Estado | Respaldo |
|---|---|---|---|
| 1 | Todo resultado que produce SPADE viene de una simulación | ✅ | CLAUDE.md, restricciones 1 y 5; `README.md` |
| 2 | La interfaz etiqueta así todo resultado | ⚠️ | Las etiquetas existen (`src/driveflow/viz/theme/tokens.py:131`; pie de procedencia `src/driveflow/viz/components/provenance_footer.py:12-27`). "Todo" no lo verifiqué página por página. **Omisión:** hay variantes (SIMULATED · SURROGATE, · PLECS, · OPENMODELICA; CLAUDE.md, "GUI wording") |
| 3 | Las corridas que planifica el asistente llevan SIMULATED · AI-PLANNED | ✅ | `src/driveflow/jobs/handlers.py:117-121`; `src/driveflow/assistant/tools.py:31` |
| 4 | Las páginas de monitoreo están etiquetadas como simuladas | ✅ | `src/driveflow/viz/views/monitoring.py:3`, `:57` ("SIMULATED MONITORING") |
| 5 | La etiqueta la fija el código, no un modelo | ✅ | `src/driveflow/assistant/tools.py:31-36` ("a fixed label of the run"); `handlers.py:121` |
| 6 | Los resultados describen un modelo, no una máquina medida | ✅ | CLAUDE.md, restricción 1 ("No real data") |

**Decisión:** ☐ OK ☐ cambiar: ______________________________

---

## Resumen

- **Sin respaldo (❌):** ninguna afirmación.
- **Respaldo parcial (⚠️), 8 en total:**
  - stock 1: default solo en las entradas de usuario, no en `Scenario`;
  - stock 6: S-07 citado de forma incompleta;
  - stock 7: omisión de "batch only";
  - draft 2: la propuesta la pide el modelo;
  - draft 4: la nueva propuesta no es automática;
  - draft 6: omisión de la elicitation por MCP;
  - jobs 7: omisión del worker;
  - simulated 2: "todo" y las variantes de la etiqueta.
- **Física dudosa (🔎), lo más importante:**
  - `dpc` puede describir un controlador distinto del de SPADE; el repo se contradice sobre la sigla;
  - `mpc` no cubre el FCS-MPC;
  - `foc` mezcla el ángulo del rotor con el del flujo;
  - `buck` no aclara que Vout = D·Vin vale en conducción continua.
- **Ambigüedad de recuperación:** "PMG 132" (entradas 1 y 9).

---

# Cambios aplicados el 2026-12-17 (decisiones de Luciano)

**Estado de las entradas:** ninguna está marcada `reviewed: true`. En el campo `author` de cada una consta la corrección.

Las tablas de arriba son la verificación **anterior** a estos cambios; las líneas citadas son del árbol 4733ddb.

| Entrada | Cambio | Fuente |
|---|---|---|
| `dpc` | **Reescrita** como control predictivo diferenciable, con estos datos: | |
| | — política neuronal entrenada offline derivando a través del modelo diferenciable; el objetivo es al estilo MPC; no hay acciones etiquetadas | `src/driveflow/control/dpc/loss.py:1-11` |
| | — modelo del filtro: L 5,02 mH, R_f 2 Ω, C 15 µF, Ts 100 µs | `loss.py:9-11` |
| | — horizonte 5 | `loss.py:32` |
| | — 50 Hz | `loss.py:51` |
| | — entrenada a 50 V, 50 Hz y 8 Ω | `src/driveflow/assistant/tools.py:63` |
| | — checkpoints v3 (cerca de 8 Ω) y v4 (resto) | `src/driveflow/control/dpc/controller.py:42-49` |
| | — divergencia con R de 1 a 3 Ω | `docs/design_ai_layer_transversal.md:145` |
| | — cita: Li, Zhao, Novak, Wang y Blaabjerg, IEEE TPEL 2025 | decisión de Luciano |
| | — última línea: no es direct power control | | *(acronym collision, AI-N68)*
| | — sinónimos: "differentiable predictive control", "control predictivo diferenciable", "dpc4powerelectronics" | |
| `foc` | Distingue la PMSM (dq alineado con el flujo del imán; θe = p·θm) de la inducción (flujo del rotor; difiere del ángulo del rotor por el deslizamiento; FOC indirecto y directo). Menciona el desacople de los términos cruzados | `src/driveflow/sim/motors/permanent_magnet_synchronous_motor.py:115` (dε/dt = p·ω) |
| `buck_converter` | Vout = D·Vin solo en conducción continua; en discontinua depende de la carga. **Corrección a la instrucción:** el buck de SPADE (`buck_v1`) **no** modela la conducción discontinua. La entrada lo dice así | `src/driveflow/sim/buck_system.py:3-9` ("synchronous … never enters discontinuous conduction mode"); `configs/plant_catalog.yaml:25` |
| `mpc` | Distingue FCS-MPC y MPC de conjunto continuo. SPADE implementa **solo conjunto continuo**: | |
| | — MPC lineal del motor DC (QP, horizonte 20, tensión entre 0 y la alimentación) | `src/driveflow/control/mpc/controller.py:1-13`, `:51`, `:227` |
| | — CCS-MPC del VSC como referencia del DPC (QP sin restricciones en forma cerrada, recorte opcional de ±134 V) | `src/driveflow/control/mpc/vsc_ccs_mpc.py:1-18` |
| | — no hay FCS-MPC en `src/` ni en `configs/` | búsqueda `git grep -i "fcs\|finite control set"`, sin resultados en código |
| `mtpa` | Precisa Lq > Ld (IPMSM). Agrega que la PMSM de SPADE tiene saliencia, compara MTPA con i_d = 0 y supone Lq ≥ Ld | `configs/plant_catalog.yaml:23`, `:337`; `permanent_magnet_synchronous_motor.py:138` |
| `spade_stock_dc_motor` | Default en la GUI, el asistente y los scripts de datos DC, no en `Scenario` | `src/driveflow/viz/views/dc_motor.py:5`; `configs/assistant_catalog.yaml:215`; `experiments/generate_first_dataset.py:69`; `src/driveflow/datagen/scenario.py:209` |
| | S-07 completo: sin tensión negativa, las referencias negativas no se siguen y satura sobre ≈ 394 rad/s en 65 V | `docs/SIMULATION_STABILITY_REPORT.md:302` |
| | Solo lotes, sin Gymnasium | `configs/assistant_catalog.yaml:216` |
| | "Parámetros por defecto de GEM (Heinzmann PMG 132)" | `configs/plant_catalog.yaml:21`, `:99` |
| | Nueva línea: no es `dc_pmg132_v2` | |
| `spade_pmg132` | Nueva línea: no es el motor de stock (parámetros Heinzmann de GEM) | `configs/plant_catalog.yaml:21-22` |
| `spade_draft_and_confirmation` | La propuesta la pide el **modelo** y SPADE fija el hash | `src/driveflow/assistant/core/policy.py:92-93`, `:111-113` |
| | Si el borrador cambia, el lanzamiento se rechaza y se le indica al modelo que proponga de nuevo | `policy.py:115`, `:146-147` |
| | Confirmación por elicitation vía MCP | `src/driveflow/assistant/mcp_server.py:15-18` |
| `spade_jobs_runs` | Cola SQLite | `src/driveflow/jobs/persistence.py:1` |
| | Un trabajo no avanza sin worker | `src/driveflow/assistant/cards.py:85`; `README.md:131` |
| | Estados completos | `src/driveflow/jobs/schemas.py:21-38` |
| | Semilla, versiones, registros y comando reproducible | `README.md:63` |
| `spade_simulated_label` | Variantes de la etiqueta (SURROGATE, PLECS, OPENMODELICA) | `src/driveflow/viz/theme/tokens.py:124-129` |
| | "SIMULATED MONITORING" | `src/driveflow/viz/views/monitoring.py:57` |
| | Se quitó el "la interfaz etiqueta así todo resultado", que no está verificado página por página | |

**"PMG 132", cada planta a su entrada** (prueba `tests/assistant/test_theory_kb_agent.py::test_each_dc_plant_leads_to_its_own_entry`):
- stock: "heinzmann pmg 132", "gem pmg 132", "pmg 132 de gem";
- `spade_pmg132`: "perm-motor pmg 132", "pmg 132 datasheet", "hoja de datos pmg 132";
- "PMG 132" a secas sigue llevando a `spade_pmg132`, cuya última línea aclara la diferencia.

**AI-N68** (sigla DPC en el resto del repo) se corrigió en la rama `fix/AI-N68-dpc-name`, aparte de esta.

**También corregida por AI-N68 (fuera de las 10):** `spade_vsc_dpc` decía "Direct Power Control" (acronym collision); ahora dice control predictivo diferenciable y agrega 50 V, 50 Hz, 8 Ω (`src/driveflow/assistant/tools.py:63`). También quité "grid plant", porque la planta alimenta una carga resistiva.

---

# Ajuste del 2026-12-18 (decisión D1 de Luciano: gana el código)

Ninguna entrada está marcada como revisada.

| Entrada | Cambio | Fuente |
|---|---|---|
| `buck_converter` | Dice que Vout = D·Vin vale en conducción continua y que **la planta buck de SPADE modela solo la conducción continua**, sin conducción discontinua ni rizado de conmutación. La conducción discontinua se menciona solo como física general (un reductor con diodo con carga liviana) | `src/driveflow/sim/buck_system.py:3-9` ("averaged … synchronous … never enters discontinuous conduction mode") |
| `dpc` | La pérdida se describe tal como está en el código: suma, con igual peso, del error cuadrático de la tensión del condensador y del error cuadrático de la corriente del filtro respecto de la carga más la corriente reactiva del condensador, durante 5 pasos. **Sin términos de restricción y sin penalización del esfuerzo de control.** "Objetivo de seguimiento al estilo MPC" reemplaza a "el objetivo del MPC" | `src/driveflow/control/dpc/loss.py:124-146` (`voltage_loss`, `current_loss`, `tf.square`, sin recortes ni restricciones), `loss.py:32` (horizonte 5) |

**Pruebas** (`tests/assistant/test_theory_kb_agent.py`):
- `test_no_entry_says_spade_models_the_bucks_discontinuous_conduction`;
- `test_no_entry_claims_explicit_constraints_in_the_dpc_loss`.
