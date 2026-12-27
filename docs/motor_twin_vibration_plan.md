# Vibration on the bench: design only

**Nothing here is implemented, trained or measured.** The motor twin does not model vibration, so it cannot train or test a vibration detector. SPADE's existing vibration signals are synthetic, with uncalibrated amplitude. This page says how a triaxial accelerometer would enter the bench, and what real data would be needed first. The sensor is declared (Luciano, 2026-12-26); its model, range, bandwidth and channel are unknown ([`sensors.yaml`](../configs/motor_twin/bench/sensors.yaml)).

## Which board reads it

| Sensor output | Board | Why |
|---|---|---|
| Digital (SPI) | **ESP32-S3** (recommended) | It has no current loop, and it already runs the 100 ms detector |
| Analog | C2000, with ADC samples started by the same trigger as the currents | Exact synchrony. The extra time must be measured against criterion M3 first |

The accelerometer never enters the current loop or a trip. The pins are not assigned.

## Sampling

- **Proposal: 10 kHz per axis**, the rate of SPADE's diagnosis data. It covers up to about 4 kHz with an anti-aliasing filter before the converter. The bandwidth of the real sensor decides the final value: sampling faster than twice that bandwidth adds nothing.
- **Range:** chosen after a first recording on the bench. A clipped signal is useless for diagnosis.
- **Mounting:** screwed to the housing, near the load-side bearing, with one axis radial and one axial. The position is written down and does not change between recordings.

## Synchrony with the current

The residual windows last 100 ms and come from the C2000. Two boards have two clocks, so they need a common mark:

1. The C2000 raises one digital output at the start of each window. The ESP32-S3 records its time and the sample number.
2. The window message already has a sequence number: it pairs both windows. A lost message leaves that window without vibration, never with the vibration of another one.
3. To follow the rotor inside a window, the message must also carry the rotor angle at the mark. **It does not today**: the message has 30 numbers and none is an angle.

## Bands of interest

`f_m` is the mechanical frequency (speed / 2π) and `p` the number of pole pairs. With the stock profile (p = 3, 314 rad/s at nominal speed), which is not the bench motor:

| Band | Formula | Stock profile, nominal speed | What may show there |
|---|---|---|---|
| 1× mechanical | f_m | 50 Hz | Unbalance; also a bent shaft or the mounting |
| 2× mechanical | 2 f_m | 100 Hz | Misalignment, looseness |
| 2× electrical | 2 p f_m | 300 Hz | Asymmetry between phases, magnetic pull |
| Bearing, outer and inner race | (n/2) f_m (1 ∓ (d/D) cos φ) | **unknown** | Needs the ball count n, the diameters d and D, and the angle φ of the real bearing |
| Bearing resonances | envelope of a high band, usually above 1 kHz | **unknown** | Early damage. The band is found on the real machine |

The current and the vibration see 2× electrical together. Agreement between both would be stronger evidence than either alone; this is a hypothesis to test, not a result.

## Real data needed before any detector

1. The bench motor and its bearing references, with their geometry.
2. **Healthy recordings:** at least three sessions on different days, with the sensor removed and mounted again between them, over the whole speed and load range.
3. **Faulty recordings** with a known, documented fault, of the same machine and of at least one other. Without a second machine, a detector may learn the machine and not the fault.
4. The background with the motor off, and with the drive switching at zero speed.
5. A split by session and by machine, never by window, and criteria committed before looking at the test recordings.

**First useful step:** items 1, 2 and 4. They give the noise level and the natural frequencies, and show whether the declared sensor can see the bands above. Until then, SPADE states nothing about vibration on the bench.
