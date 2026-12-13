#include <linux/init.h>
#include <linux/module.h>

static int __init infra_probe_init(void)
{
	pr_info("INFRA_PROBE_LOAD\n");
	return 0;
}

static void __exit infra_probe_exit(void)
{
	pr_info("INFRA_PROBE_UNLOAD\n");
}

module_init(infra_probe_init);
module_exit(infra_probe_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("ARM virt infrastructure smoke probe");
