#ifndef HW_MISC_MUL_DEV_H
#define HW_MISC_MUL_DEV_H

#include "hw/sysbus.h"
#include "qom/object.h"

#define TYPE_MUL_DEV "mul-dev"
OBJECT_DECLARE_SIMPLE_TYPE(MulDev, MUL_DEV)

#define MUL_DEV_A_OFFSET 0x00
#define MUL_DEV_B_OFFSET 0x04
#define MUL_DEV_C_OFFSET 0x08

struct MulDev {
    SysBusDevice parent_obj;
    MemoryRegion iomem;
    uint32_t op_a;
    uint32_t op_b;
};

#endif
