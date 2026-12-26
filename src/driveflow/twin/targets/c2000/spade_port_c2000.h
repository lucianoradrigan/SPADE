/* Included before every source (--preinclude): sine and cosine through the TMU of the F28379D. */
#ifndef SPADE_PORT_C2000_H
#define SPADE_PORT_C2000_H
#define SPADE_SINCOSF(x, s, c) \
    do {                       \
        (s) = __sin(x);        \
        (c) = __cos(x);        \
    } while (0)
#endif
