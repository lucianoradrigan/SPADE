# Unusual values: criteria

Written on 2026-12-29, before collecting the machines of criterion R2 and before any page used the rules.

**Request (Luciano, 2026-12-29):** when a user enters values that make no sense, alone or together, the assistant appears, says
that they are not very realistic and suggests realistic ones, with ranges from the state of the art. The user may still run them.

**Design.** `src/driveflow/realism.py` computes physical ratios (deterministic, no language model) and compares them with
`configs/realistic_values.yaml`. Each range says its basis: `published`, `datasheets`, `physics` or `assumed`.

**What was already seen.** The ranges were set by looking at all the machines of this folder (`dc_machines.json`: 28 rows;
`pmsm_machines.json`: 34; `pmsm_siemens.json`: 115 windings), at the stock plants and at some twenty absurd cases. None of these is
an independent test: with the final ranges they give no warning, and that says nothing about other machines.
The random combinations of R4 were also run while designing (seed 1); the evaluation uses another seed.

| # | Criterion | Limit |
|---|---|---|
| R1 | Stock values of the DC motor, PMSM, buck and VSC pages, and every ready-made example of the assistant that has such values | No warning |
| R2 | **New** real machines (at least 12 PM DC motors and 12 PMSM, from other series or makers), collected after this commit | At most 10 % with a warning, and none "unrealistic" |
| R3 | One motor parameter of the stock plant (r, l, flux, inertia, rated or supply voltage) multiplied or divided by 1,000 | At least 95 % with a warning |
| R4 | 5,000 random combinations per plant (seed 20261229), 1 to 4 values moved by up to 10^±4 | Accepting the suggestions leaves no warning, in all of them |
| R5 | A run with unusual values | Never blocked; same result and same configuration hash as without the rules |
| R6 | The panel in a real browser | It appears, shows value, usual range and suggestion; both buttons do what they say; it does not come back for the same values |

If R2 fails, the result is reported; a range changed because of it is declared and evaluated again on other machines.

**Limits known now.** The ranges describe common machines, not possible ones: a warning is not an error. The rules do not know the
rated current of a PMSM (the page does not ask for it). Several limits are SPADE's own choice (`assumed`), and the panel says so.
Rated values with different conventions (servo tables, hub motors, wheel motors) can move a ratio by a factor of up to about 1.5.

**Amendment, 2026-12-29, before seeing any machine of R2:** a DC rule was added (`torque_per_ampere`: rated torque against ψ·I), because
a rated torque 1,000 times too large gave no warning. Its range comes from the machines of the design. The units shown for the motors
are now those of the pages (Ω, H, Wb). A rule about a result of the RL Lab was added (`ac_drive`, switching frequency).
