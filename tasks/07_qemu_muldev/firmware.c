#include "pl011.h"

int main(void)
{
    volatile uint32_t *const muldev = (volatile uint32_t *)0x090c0000u;

    uint32_t a = 6, b = 7;

    muldev[0] = a;
    muldev[1] = b;

    uint32_t res = muldev[2];

    uart_putc((res == a*b) ? '+' : '-');
    uart_putc('\n');
    
    return 0;
}
