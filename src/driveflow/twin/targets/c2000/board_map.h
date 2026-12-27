/*
 * board_map.h - wiring of the power stage. NOT DEFINED YET: no power stage, sensor or supply has been chosen.
 *
 * The channels below exist in the F28379D and are placeholders so that the DRY_RUN build is complete.
 * They are not a wiring diagram. Every line has to be reviewed against the real schematic first.
 */
#ifndef BOARD_MAP_H
#define BOARD_MAP_H

#define MAP_REVIEWED 0 /* a person sets it to 1 after checking this file against the schematic */

/* Currents: one ADC each, so the three are sampled at the same instant. ASSUMED. */
#define MAP_IA_CHANNEL ADC_CH_ADCIN2 /* ADCINA2 */
#define MAP_IB_CHANNEL ADC_CH_ADCIN2 /* ADCINB2 */
#define MAP_IC_CHANNEL ADC_CH_ADCIN2 /* ADCINC2 */
#define MAP_VDC_CHANNEL ADC_CH_ADCIN3 /* ADCINA3 */
#define MAP_TEMP_CHANNEL ADC_CH_ADCIN3 /* ADCINB3 */
#define MAP_TEMP_PRESENT 0 /* no temperature sensor is declared for the bench: the overtemperature protection is not available */

/* Scales of the twin's sensor model (500 A and 500 V full scale). ASSUMED. */
#define MAP_AMPS_PER_CODE (1000.0f / 4096.0f)
#define MAP_AMPS_ZERO_CODE 2048.0f
#define MAP_VOLTS_PER_CODE (500.0f / 4096.0f)
#define MAP_DEGC_PER_CODE (200.0f / 4096.0f)
#define MAP_ENCODER_COUNTS 16384UL /* quadrature counts per mechanical turn */
#define MAP_THETA_OFFSET_RAD 0.0f  /* electrical angle at encoder zero: needs an alignment procedure */

#define MAP_DEAD_TIME_TICKS 100U /* 1 us at EPWMCLK = 100 MHz. ASSUMED */

#endif
