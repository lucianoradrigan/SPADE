# V1 — S-28 with the speed ramp compensated, in a temporary copy

**SIMULATED.** Command: `python -m experiments.motor_twin.v1_ramp report` · code at `f7aedce+uncommitted` · data: [`v1_ramp.json`](v1_ramp.json)

Finding S-28. **Exploratory: it changes no criterion, verdict or source.** The change lives only in a temporary copy, by decision of Luciano; the C sources of the repository and the C2000 kit are intact. C1 of the designed FOC, 1,000 conditions each, every batch of 50 to its end.

| Seeds | Above 1e-5 today | With the ramp compensated | Worst today | Worst with the ramp compensated |
|---|---|---|---|---|
| `tuning` 18000–18999 | 10 of 1,000 | 8 of 1,000 | 1.46e-04 | 1.40e-04 |
| `validation` 20000–20999 | 10 of 1,000 | 7 of 1,000 | 1.19e-04 | 3.75e-05 |

**Compensating the ramp does not close S-28:** 8 and 7 conditions stay above 1e-5.

The change, in `speed_loop` of `spade_ctrl.c`, with one more float (`rem_ref`) in the state:

```diff
-    c->w_ref += clampf(omega_ref - c->w_ref, -p->w_ref_step, p->w_ref_step);
+    e = omega_ref - c->w_ref;
+    if (fabsf(e) <= p->w_ref_step) {
+        c->w_ref = omega_ref;
+        c->rem_ref = 0.0f;
+    } else {
+        accumulate(&c->w_ref, &c->rem_ref, e > 0.0f ? p->w_ref_step : -p->w_ref_step);
+    }
```

| `tuning` seed | C1 today | Compensated |
|---|---|---|
| 18940 | 1.5e-04 | 7.8e-06 |
| 18530 | 1.4e-04 | 1.4e-04 |
| 18736 | 3.7e-05 | 3.8e-06 |
| 18028 | 3.2e-05 | 3.2e-05 |
| 18818 | 3.0e-05 | 3.0e-05 |
| 18370 | 2.9e-05 | 2.9e-05 |
| 18007 | 1.7e-05 | 1.7e-05 |
| 18433 | 1.6e-05 | 1.6e-05 |
| 18272 | 1.6e-05 | 1.6e-05 |
| 18287 | 1.3e-05 | 1.3e-05 |

| `validation` seed | C1 today | Compensated |
|---|---|---|
| 20865 | 1.2e-04 | 7.8e-06 |
| 20902 | 1.0e-04 | 7.8e-06 |
| 20421 | 1.0e-04 | 6.0e-06 |
| 20561 | 3.7e-05 | 3.7e-05 |
| 20613 | 3.6e-05 | 2.3e-05 |
| 20089 | 2.0e-05 | 2.0e-05 |
| 20116 | 1.8e-05 | 1.8e-05 |
| 20134 | 1.3e-05 | 1.3e-05 |
| 20757 | 1.3e-05 | 1.3e-05 |
| 20879 | 1.1e-05 | 1.1e-05 |
