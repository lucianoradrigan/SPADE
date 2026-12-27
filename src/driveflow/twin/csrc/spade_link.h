/*
 * spade_link.h - messages between the boards of T2 and T3. One octet per array element, so the same
 * code works where char has 16 bits (C28x).
 *
 *   0xA5 | type | sequence | payload floats | payload, float32 little endian | CRC-16/CCITT-FALSE, low first
 *
 * An upper board can only send a speed reference. There is no message that changes a limit, a gain or a
 * state of the C2000.
 */
#ifndef SPADE_LINK_H
#define SPADE_LINK_H

#include <stdint.h>

#define SPADE_LINK_SYNC 0xA5U
#define SPADE_LINK_REFERENCE 1U /* 1 float: speed reference, rad/s */
#define SPADE_LINK_WINDOW 2U    /* 30 floats: spade_window_t of the residual */
#define SPADE_LINK_STATUS 3U    /* 6 floats: speed, i_d_ref, i_q_ref, v_dc, temperature, state */
#define SPADE_LINK_MAX_FLOATS 30
#define SPADE_LINK_OVERHEAD 6
#define SPADE_LINK_MAX_OCTETS (SPADE_LINK_OVERHEAD + 4 * SPADE_LINK_MAX_FLOATS)

typedef struct {
    uint16_t octets[SPADE_LINK_MAX_OCTETS];
    int32_t have;
    float payload[SPADE_LINK_MAX_FLOATS];
    uint16_t type, sequence;
    int32_t floats;
    uint32_t rejected;
} spade_link_rx_t;

/* Returns the number of octets written to out (SPADE_LINK_OVERHEAD + 4 n). */
int32_t spade_link_encode(uint16_t type, uint16_t sequence, const float *payload, int32_t n, uint16_t *out);
void spade_link_rx_init(spade_link_rx_t *r);
/* One received octet. Returns 1 when type, sequence, floats and payload hold a valid message. */
int32_t spade_link_rx(spade_link_rx_t *r, uint16_t octet);

#endif
