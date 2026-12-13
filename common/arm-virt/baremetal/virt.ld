ENTRY(_start)
PHDRS
{
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
    stack PT_GNU_STACK FLAGS(6);
}
SECTIONS
{
    . = 0x40010000;
    .text : { KEEP(*(.text.start)) *(.text*) } :code
    .rodata : { *(.rodata*) } :code
    .data : { *(.data*) } :data
    .bss (NOLOAD) : {
        . = ALIGN(4);
        __bss_start = .;
        *(.bss*) *(COMMON)
        . = ALIGN(4);
        __bss_end = .;
    } :data
    .stack (NOLOAD) : { . = ALIGN(8); . += 0x1000; __stack_top = .; } :data
    ASSERT(_start == 0x40010000, "Entry must be the first byte of the raw kernel")
}
