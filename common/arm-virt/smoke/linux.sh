#!/bin/sh
set -eu

release=$(uname -r)
arch=$(uname -m)
echo "KREL=$release ARCH=$arch"
test "$arch" = armv7l
test "$release" = "$(cat /opt/kernel.release)"
test -r /proc/modules
test -d /sys/devices/system/cpu
test -c /dev/mem
echo CMDLINE_BEGIN
cat /proc/cmdline
echo CMDLINE_END

if test -f /opt/module.name; then
    echo MEMINFO_BEGIN
    cat /proc/meminfo
    echo MEMINFO_END
    echo BUDDYINFO_BEGIN
    cat /proc/buddyinfo
    echo BUDDYINFO_END
fi

if test "${1:-}" = --snapshot; then exit 0; fi

pid0=$(devmem 0x09000fe0 32)
echo "PL011_PID0=$pid0"
test "$pid0" = 0x00000011

if test -f /opt/user.name; then
    user=$(cat /opt/user.name)
    "/opt/$user"
fi
if test -f /opt/module.name; then
    filename=$(cat /opt/module.name)
    module=$(printf '%s' "$filename" | tr '-' '_')
    insmod "/opt/$filename.ko"
    grep "^$module " /proc/modules
    rmmod "$module"
    if grep "^$module " /proc/modules; then
        exit 1
    else
        test "$?" -eq 1
    fi
    messages=$(dmesg)
    echo "$messages" | grep 'INFRA_PROBE_LOAD$'
    echo "$messages" | grep 'INFRA_PROBE_UNLOAD$'
    echo INFRA_MODULE_OK
fi
echo INFRA_LINUX_OK
