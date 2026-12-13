#ifndef ARM_VIRT_PL011_H
#define ARM_VIRT_PL011_H

#include <stdint.h>

static inline void uart_putc(char byte)
{
    volatile uint8_t *const uart = (volatile uint8_t *)0x09000000u;

    while (uart[0x18] & (1u << 5)) {
        /* Wait for room in the PL011 transmit FIFO. */
    }
    uart[0x0] = (unsigned char)byte;
}

#endif
