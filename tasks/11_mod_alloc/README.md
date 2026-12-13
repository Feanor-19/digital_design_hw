# Linux kernel allocation limits

On the host, boot the ARM guest from this directory.

```sh
make run RAM=128M
```

In the guest shell, load the module and search for the largest successful
request for each allocator. Each ioctl requests one block through
`/dev/mod_alloc`. The module frees the block before returning success.

```sh
insmod /opt/mod_alloc.ko
/opt/allocctl k search
/opt/allocctl v search
rmmod mod_alloc
exit
```

For a single request, use a decimal byte count in place of `search`, for
example `/opt/allocctl v 8192` while the module is loaded.

Two boots of Linux 6.17.5 on the `base` profile with 128 MiB of guest RAM
give these observed boundaries.

| Allocator | Largest successful request | Smallest failed request | Outcome at failure |
| --- | ---: | ---: | --- |
| `kmalloc` | 4194304 bytes (4 MiB) | 4194305 bytes | ioctl returns -1 with `errno` set to `ENOMEM` |
| `vmalloc` | 117440512 bytes (112 MiB) | 117440513 bytes | The guest OOM killer terminates the probe worker |

With 4 KiB pages and a maximum page order of 10, the largest contiguous
block available to `kmalloc` is 4 MiB. The observed `vmalloc` limit depends
on available pages and kernel virtual address space at the time of the search.

The client bisects request sizes in bytes. Each `vmalloc` search probe runs
in a child with `oom_score_adj=1000` so the guest OOM killer preferentially
selects that child under pressure. The parent reports `worker SIGKILL` if
the child dies from that signal and `ENOMEM` if the ioctl reports an
allocation failure. Other ioctl errors stop the search.

The host run directory contains `serial.log`, `meminfo` and `buddyinfo`.
[ARM virt build and guest guide](../../docs/arm-virt.md)

To run the shared infrastructure smoke check from this directory on the host,
select its module and user program explicitly.

```sh
make smoke 'MODULE_DIR=$(COMMON_DIR)/arm-virt/smoke/module' MODULE_NAME=infra_probe \
    'USER_SRC=$(COMMON_DIR)/arm-virt/smoke/user.c' USER_NAME=infra_user
```
