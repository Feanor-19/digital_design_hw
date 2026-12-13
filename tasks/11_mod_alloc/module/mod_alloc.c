#include <linux/init.h>
#include <linux/module.h>
#include <linux/fs.h>
#include <linux/miscdevice.h>
#include <linux/uaccess.h>
#include <linux/slab.h>
#include <linux/vmalloc.h>

#include <mod_alloc_ioctl.h>


static long mod_alloc_ioctl(struct file *file, unsigned int cmd, unsigned long arg)
{
    __u32 bytes;
    char cmd_parsed;

    switch (cmd) {
        case MOD_ALLOC_KMALLOC:
            cmd_parsed = 'k';
            break;
        case MOD_ALLOC_VMALLOC:
            cmd_parsed = 'v';
            break;
        default:
            return -ENOTTY;
    }

    if (get_user(bytes, (__u32 __user *)arg)) {
        return -EFAULT;
    }

    if (bytes == 0)
        return -EINVAL;

    void *ptr = NULL;

    if (cmd_parsed == 'k') {
        if (!(ptr = kmalloc(bytes, GFP_KERNEL | __GFP_NOWARN)))
            return -ENOMEM;

        kfree(ptr);
    } else if (cmd_parsed == 'v') {
        if (!(ptr = vmalloc(bytes)))
            return -ENOMEM;

        vfree(ptr);
    }

    pr_info(KBUILD_MODNAME ": %cmalloc %u bytes\n", cmd_parsed, bytes);

    return 0;
}

static const struct file_operations mod_alloc_fops = {
   .owner = THIS_MODULE,
   .unlocked_ioctl = mod_alloc_ioctl
};

static struct miscdevice mod_alloc_miscdev = {
   .minor = MISC_DYNAMIC_MINOR,  // Use free number
   .name = KBUILD_MODNAME,       // Device name
   .fops = &mod_alloc_fops,      // File operations
   .mode = 0444,                 // Read only
};


static int __init mod_alloc_init(void)
{
	return misc_register(&mod_alloc_miscdev);
}

static void __exit mod_alloc_exit(void)
{
	misc_deregister(&mod_alloc_miscdev);
}

module_init(mod_alloc_init);
module_exit(mod_alloc_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("task 11_mod_alloc");
