#include "spade_link.h"

typedef union {
    float f;
    uint32_t u;
} bits_t;

static uint16_t crc(const uint16_t *o, int32_t n)
{
    uint32_t c = 0xFFFFUL;
    int32_t i, b;

    for (i = 0; i < n; i++) {
        c ^= (uint32_t)(o[i] & 0xFFU) << 8;
        for (b = 0; b < 8; b++)
            c = (c & 0x8000UL) != 0UL ? ((c << 1) ^ 0x1021UL) & 0xFFFFUL : (c << 1) & 0xFFFFUL;
    }
    return (uint16_t)c;
}

int32_t spade_link_encode(uint16_t type, uint16_t sequence, const float *payload, int32_t n, uint16_t *out)
{
    int32_t i, k = 4;
    uint16_t c;

    out[0] = SPADE_LINK_SYNC;
    out[1] = (uint16_t)(type & 0xFFU);
    out[2] = (uint16_t)(sequence & 0xFFU);
    out[3] = (uint16_t)n;
    for (i = 0; i < n; i++) {
        bits_t v;
        int32_t b;

        v.f = payload[i];
        for (b = 0; b < 4; b++)
            out[k++] = (uint16_t)((v.u >> (8 * b)) & 0xFFUL);
    }
    c = crc(out, k);
    out[k++] = (uint16_t)(c & 0xFFU);
    out[k++] = (uint16_t)(c >> 8);
    return k;
}

void spade_link_rx_init(spade_link_rx_t *r)
{
    r->have = 0;
    r->type = r->sequence = 0U;
    r->floats = 0;
    r->rejected = 0UL;
}

int32_t spade_link_rx(spade_link_rx_t *r, uint16_t octet)
{
    int32_t i, need;

    if (r->have == 0 && octet != SPADE_LINK_SYNC)
        return 0;
    r->octets[r->have++] = (uint16_t)(octet & 0xFFU);
    if (r->have < 4)
        return 0;
    if (r->octets[3] > SPADE_LINK_MAX_FLOATS) {
        r->have = 0;
        r->rejected += 1UL;
        return 0;
    }
    need = SPADE_LINK_OVERHEAD + 4 * (int32_t)r->octets[3];
    if (r->have < need)
        return 0;
    r->have = 0;
    if (crc(r->octets, need - 2) != (uint16_t)(r->octets[need - 2] | (uint16_t)(r->octets[need - 1] << 8))) {
        r->rejected += 1UL;
        return 0;
    }
    r->type = r->octets[1];
    r->sequence = r->octets[2];
    r->floats = (int32_t)r->octets[3];
    for (i = 0; i < r->floats; i++) {
        bits_t v;
        const uint16_t *o = &r->octets[4 + 4 * i];

        v.u = (uint32_t)o[0] | ((uint32_t)o[1] << 8) | ((uint32_t)o[2] << 16) | ((uint32_t)o[3] << 24);
        r->payload[i] = v.f;
    }
    return 1;
}
