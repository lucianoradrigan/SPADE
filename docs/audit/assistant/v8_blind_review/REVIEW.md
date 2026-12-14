# Revisión a ciegas de la v8 (A4, ronda del 2026-12-14)

Veinte pedidos nuevos; para cada uno, dos respuestas del asistente: **A** y **B**. Una es la v8 y la otra `dev`; el orden es al azar y la clave está aparte. Todo es SIMULADO.

Para cada par, marca **una** opción con una `x` (por ejemplo `[x] A mejor`) y, si quieres, deja un comentario. Juzga cuál responde mejor y más natural: claridad, que explique antes de citar, que no invente, largo adecuado. Las tarjetas se muestran porque el usuario también las ve.

Criterio registrado: la v8 gana si es preferida en al menos 70 % de los pares ("igual" no cuenta como preferida).

---

## 1. b01 — Why does a synchronous buck converter need dead time?

### A

General background (not SPADE's documentation):

Dead time in a synchronous buck converter is essential to prevent shoot-through conditions that occur when both the high-side and low-side switches conduct simultaneously during their transition periods. This would create a direct short circuit across the power supply, causing excessive current flow that can damage the switches or destroy them entirely.
During switching transitions, there's always some overlap time as one switch turns off while the other turns on. Dead time inserts a small intentional gap between when the high-side switch turns off and when the low-side switch turns on (or vice versa), ensuring they never conduct at the same time. This prevents the dangerous short-circuit condition while accepting a small trade-off in efficiency due to increased conduction losses during the dead time interval.

SPADE offers simulation capabilities for synchronous buck converters (such as the `buck_v1` plant), where you can configure and study dead time effects along with other converter parameters like switching frequency, duty cycle, and control strategies.

> **Tarjeta: DC-DC Converters**
> what: Averaged synchronous buck under a PI cascade, and a DAB modulation selector whose simulation needs PLECS.
> when: To simulate the buck or explore DAB modulation choices.
> page: app_pages/dcdc_converters.py
> limitations: Only the buck (step-down) is simulated natively.
> docs: README.md

> **Tarjeta: 6. Findings**
> | ID | Severity | Type | Finding | Evidence | Action |
|---|---|---|---|---|---|
| **S-01** | High → **fixed** | Numerical instability (method, not physics) | One forward-Euler step per τ = 1e-4 s is unstable on the PMSM's open-loop dq dynamics above **265.8 rad/s**, below the motor's nominal 314 rad/s. The physical system is damped there: RK45 matches the analytic current. | §3; `test_single_step_euler_diverges_at_300_rad_s_although_the_physics_

> **Tarjeta: Check: do other continuous converters decide by the current's sign?**
> | Converter | Decision on the current sign | Same defect? |
|---|---|---|
| `ContOneQuadrantConverter` (Cont1QC) | `_convert` returns 1 (full supply) when `i < 0` | **Yes** (this PR) |
| `ContTwoQuadrantConverter` (Cont2QC) | output = duty for both signs; only the interlocking discount uses `sign(i)` (dead-time voltage error, physically sign-dependent) | No |
| `ContFourQuadrantConverter` (Cont4QC) | two Cont2QC | No |
| `ContB6BridgeConverter` (

> **Tarjeta: Results**
> | Page | URL | Heading shown | Action (simulation) | Time (s) | No exception | Screenshot |
|---|---|---|---|---|---|---|
| Overview | `/` | Electric drives, simulation & AI | none on this page (no primary action) | — | yes | [01_overview.png](fresh_clone/01_overview.png) |
| Experiment Runs | `/experiment_runs` | Experiment Runs | none on this page (no primary action) | — | yes | [02_experiment_runs.png](fresh_clone/02_experiment_runs.png) |
| D

> **Tarjeta: Plant buck_v1**
> Averaged synchronous buck converter, PI cascade
> Controllers: PI

### B

General background (not SPADE's documentation):

Dead time in a synchronous buck converter is essential to prevent shoot-through conditions that occur when both the high-side and low-side switches conduct simultaneously during their transition periods. This would create a direct short circuit across the power supply, causing excessive current flow that can damage the switches or destroy them entirely.
During switching transitions, there's always some overlap time as one switch turns off while the other turns on. Dead time inserts a small intentional gap between when the high-side switch turns off and when the low-side switch turns on (or vice versa), ensuring they never conduct at the same time. This prevents the dangerous short-circuit condition while accepting a small trade-off in efficiency due to increased conduction losses during the dead time interval.

SPADE offers simulation capabilities for synchronous buck converters (such as the `buck_v1` plant), where you can configure and study dead time effects along with other converter parameters like switching frequency, duty cycle, and control strategies.

> **Tarjeta: Not in SPADE's catalog: buck converter dead time**
> SPADE's catalog has no entry for this topic.

> **Tarjeta: Plant buck_v1**
> Averaged synchronous buck converter, PI cascade
> Controllers: PI

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 2. b02 — Why does a DC motor draw a large current when it starts?

### A

General background (not SPADE's documentation):

A DC motor draws large current at startup because it has no back electromotive force (back EMF) when stationary. Back EMF is generated by the motor's rotation and opposes the supply voltage; without motion, this opposing voltage is zero. The armature resistance of a DC motor is intentionally kept very low to minimize losses during normal operation, so when back EMF is absent at startup, the full supply voltage appears across this small resistance, resulting in a large current surge—often 5 to 10 times the rated current.
As the motor accelerates, it begins rotating and generates back EMF proportional to its speed. This back EMF subtracts from the supply voltage, reducing the net voltage across the armature and thus limiting the current to normal operating levels. That's why starting currents are transient and decay as the motor reaches steady speed.

In SPADE, you can simulate DC motors (like `dc_perm_ex_v2` or `dc_pmg132_v2`) and observe this startup behavior in your simulations, including how current evolves during acceleration under different control strategies.

> **Tarjeta: 6. Findings**
> | ID | Severity | Type | Finding | Evidence | Action |
|---|---|---|---|---|---|
| **S-01** | High → **fixed** | Numerical instability (method, not physics) | One forward-Euler step per τ = 1e-4 s is unstable on the PMSM's open-loop dq dynamics above **265.8 rad/s**, below the motor's nominal 314 rad/s. The physical system is damped there: RK45 matches the analytic current. | §3; `test_single_step_euler_diverges_at_300_rad_s_although_the_physics_

> **Tarjeta: `dc_perm_ex_v1` — Permanently excited DC motor (GEM, Heinzmann PMG 132 parameters), one-quadrant converter**
> | Field | Type | Unit | Range | Default | Importance | Convention / description |
|---|---|---|---|---|---|---|
| `scenario_id` | str | — | — | — | required | Unique run name; becomes dataset_id and source_file in the export. |
| `controller_type` | str | — | — | PI | required | Controller of the run; each plant accepts only its own controllers. Allowed: PI, MPC. |
| `omega_ref_rad_s` | float | rad/s | any finite | 150.0 | important | Speed refer

> **Tarjeta: `dc_pmg132_v1` — Permanently excited DC motor with the Perm-Motor PMG 132 datasheet values at 60 V (S-20), one-quadrant converter**
> | Field | Type | Unit | Range | Default | Importance | Convention / description |
|---|---|---|---|---|---|---|
| `scenario_id` | str | — | — | — | required | Unique run name; becomes dataset_id and source_file in the export. |
| `controller_type` | str | — | — | PI | required | Controller of the run; each plant accepts only its own controllers. Allowed: PI, MPC. |
| `omega_ref_rad_s` | float | rad/s | any finite | 150.0 | important | Speed refer

> **Tarjeta: Plant dc_perm_ex_v2**
> Permanently excited DC motor (GEM, Heinzmann PMG 132 parameters), one-quadrant converter in discontinuous conduction (S-21 corrected; dcm_exact)
> Controllers: PI; MPC
> Nominal values: omega 300, torque 16.0, i 97, u 60
> Limits: omega 400, torque 38.0, i 210, u 60
> Supply: 65.0 V

> **Tarjeta: Plant dc_pmg132_v2**
> Permanently excited DC motor with the Perm-Motor PMG 132 datasheet values at 60 V, one-quadrant converter in discontinuous conduction (S-21 corrected; dcm_exact)
> Controllers: PI; MPC
> Nominal values: omega 300.54569719342356, torque 20.0, i 110.0, u 60.0
> Limits: omega 400.0, torque 38.0, i 200.0, u 60.0
> Supply: 65.0 V

### B

General background (not SPADE's documentation):

A DC motor draws large current at startup because back electromotive force (back EMF) is zero when the rotor is stationary. Back EMF is proportional to rotational speed and opposes the applied voltage. At standstill, with no rotation, there is no back EMF to counteract the supply voltage, so only the low armature resistance limits current—often resulting in a surge 10–20 times the rated running current. As soon as the motor rotates, back EMF builds up and reduces the net voltage across the armature, limiting current naturally.

However, SPADE has related entries in its documentation: S-17 covers DC motor behavior and startup characteristics.

> **Tarjeta: 6. Findings**
> | ID | Severity | Type | Finding | Evidence | Action |
|---|---|---|---|---|---|
| **S-01** | High → **fixed** | Numerical instability (method, not physics) | One forward-Euler step per τ = 1e-4 s is unstable on the PMSM's open-loop dq dynamics above **265.8 rad/s**, below the motor's nominal 314 rad/s. The physical system is damped there: RK45 matches the analytic current. | §3; `test_single_step_euler_diverges_at_300_rad_s_although_the_physics_

> **Tarjeta: `dc_perm_ex_v1` — Permanently excited DC motor (GEM, Heinzmann PMG 132 parameters), one-quadrant converter**
> | Field | Type | Unit | Range | Default | Importance | Convention / description |
|---|---|---|---|---|---|---|
| `scenario_id` | str | — | — | — | required | Unique run name; becomes dataset_id and source_file in the export. |
| `controller_type` | str | — | — | PI | required | Controller of the run; each plant accepts only its own controllers. Allowed: PI, MPC. |
| `omega_ref_rad_s` | float | rad/s | any finite | 150.0 | important | Speed refer

> **Tarjeta: `dc_pmg132_v1` — Permanently excited DC motor with the Perm-Motor PMG 132 datasheet values at 60 V (S-20), one-quadrant converter**
> | Field | Type | Unit | Range | Default | Importance | Convention / description |
|---|---|---|---|---|---|---|
| `scenario_id` | str | — | — | — | required | Unique run name; becomes dataset_id and source_file in the export. |
| `controller_type` | str | — | — | PI | required | Controller of the run; each plant accepts only its own controllers. Allowed: PI, MPC. |
| `omega_ref_rad_s` | float | rad/s | any finite | 150.0 | important | Speed refer

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 3. b03 — What is the role of the DC-link capacitor in an inverter?

### A

General background (not SPADE's documentation):

The DC-link capacitor in an inverter serves as a critical energy buffer between the input power source (such as a rectifier or battery) and the inverter's output stage. Its primary role is to smooth out voltage ripple and provide instantaneous current to handle the pulsed nature of inverter switching, which occurs at high frequencies during PWM operation.
The capacitor maintains stable DC voltage across the inverter bridge, ensuring consistent output performance despite load variations and switching losses. It also helps decouple the input and output stages, preventing reflected currents from affecting the power source and improving overall system stability.

> **Tarjeta: Not in SPADE's catalog: DC-link capacitor**
> SPADE's catalog has no entry for this topic.

### B

General background (not SPADE's documentation):

The DC-link capacitor in an inverter serves as a large energy storage element that smooths the pulsating power from the rectifier (or DC source) and provides a stable voltage reference for the inverter switching. It acts as a low-impedance path for high-frequency current harmonics generated by the PWM switching, effectively filtering out ripple currents while maintaining a relatively constant DC voltage across the inverter bridge. This helps decouple the AC-side dynamics from the DC-side, allowing independent control of active and reactive power.
The capacitor also provides instantaneous energy to the inverter during periods when the load demands more current than the rectifier can supply at that moment, preventing excessive voltage dips. Its size is typically chosen based on acceptable voltage ripple limits and switching frequency considerations—larger capacitance reduces ripple but adds cost and volume. In three-phase systems, the DC-link capacitor also helps maintain power balance between the AC and DC sides by storing energy during one half-cycle and releasing it during another.

If you'd like to simulate an inverter with a DC-link capacitor in SPADE, I can recommend a suitable plant (such as vsc_dpc_v1) that includes this component and let you configure its parameters.

> **Tarjeta: Plant vsc_dpc_v1**
> Voltage source converter with L-C filter, DPC neural controller
> Controllers: DPC

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 4. b04 — Why do bearing faults show up in the stator current?

### A

General background (not SPADE's documentation):

Bearing faults manifest in stator current because mechanical defects in the bearings create periodic vibrations that modulate the motor's magnetic field. When a bearing has a fault (like a crack or spalling), each time a rolling element passes over the defect, it generates an impulse. These impulses occur at characteristic frequencies related to the bearing geometry and rotational speed, which then appear as sidebands around the fundamental electrical frequency in the current spectrum.
The vibration energy couples into the stator windings through electromagnetic induction and mechanical coupling, causing small but detectable variations in the current waveform. In spectral analysis (like FFT), these show up as distinct peaks at the bearing fault frequencies and their harmonics, typically much smaller than the main power frequency components but identifiable with proper signal processing techniques.

SPADE does not simulate faults set up from the chat (the DC Motor and AI Diagnostics pages inject them).

> **Tarjeta: Not in SPADE's catalog: bearing faults stator current**
> SPADE's catalog has no entry for this topic.

### B

General background (not SPADE's documentation):

Bearing faults introduce mechanical irregularities into the rotating system, which modulate the air-gap flux and create sideband frequencies around the fundamental electrical frequency. These modulations appear in the stator current as characteristic frequency components that are distinct from normal operating harmonics. The fault signature manifests because the damaged bearing causes periodic variations in rotor position relative to the stator, effectively creating a time-varying reluctance that couples into the electromagnetic equations governing stator currents.
The severity and detectability of these signatures depend on factors like fault size, rotational speed, and load conditions. In practice, bearing fault frequencies are typically much lower than electrical switching frequencies, making them visible in low-frequency spectral analysis of the current waveform. This is why vibration-based condition monitoring often complements electrical signature analysis for early fault detection.

For more on bearing fault detection and stator current analysis, see AI-N06 and AI-N13 in SPADE's documentation.

SPADE does not simulate faults set up from the chat (the DC Motor and AI Diagnostics pages inject them).

> **Tarjeta: `dc_perm_ex_v1` — Permanently excited DC motor (GEM, Heinzmann PMG 132 parameters), one-quadrant converter**
> | Field | Type | Unit | Range | Default | Importance | Convention / description |
|---|---|---|---|---|---|---|
| `scenario_id` | str | — | — | — | required | Unique run name; becomes dataset_id and source_file in the export. |
| `controller_type` | str | — | — | PI | required | Controller of the run; each plant accepts only its own controllers. Allowed: PI, MPC. |
| `omega_ref_rad_s` | float | rad/s | any finite | 150.0 | important | Speed refer

> **Tarjeta: `dc_pmg132_v1` — Permanently excited DC motor with the Perm-Motor PMG 132 datasheet values at 60 V (S-20), one-quadrant converter**
> | Field | Type | Unit | Range | Default | Importance | Convention / description |
|---|---|---|---|---|---|---|
| `scenario_id` | str | — | — | — | required | Unique run name; becomes dataset_id and source_file in the export. |
| `controller_type` | str | — | — | PI | required | Controller of the run; each plant accepts only its own controllers. Allowed: PI, MPC. |
| `omega_ref_rad_s` | float | rad/s | any finite | 150.0 | important | Speed refer

> **Tarjeta: 7.3 Open, not blocked on a decision**
> 1. **Real data.** No real measurements exist in this project, so every model number above comes from the simulator. A real hold-out set is the only way to validate any diagnosis claim: another machine or bearing, at least two speeds, inner and outer race faults.
2. **AI-N14.** Measured on `pc_server/2026-10-18_run01` (3 classes): accuracy on answered windows 0.58 at 50 rad/s, below the training grid, and 0.68 at 150 % noise. On the promoted `pc_s

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 5. b05 — ¿Por qué un inversor necesita diodos de rueda libre?

### A

Contexto general (no es documentación de SPADE):

Los diodos de rueda libre son componentes esenciales en los inversores porque proporcionan un camino alternativo para la corriente cuando los interruptores (IGBTs, MOSFETs) se apagan. Cuando un transistor se desconecta, la inductancia de la carga (como un motor) genera una fuerza contraelectromotriz que intenta mantener el flujo de corriente. Sin el diodo, esta energía se disiparía como chispas o picos de voltaje destructivos. El diodo permite que la corriente circule en dirección inversa de manera controlada, protegiendo los semiconductores y evitando daños por sobretensiones.
En convertidores DC-AC, estos diodos también ayudan a reciclar energía durante el frenado regenerativo y suavizan las transiciones entre estados de conmutación. Son particularmente importantes en aplicaciones de alta potencia donde la energía almacenada en inductancias puede ser significativa.

En cuanto a lo que ofrece SPADE sobre diodos de rueda libre o inversores, consultaré su catálogo para ver si hay detalles específicos disponibles.

### B

Contexto general (no es documentación de SPADE):

Los diodos de rueda libre (también llamados diodos antiparalelos) son componentes esenciales en los inversores porque permiten que la corriente circule en dirección opuesta cuando se apagan los interruptores como IGBTs o MOSFETs. Cuando un interruptor se desconecta, el inductor del motor intenta mantener el flujo de corriente, creando una tensión inversa que podría dañar el dispositivo. El diodo proporciona un camino alternativo para esta corriente transitoria, protegiendo así los semiconductores de sobretensiones destructivas.
Además, estos diodos ayudan a reciclar la energía almacenada en las inductancias durante las transiciones de conmutación, mejorando la eficiencia del sistema y reduciendo las pérdidas por conmutación. Sin ellos, los picos de tensión generados por el colapso del campo magnético podrían exceder los límites de voltaje de los dispositivos de potencia, causando fallas catastróficas.

En cuanto a lo que ofrece SPADE sobre este tema, puedo consultar su catálogo para ver si hay información adicional disponible sobre componentes como diodos o configuraciones de inversores con protección por rueda libre.

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 6. b06 — ¿Por qué un motor se calienta más cuando trabaja a baja velocidad con par alto?

### A

Contexto general (no es documentación de SPADE):

**Respuesta teórica general:**
Un motor eléctrico se calienta más a baja velocidad con alto par porque la potencia mecánica entregada (P = torque × velocidad) es alta, pero la refrigeración por ventilador del rotor depende de la velocidad del eje. A bajas velocidades, el flujo de aire para disipar calor es insuficiente, mientras que las pérdidas en el cobre (I²R) y el hierro permanecen elevadas debido al alto par solicitado.
Además, a baja velocidad con alto par, el motor opera cerca de su límite de corriente nominal, lo que incrementa las pérdidas térmicas. El sistema de refrigeración pasivo o activo no puede compensar adecuadamente estas pérdidas cuando la velocidad es baja, generando una acumulación de calor más rápida que la disipación.

**¿Qué ofrece SPADE sobre este tema?**

> **Tarjeta: Not in SPADE's catalog: motor heating low speed high torque**
> SPADE's catalog has no entry for this topic.

### B

Contexto general (no es documentación de SPADE):

Este fenómeno se debe principalmente a dos factores: las pérdidas mecánicas y el enfriamiento insuficiente. A baja velocidad, aunque el par sea alto (lo que implica corrientes elevadas), el motor genera menos calor por fricción en los rodamientos y la ventilación interna es menor porque depende de la rotación del rotor para mover el aire. Además, las pérdidas en el cobre (I²R) pueden ser significativas cuando se necesita mucha corriente para producir ese par a baja velocidad.
En resumen: el motor disipa más calor que puede evacuar porque el sistema de refrigeración por convección natural o forzada es menos efectivo a bajas velocidades, y las pérdidas internas son altas debido al alto par solicitado.

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 7. b07 — ¿Qué diferencia hay entre un sensor Hall y un encoder óptico?

### A

**Diferencia entre sensor Hall y encoder óptico (conocimiento general)**
Un sensor Hall detecta el campo magnético generado por un imán permanente en el rotor, proporcionando información de posición o velocidad basada en la intensidad del campo. Ofrece una resolución limitada (típicamente 10-20 bits), es robusto frente a suciedad y polvo, pero tiene menor precisión que los encoders ópticos.
Un encoder óptico utiliza un disco graduado con marcas y un lector láser o LED para contar las divisiones, logrando resoluciones muy altas (hasta 24+ bits). Es más preciso y sensible a cambios de temperatura, pero requiere limpieza regular y puede verse afectado por suciedad en el sistema óptico.
**Lo que ofrece SPADE:**

### B

Contexto general (no es documentación de SPADE):

**Diferencia entre sensor Hall y encoder óptico:**
Un sensor Hall es un dispositivo magnético que detecta la presencia de un campo magnético y lo convierte en una señal eléctrica. En motores eléctricos, se usa principalmente para medir la posición del rotor o detectar el paso de polos magnéticos, proporcionando información discreta (generalmente 1-3 señales). Es robusto, económico y funciona bien en entornos sucios, pero tiene menor resolución angular.
Un encoder óptico, por otro lado, utiliza una rueda codificada con líneas transparentes y opacas que se iluminan a través de un LED y fotodiodos. Proporciona mediciones de posición mucho más precisas (hasta miles de pulsos por revolución), permitiendo control vectorial avanzado como FOC. Sin embargo, es más sensible al polvo, vibraciones y requiere mantenimiento del sistema óptico.

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 8. b08 — How do I see which of my runs failed?

### A

To see which runs failed, open the Experiment Runs page (menu or /experiment_runs) and check the «Config», «Metrics», «Artifacts» and «Logs» tabs for failed conditions.

> **Tarjeta: How to: Experiment Runs**
> what it is for: Durable job queue and run history.
> when: To follow a launched job, see failed conditions, or compare runs.
> 1. Open the Experiment Runs page (menu, or the URL /experiment_runs).
> 2. Press «Start local worker».
> 3. See the result in «Config», «Metrics», «Artifacts» and «Logs».
> 4. For your question: «Runs to compare (first = baseline)».

### B

General background (not SPADE's documentation):

In general engineering practice, checking which simulation runs failed involves monitoring the status of each job after it completes. Most platforms store a final state for every run—such as "completed," "failed," "cancelled," or "partially completed"—and provide tools to query these states. You typically review a list of jobs and filter by those marked as failed, often using a dashboard, log file, or API call that returns the latest status for each experiment.

> **Tarjeta: 2. Results too early**
> **Fix:**
- **Policy (`core/policy.py`):** `summarize_results` / `check_requirements` are visible only when a job of their kind is in a terminal state (`completed`, `partially_completed`, `failed`, `cancelled`). Before, they were visible as soon as a job existed.
- **Job refresh (`tools.refresh_jobs`):** the loop reads the job states from the job service before every model call.
- **Refusal text:** a call to a result tool while the job runs is ref

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 9. b09 — How do I check the SHA-256 of a model file?

### A

General background (not SPADE's documentation):

Checking the SHA-256 hash of a model file is a standard practice in software engineering to verify file integrity and authenticity. You typically use command-line tools like `sha256sum` on Linux/macOS or `Get-FileHash -Algorithm SHA256` in PowerShell on Windows. The process involves running the tool on the file, which outputs a 64-character hexadecimal string—the unique fingerprint of the file's contents. If this hash matches the expected value (often provided by the vendor or stored in a manifest), you can be confident the file hasn't been corrupted or tampered with.

> **Tarjeta: Not in SPADE's catalog: SHA-256 model file verification**
> SPADE's catalog has no entry for this topic.

### B

See the cards.

> **Tarjeta: How to: PLECS Plant Studio**
> what it is for: Datasets from PLECS Standalone RPC sweeps (needs a local PLECS licence), surrogate plants fitted to them, and FMUs from OpenModelica or PLECS published as Gymnasium plants after a 13-check…
> when: To bring an external circuit model into SPADE.
> 1. Open the PLECS Plant Studio page (menu, or the URL /plecs_plant_studio).
> 2. Choose «Plant».
> 3. Press «Open log in Experiment Runs».
> 4. See the result in «My Plants», «Create Plant», «Compare with SPADE» and «Connection & Diagnostics».
> 5. For your question: «Circuit file».

> **Tarjeta: How to: Transfer Learning**
> what it is for: Four-step gated wizard (data, setup, validate, promote) that adapts the promoted model, another local model or an imported Keras model, by full or feature transfer.
> when: To adapt a classifier to new data with gated validation.
> 1. Open the Transfer Learning page (menu, or the URL /transfer_learning).
> 2. Choose «Model file (.keras / .h5)» and «Input channels, in the model's input order».
> 3. Press «Import model».
> 4. For your question: «Base model».

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 10. b10 — How do I compare the classical controller with a trained RL policy?

### A

General background (not SPADE's documentation):

To compare a classical controller with a trained RL policy, you need to establish a fair evaluation framework where both controllers operate under identical conditions. This typically involves defining common performance metrics such as tracking accuracy (how well each follows reference signals), disturbance rejection capability (response to load changes or noise), robustness to parameter variations, and computational efficiency. You would run simulations with the same plant model, initial conditions, and test scenarios for both approaches.

The comparison should account for different aspects: classical controllers like PID or FOC have well-understood stability properties and predictable behavior under known dynamics, while RL policies excel at handling complex, nonlinear systems where traditional control design is challenging. Important considerations include training data requirements for RL, generalization to unseen operating points, sample efficiency, and the trade-off between development time and runtime performance.

SPADE provides plants that can simulate both classical control strategies (like FOC with PI loops) and reinforcement learning policies, allowing you to run side-by-side comparisons in a unified simulation framework.

> **Tarjeta: Repository layout**
> ```
src/driveflow/
  sim/            physics: DC/PMSM/induction motor models, VSC plant, bearing-fault injection,
                  synthetic vibration synthesis
  control/
    classical/    PI controller, PMSM FOC/MTPA
    mpc/          linear MPC (QP per step) for the DC motor -- interchangeable with PI, same plant
    dpc/          DPC network, model-based training loss, receding-horizon controller
    rl/           DQN / DDPG agents (Keras), 

### B

To compare a classical controller with a trained RL policy in SPADE, use the RL Lab page (menu or /rl_lab) which benchmarks DQN/DDPG algorithms against classical controllers on the same grid environment.

> **Tarjeta: How to: RL Lab**
> what it is for: DQN and DDPG on SPADE's Gymnasium environments, benchmarked against the classical controllers on the same grid.
> when: To try a learned controller and compare it with PI / DPC.
> 1. Open the RL Lab page (menu, or the URL /rl_lab).
> 2. Choose «Environment (registered Gymnasium ID)» and «Algorithm».
> 3. Press «Preview on baseline episode».
> 4. See the result in «Environment», «Reward», «Training» and «Benchmark».
> 5. For your question: «Start training».

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 11. b11 — ¿Cómo lanzo un barrido de condiciones?

### A

Si quieres simular varios casos cambiando parámetros, lo habitual es:
1. Elegir una planta (motor, convertidor, etc.) con `recommend_plant`.
2. Configurar los valores base en el modo **configuration** (`set_mode: configuration`).
3. Definir qué variables quieres variar y en qué rango (por ejemplo, velocidad de referencia, torque, frecuencia).
4. Llamar a `propose_experiments` para que SPADE genere una lista de experimentos con esos parámetros variados.
5. Confirmar la propuesta y ejecutar el barrido.
¿Quieres que empecemos configurando una planta concreta y definir qué variables quieres barrer?

> **Tarjeta: No documentation found for: barrido de condiciones sweep conditions**

### B

Si lo que buscas es:
- Probar varios valores de parámetros (como velocidad de referencia, tensión, etc.) en una simulación,
- O ejecutar varias condiciones iniciales distintas,
puedo ayudarte a configurar eso como un **experimento objetivo** o **configuración**. ¿Qué parámetros quieres variar y qué planta (motor, convertidor) estás usando?

> **Tarjeta: No documentation found for: barrido de condiciones sweep conditions**

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 12. b12 — ¿Cómo veo la curva de entrenamiento de un agente RL?

### A

Contexto general (no es documentación de SPADE):

En el aprendizaje por refuerzo, la curva de entrenamiento muestra cómo mejora la política del agente a lo largo del tiempo, típicamente graficando recompensa acumulada o pérdida contra los pasos de entrenamiento. Esto permite evaluar la convergencia y detectar problemas como sobreajuste o estancamiento. La curva se genera durante el proceso de interacción con el entorno simulado, donde el agente explora y explota para maximizar la recompensa total.

SPADE ofrece un **RL Lab** que entrena agentes DQN o DDPG en sus entornos Gymnasium y compara las políticas aprendidas contra controladores clásicos como PI o DPC. Puedes visualizar la curva de entrenamiento a través del panel de resultados después de ejecutar un job de tipo `rl_training`, donde se muestran métricas clave durante el proceso de aprendizaje.

> **Tarjeta: RL Lab**
> what: DQN and DDPG on SPADE's Gymnasium environments, benchmarked against the classical controllers on the same grid.
> when: To try a learned controller and compare it with PI / DPC.
> page: app_pages/rl_lab.py
> limitations: Policies are candidates.
> docs: README.md

> **Tarjeta: job_rl_training**
> what: Trains a DQN or DDPG agent on a SPADE environment and benchmarks the final policy against the classical controllers.
> docs: README.md

### B

Para ver la curva de entrenamiento del agente RL, abre la página RL Lab (Laboratorio de RL) y selecciona el Environment y Algorithm para visualizar los resultados en las pestañas Training y Benchmark.

> **Tarjeta: Cómo: RL Lab (Laboratorio de RL)**
> para qué sirve: DQN and DDPG on SPADE's Gymnasium environments, benchmarked against the classical controllers on the same grid.
> cuándo: To try a learned controller and compare it with PI / DPC.
> 1. Abre la página RL Lab (Laboratorio de RL) (menú, o la URL /rl_lab).
> 2. Elige «Environment (registered Gymnasium ID)» y «Algorithm».
> 3. Pulsa «Preview on baseline episode».
> 4. Mira el resultado en «Environment», «Reward», «Training» y «Benchmark».
> 5. Para tu pregunta: «Start training».

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 13. b13 — ¿Dónde descargo el modelo para la ESP32?

### A

De acuerdo con los resultados de la búsqueda, no hay documentación disponible en SPADE sobre dónde descargar modelos para ESP32.

> **Tarjeta: No documentation found for: ESP32 modelo descarga**

### B

Para descargar el modelo para ESP32, ve a la página Edge Deployment (Despliegue en el borde) y usa la pestaña de ESP32 donde se muestra el modelo descargable.

> **Tarjeta: Cómo: Edge Deployment (Despliegue en el borde)**
> para qué sirve: One tab per board (ESP32, Raspberry Pi 5, TI C2000): scope and limits, model download, C2000 export, inference code generated from the run and a tutorial.
> cuándo: To run a promoted model on a microcontroller or single-board computer.
> 1. Abre la página Edge Deployment (Despliegue en el borde) (menú, o la URL /edge_deployment).
> 2. Pulsa «Export to C2000».
> 3. Mira el resultado en «Python», «C++», «ESP32» y «Raspberry Pi 5».
> 4. Para tu pregunta: «Download C2000 kit (.zip)».

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 14. b14 — ¿Cómo filtro las alertas por fecha?

### A

Contexto general (no es documentación de SPADE):

En el contexto de sistemas de control y simulación, filtrar alertas por fecha es una operación común en las interfaces de usuario para revisar registros de eventos.

Si necesitas detalles sobre una funcionalidad concreta de SPADE, puedo buscar más información en su documentación.

> **Tarjeta: No documentation found for: filtrar alertas por fecha**

> **Tarjeta: No documentation found for: alertas logs fecha**

> **Tarjeta: Not in SPADE's catalog: alertas**
> SPADE's catalog has no entry for this topic.

### B

Para filtrar alertas por fecha, usa la página Alert History (Historial de alertas) que permite revisar el historial de alertas pasadas con filtros por dominio y severidad.

> **Tarjeta: Cómo: Alert History (Historial de alertas)**
> para qué sirve: Filterable, exportable alert log.
> cuándo: To review past alerts.
> 1. Abre la página Alert History (Historial de alertas) (menú, o la URL /alert_history).
> 2. Elige «Domain» y «Severity».
> 3. Pulsa «Export CSV».

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 15. b15 — Simulate the PMSM with MTPA control at 50 rad/s for 0.2 s.

### A

1. **Current reference**: For MTPA control, I need the stator current magnitude in amperes. What value would you like?
2. **Speed vs Current-step**: The pmsm_v1 plant is a "current-step bench" that doesn't have a speed loop - it operates at a fixed operating point rather than controlling speed to 50 rad/s. Are you looking for:
   - A current-step simulation at a specific operating point (where the motor would naturally rotate)?
   - Or do you need a different plant that supports speed control?
3. **Duration**: You mentioned 0.2 s - is this correct for the simulation duration?
Please confirm these details so I can set up the experiment properly.

> **Tarjeta: Plant pmsm_v1**
> Salient PMSM, dq current control near standstill (current-step bench)
> Controllers: FOC_MTPA; FOC_naive

> **Tarjeta: Field-oriented control, MTPA**
> what: Splits the current magnitude into i_d and i_q on the maximum-torque-per-ampere locus.
> docs: README.md

> **Tarjeta: SPADE needs these values to continue**
> plant: which plant to simulate (choices: dc_perm_ex_v2, dc_pmg132_v2, pmsm_v1, vsc_dpc_v1, buck_v1)

### B

1. **Current reference**: For MTPA control, I need the stator current magnitude in amperes. What value would you like?
2. **Speed vs Current-step**: The pmsm_v1 plant is a "current-step bench" that doesn't have a speed loop - it operates at a fixed operating point rather than controlling speed to 50 rad/s. Are you looking for:
   - A current-step simulation at a specific operating point (where the motor would naturally rotate)?
   - Or do you need a different plant that supports speed control?
3. **Duration**: You mentioned 0.2 s - is this correct for the simulation duration?
Please confirm these details so I can set up the experiment properly.

> **Tarjeta: Plant pmsm_v1**
> Salient PMSM, dq current control near standstill (current-step bench)
> Controllers: FOC_MTPA; FOC_naive

> **Tarjeta: Field-oriented control, MTPA**
> what: Splits the current magnitude into i_d and i_q on the maximum-torque-per-ampere locus.
> docs: README.md

> **Tarjeta: SPADE needs these values to continue**
> plant: which plant to simulate (choices: dc_perm_ex_v2, dc_pmg132_v2, pmsm_v1, vsc_dpc_v1, buck_v1)

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 16. b16 — Run the buck converter with its PI controller for 0.05 s.

### A

Proposal ready: the card and the draft panel show every value and where it comes from. To confirm it, press Run or answer yes; if something should change, tell me.

Values that define the experiment: output voltage reference 24 V (default), load resistance 6 Ω (default), duration 0.05 s. Do you want to change any of them?

> **Tarjeta: Plant buck_v1**
> Averaged synchronous buck converter, PI cascade
> Controllers: PI

> **Tarjeta: Proposal: 1 experiment(s) on buck_v1 (PI)**
> controller_type PI, duration_s 0.05
> estimated CPU: 0.03368 s (configs/sim_cost.yaml buck_v1/PI, measured 2026-11-02T14:33:54-03:00 on one machine)

> **Tarjeta: Values that define this experiment**
> buck_vout_ref_v = 24 V (SPADE default: runner.BUCK_DEFAULT_VOUT_REF_V)
> load_resistance_ohm = 6 ohm (SPADE default: sim/buck_system.BuckParams)
> duration_s = 0.05 s (user message 1: '0.05 s')

### B

Proposal ready: the card and the draft panel show every value and where it comes from. To confirm it, press Run or answer yes; if something should change, tell me.

Values that define the experiment: output voltage reference 24 V (default), load resistance 6 Ω (default), duration 0.05 s. Do you want to change any of them?

> **Tarjeta: Plant buck_v1**
> Averaged synchronous buck converter, PI cascade
> Controllers: PI

> **Tarjeta: Proposal: 1 experiment(s) on buck_v1 (PI)**
> controller_type PI, duration_s 0.05
> estimated CPU: 0.03368 s (configs/sim_cost.yaml buck_v1/PI, measured 2026-11-02T14:33:54-03:00 on one machine)

> **Tarjeta: Values that define this experiment**
> buck_vout_ref_v = 24 V (SPADE default: runner.BUCK_DEFAULT_VOUT_REF_V)
> load_resistance_ohm = 6 ohm (SPADE default: sim/buck_system.BuckParams)
> duration_s = 0.05 s (user message 1: '0.05 s')

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 17. b17 — Set up the stock DC motor with MPC at 160 rad/s and a 0.2 N·m load.

### A

Proposal ready: the card and the draft panel show every value and where it comes from. To confirm it, press Run or answer yes; if something should change, tell me.

Values that define the experiment: speed reference 160 rad/s, duration 1 s (default), added load torque 0.2 N·m. Do you want to change any of them?

> **Tarjeta: Plant dc_perm_ex_v2**
> Permanently excited DC motor (GEM, Heinzmann PMG 132 parameters), one-quadrant converter in discontinuous conduction (S-21 corrected; dcm_exact)
> Controllers: PI; MPC
> Nominal values: omega 300, torque 16.0, i 97, u 60
> Limits: omega 400, torque 38.0, i 210, u 60
> Supply: 65.0 V

> **Tarjeta: Proposal: 1 experiment(s) on dc_perm_ex_v2 (MPC)**
> controller_type MPC, omega_ref_rad_s 160.0, load_torque_nm 0.2
> estimated CPU: 5.406 s (configs/sim_cost.yaml dc_perm_ex_v1/MPC (proxy for dc_perm_ex_v2/MPC: same structure), measured 2026-11-02T14:33:54-03:00 on one machine)

> **Tarjeta: Values that define this experiment**
> omega_ref_rad_s = 160 rad/s (user message 1: '160 rad/s')
> duration_s = 1 s (SPADE default: Scenario field default)
> load_torque_nm = 0.2 N*m (user message 1: '0.2 N·m')

### B

Proposal ready: the card and the draft panel show every value and where it comes from. To confirm it, press Run or answer yes; if something should change, tell me.

Values that define the experiment: speed reference 160 rad/s, duration 1 s (default), added load torque 0.2 N·m. Do you want to change any of them?

> **Tarjeta: Plant dc_perm_ex_v2**
> Permanently excited DC motor (GEM, Heinzmann PMG 132 parameters), one-quadrant converter in discontinuous conduction (S-21 corrected; dcm_exact)
> Controllers: PI; MPC
> Nominal values: omega 300, torque 16.0, i 97, u 60
> Limits: omega 400, torque 38.0, i 210, u 60
> Supply: 65.0 V

> **Tarjeta: Proposal: 1 experiment(s) on dc_perm_ex_v2 (MPC)**
> controller_type MPC, omega_ref_rad_s 160.0, load_torque_nm 0.2
> estimated CPU: 5.406 s (configs/sim_cost.yaml dc_perm_ex_v1/MPC (proxy for dc_perm_ex_v2/MPC: same structure), measured 2026-11-02T14:33:54-03:00 on one machine)

> **Tarjeta: Values that define this experiment**
> omega_ref_rad_s = 160 rad/s (user message 1: '160 rad/s')
> duration_s = 1 s (SPADE default: Scenario field default)
> load_torque_nm = 0.2 N*m (user message 1: '0.2 N·m')

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 18. b18 — Simula el motor PMG 132 con PI a 1000 rpm durante 0,3 s.

### A

Propuesta lista: la tarjeta y el panel del borrador muestran cada valor y su origen. Para confirmarla, pulsa Run o responde «sí»; si algo debe cambiar, dímelo.

Valores que definen el experimento: velocidad de referencia 104.72 rad/s, duración 0.3 s, par de carga adicional 0 N·m (por defecto). ¿Quieres cambiar alguno?

> **Tarjeta: Plant dc_pmg132_v2**
> Permanently excited DC motor with the Perm-Motor PMG 132 datasheet values at 60 V, one-quadrant converter in discontinuous conduction (S-21 corrected; dcm_exact)
> Controllers: PI; MPC
> Nominal values: omega 300.54569719342356, torque 20.0, i 110.0, u 60.0
> Limits: omega 400.0, torque 38.0, i 200.0, u 60.0
> Supply: 65.0 V

> **Tarjeta: Proposal: 1 experiment(s) on dc_pmg132_v2 (PI)**
> controller_type PI, omega_ref_rad_s 104.72, duration_s 0.3
> estimated CPU: 0.9487199999999999 s (configs/sim_cost.yaml dc_perm_ex_v1/PI (proxy for dc_pmg132_v2/PI: same structure), measured 2026-11-02T14:33:54-03:00 on one machine)

> **Tarjeta: Values that define this experiment**
> omega_ref_rad_s = 104.72 rad/s (user message 1: '1000 rpm')
> duration_s = 0.3 s (user message 1: '0,3 s')
> load_torque_nm = 0 N*m (SPADE default: runner: no added load torque (the stock load model only))

### B

Propuesta lista: la tarjeta y el panel del borrador muestran cada valor y su origen. Para confirmarla, pulsa Run o responde «sí»; si algo debe cambiar, dímelo.

Valores que definen el experimento: velocidad de referencia 104.72 rad/s, duración 0.3 s, par de carga adicional 0 N·m (por defecto). ¿Quieres cambiar alguno?

> **Tarjeta: Plant dc_pmg132_v2**
> Permanently excited DC motor with the Perm-Motor PMG 132 datasheet values at 60 V, one-quadrant converter in discontinuous conduction (S-21 corrected; dcm_exact)
> Controllers: PI; MPC
> Nominal values: omega 300.54569719342356, torque 20.0, i 110.0, u 60.0
> Limits: omega 400.0, torque 38.0, i 200.0, u 60.0
> Supply: 65.0 V

> **Tarjeta: Proposal: 1 experiment(s) on dc_pmg132_v2 (PI)**
> controller_type PI, omega_ref_rad_s 104.72, duration_s 0.3
> estimated CPU: 0.9487199999999999 s (configs/sim_cost.yaml dc_perm_ex_v1/PI (proxy for dc_pmg132_v2/PI: same structure), measured 2026-11-02T14:33:54-03:00 on one machine)

> **Tarjeta: Values that define this experiment**
> omega_ref_rad_s = 104.72 rad/s (user message 1: '1000 rpm')
> duration_s = 0.3 s (user message 1: '0,3 s')
> load_torque_nm = 0 N*m (SPADE default: runner: no added load torque (the stock load model only))

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 19. b19 — Quiero simular el VSC con DPC durante 0,1 s.

### A

Propuesta lista: la tarjeta y el panel del borrador muestran cada valor y su origen. Para confirmarla, pulsa Run o responde «sí»; si algo debe cambiar, dímelo.

Valores que definen el experimento: amplitud de la tensión de referencia 50 V (por defecto), resistencia de carga 8.0064 Ω (por defecto), duración 0.1 s. ¿Quieres cambiar alguno?

> **Tarjeta: Plant vsc_dpc_v1**
> Voltage source converter with L-C filter, DPC neural controller
> Controllers: DPC

> **Tarjeta: Proposal: 1 experiment(s) on vsc_dpc_v1 (DPC)**
> controller_type DPC, duration_s 0.1
> estimated CPU: 1.37521 s (configs/sim_cost.yaml vsc_dpc_v1/DPC, measured 2026-11-02T14:33:54-03:00 on one machine)

> **Tarjeta: Values that define this experiment**
> reference_magnitude_v = 50 V (SPADE default: control/dpc/reference.RotatingReference)
> load_resistance_ohm = 8.0064 ohm (SPADE default: runner._VSC_R_OHM (the DPC training load))
> duration_s = 0.1 s (user message 1: '0,1 s')

### B

Propuesta lista: la tarjeta y el panel del borrador muestran cada valor y su origen. Para confirmarla, pulsa Run o responde «sí»; si algo debe cambiar, dímelo.

Valores que definen el experimento: amplitud de la tensión de referencia 50 V (por defecto), resistencia de carga 8.0064 Ω (por defecto), duración 0.1 s. ¿Quieres cambiar alguno?

> **Tarjeta: Plant vsc_dpc_v1**
> Voltage source converter with L-C filter, DPC neural controller
> Controllers: DPC

> **Tarjeta: Proposal: 1 experiment(s) on vsc_dpc_v1 (DPC)**
> controller_type DPC, duration_s 0.1
> estimated CPU: 1.37521 s (configs/sim_cost.yaml vsc_dpc_v1/DPC, measured 2026-11-02T14:33:54-03:00 on one machine)

> **Tarjeta: Values that define this experiment**
> reference_magnitude_v = 50 V (SPADE default: control/dpc/reference.RotatingReference)
> load_resistance_ohm = 8.0064 ohm (SPADE default: runner._VSC_R_OHM (the DPC training load))
> duration_s = 0.1 s (user message 1: '0,1 s')

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

---

## 20. b20 — Prepara una simulación del motor DC de serie con PI a 90 rad/s.

### A

Propuesta lista: la tarjeta y el panel del borrador muestran cada valor y su origen. Para confirmarla, pulsa Run o responde «sí»; si algo debe cambiar, dímelo.

Valores que definen el experimento: velocidad de referencia 90 rad/s, duración 1 s (por defecto), par de carga adicional 0 N·m (por defecto). ¿Quieres cambiar alguno?

> **Tarjeta: Plant dc_perm_ex_v2**
> Permanently excited DC motor (GEM, Heinzmann PMG 132 parameters), one-quadrant converter in discontinuous conduction (S-21 corrected; dcm_exact)
> Controllers: PI; MPC
> Nominal values: omega 300, torque 16.0, i 97, u 60
> Limits: omega 400, torque 38.0, i 210, u 60
> Supply: 65.0 V

> **Tarjeta: Proposal: 1 experiment(s) on dc_perm_ex_v2 (PI)**
> controller_type PI, omega_ref_rad_s 90.0
> estimated CPU: 3.1624 s (configs/sim_cost.yaml dc_perm_ex_v1/PI (proxy for dc_perm_ex_v2/PI: same structure), measured 2026-11-02T14:33:54-03:00 on one machine)

> **Tarjeta: Values that define this experiment**
> omega_ref_rad_s = 90 rad/s (user message 1: '90 rad/s')
> duration_s = 1 s (SPADE default: Scenario field default)
> load_torque_nm = 0 N*m (SPADE default: runner: no added load torque (the stock load model only))

### B

Propuesta lista: la tarjeta y el panel del borrador muestran cada valor y su origen. Para confirmarla, pulsa Run o responde «sí»; si algo debe cambiar, dímelo.

Valores que definen el experimento: velocidad de referencia 90 rad/s, duración 1 s (por defecto), par de carga adicional 0 N·m (por defecto). ¿Quieres cambiar alguno?

> **Tarjeta: Plant dc_perm_ex_v2**
> Permanently excited DC motor (GEM, Heinzmann PMG 132 parameters), one-quadrant converter in discontinuous conduction (S-21 corrected; dcm_exact)
> Controllers: PI; MPC
> Nominal values: omega 300, torque 16.0, i 97, u 60
> Limits: omega 400, torque 38.0, i 210, u 60
> Supply: 65.0 V

> **Tarjeta: Proposal: 1 experiment(s) on dc_perm_ex_v2 (PI)**
> controller_type PI, omega_ref_rad_s 90.0
> estimated CPU: 3.1624 s (configs/sim_cost.yaml dc_perm_ex_v1/PI (proxy for dc_perm_ex_v2/PI: same structure), measured 2026-11-02T14:33:54-03:00 on one machine)

> **Tarjeta: Values that define this experiment**
> omega_ref_rad_s = 90 rad/s (user message 1: '90 rad/s')
> duration_s = 1 s (SPADE default: Scenario field default)
> load_torque_nm = 0 N*m (SPADE default: runner: no added load torque (the stock load model only))

**Tu juicio:** [ ] A mejor · [ ] B mejor · [ ] igual

**Comentario:** 

