# MT1 — PMSM plant

**SIMULATED.** Command: `python -m experiments.motor_twin.mt1_plant` · code at `f0f042a+uncommitted` · data: [`mt1_plant.json`](mt1_plant.json)

| ID | Measured (worst case) | Limit | Result |
|---|---|---|---|
| P1 | NRMS 8.87e-08 against `pmsm_v1` with RK45 at 1e-9, 36 cases | 1e-6 | **pass** |
| P2 | NRMS 9.32e-08 against DOP853 at 1e-11, 36 cases × 2 holds | 1e-5 | **pass** |
| P3 | 1.35e-07 % (driven 1.1e-10, braking 1.4e-09, shorted run-down 3.1e-11) | 0.1 % | **pass** |
| TensorFlow | relative difference 0.0e+00 per step; gradient against finite differences 8.9e-11 | 1e-12 per step | **pass** |

- **P1, declared:** the first run failed (NRMS 3.39e-05). The cause was the reference, not the twin: `SCMLSystem` returns one shared array from its right-hand side, which corrupts the step control of SciPy's RK45 (finding **S-26**). The table uses the same plant, method and tolerance with that array copied. As SPADE calls it today, RK45 at 1e-9 is off by up to 3.4e-05 from itself without the defect.
- **Grid:** 36 of 50 combinations fit under 165 V of modulus. Left out: 200 rad/s, 390 A, + (216 V); 200 rad/s, 390 A, − (208 V); 300 rad/s, 200 A, + (174 V); 300 rad/s, 200 A, − (169 V); 300 rad/s, 280 A, + (236 V); 300 rad/s, 280 A, − (229 V); 300 rad/s, 390 A, + (322 V); 300 rad/s, 390 A, − (314 V); 400 rad/s, 200 A, + (231 V); 400 rad/s, 200 A, − (226 V); 400 rad/s, 280 A, + (313 V); 400 rad/s, 280 A, − (307 V); 400 rad/s, 390 A, + (429 V); 400 rad/s, 390 A, − (420 V).
- **Run-down:** the energy of the unpowered motor only falls (yes). Its residual is relative to the dissipated energy, because it has no input energy.
- **Cost:** 638 µs per step for one motor; 1.52 µs per step and motor in a batch of 1,000; 0.96 µs in a batch of 2,000 (NumPy, shared machine).
