#include "qemu/osdep.h"
#include "hw/misc/mul-dev.h"
#include "qemu/log.h"

static uint64_t mul_dev_read(void *opaque, hwaddr offset, unsigned size) {
    MulDev *dev = MUL_DEV(opaque);
    uint32_t r;

    switch (offset) {
        case MUL_DEV_A_OFFSET:
            r = dev->op_a;
            break;

        case MUL_DEV_B_OFFSET:
            r = dev->op_b;
            break;

        case MUL_DEV_C_OFFSET:
            r = (dev->op_a * dev->op_b);
            break;

        default:
            qemu_log_mask(LOG_GUEST_ERROR, "MUL_DEV read: bad offset 0x%x\n", (int)offset);
            r = 0;
            break;
    }

    return r;
}

static void mul_dev_write(void *opaque, hwaddr offset, uint64_t value, unsigned size) {
    MulDev *dev = MUL_DEV(opaque);

    switch (offset) {
        case MUL_DEV_A_OFFSET:
            dev->op_a = (uint32_t)value;
            break;

        case MUL_DEV_B_OFFSET:
            dev->op_b = (uint32_t)value;
            break;

        default:
            qemu_log_mask(LOG_GUEST_ERROR, "MUL_DEV write: bad offset 0x%x\n", (int)offset);
            break;
    }

    return;
}

static const MemoryRegionOps mul_dev_ops = {
    .read = mul_dev_read,
    .write = mul_dev_write,
    .endianness = DEVICE_LITTLE_ENDIAN,

    .impl.min_access_size = 4,
    .impl.max_access_size = 4,
    .valid.min_access_size = 4,
    .valid.max_access_size = 4,
};

static void mul_dev_init(Object *obj) {
    MulDev *s = MUL_DEV(obj);
    SysBusDevice *sbd = SYS_BUS_DEVICE(obj);
    memory_region_init_io(&s->iomem, OBJECT(s), &mul_dev_ops, s, TYPE_MUL_DEV, 0x1000);
    sysbus_init_mmio(sbd, &s->iomem);
}

static void mul_dev_class_init(ObjectClass *klass, void *data) {
    DeviceClass *dc = DEVICE_CLASS(klass);
    dc->desc = TYPE_MUL_DEV;
    set_bit(DEVICE_CATEGORY_MISC, dc->categories);
}

static const TypeInfo mul_dev_info = {
    .name           = TYPE_MUL_DEV,
    .parent         = TYPE_SYS_BUS_DEVICE, 
    .instance_size  = sizeof(MulDev),
    .instance_init  = mul_dev_init,
    .class_init     = mul_dev_class_init,
};

static void mul_dev_register_types(void) {
    type_register_static(&mul_dev_info);
}
type_init(mul_dev_register_types)
