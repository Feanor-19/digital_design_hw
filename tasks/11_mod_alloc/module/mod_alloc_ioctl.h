#include <linux/ioctl.h>
#include <linux/types.h>

#define MOD_ALLOC_KMALLOC _IOW('k', 0x40, __u32)
#define MOD_ALLOC_VMALLOC _IOW('k', 0x41, __u32)

