#include "pl011.h"

int main(void)
{
    const char message[] = "INFRA_UART_OK\n";

    for (const char *p = message; *p; ++p)
        uart_putc(*p);
    return 0;
}
