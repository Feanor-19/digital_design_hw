#include <ctype.h>
#include <errno.h>
#include <stdint.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/wait.h>
#include <fcntl.h>
#include <string.h>
#include "module/mod_alloc_ioctl.h"

static int parse_size(const char *size_arg, __u32 *bytes)
{
    char *end;
    errno = 0;
    unsigned long long parsed = strtoull(size_arg, &end, 10);
    if (!isdigit((unsigned char)size_arg[0]) || *end != '\0' ||
        errno == ERANGE || parsed == 0 || parsed > UINT32_MAX) {
        fprintf(stderr, "bytes must be a decimal integer from 1 to 4294967295\n");
        return EXIT_FAILURE;
    }
    *bytes = (__u32)parsed;
    return EXIT_SUCCESS;
}

enum probe_result { FITS, NO_MEMORY, PROBE_ERROR, WORKER_KILLED };

static enum probe_result probe(int fd, unsigned long cmd, __u32 bytes)
{
    if (ioctl(fd, cmd, &bytes) == 0)
        return FITS;
    if (errno == ENOMEM)
        return NO_MEMORY;
    perror("ioctl");
    return PROBE_ERROR;
}

static enum probe_result probe_vmalloc(int fd, __u32 bytes)
{
    pid_t pid = fork();
    if (pid < 0) {
        perror("fork");
        return PROBE_ERROR;
    }
    if (pid == 0) {
        /* Prefer this disposable worker if vmalloc triggers the guest OOM killer. */
        int adj = open("/proc/self/oom_score_adj", O_WRONLY);
        if (adj < 0 || write(adj, "1000", 4) != 4) {
            perror("oom_score_adj");
            _exit(PROBE_ERROR);
        }
        close(adj);
        _exit(probe(fd, MOD_ALLOC_VMALLOC, bytes));
    }

    int status;
    while (waitpid(pid, &status, 0) < 0) {
        if (errno != EINTR) {
            perror("waitpid");
            return PROBE_ERROR;
        }
    }
    if (WIFEXITED(status))
        return WEXITSTATUS(status);
    if (WIFSIGNALED(status) && WTERMSIG(status) == SIGKILL)
        return WORKER_KILLED;
    fprintf(stderr, "vmalloc probe terminated unexpectedly (wait status %d)\n", status);
    return PROBE_ERROR;
}

static int find_limit(int fd, unsigned long cmd)
{
    uint64_t success = 0;
    uint64_t failure = (uint64_t)UINT32_MAX + 1;
    enum probe_result reason = NO_MEMORY;
    long page_size = sysconf(_SC_PAGESIZE);

    while (failure - success > 1) {
        __u32 bytes = success + (failure - success) / 2;
        /* Within the last vmalloc page, try the first byte on the next page. */
        if (cmd == MOD_ALLOC_VMALLOC && failure - success == (uint64_t)page_size)
            bytes = success + 1;
        enum probe_result result = cmd == MOD_ALLOC_VMALLOC
            ? probe_vmalloc(fd, bytes) : probe(fd, cmd, bytes);
        if (result == FITS) {
            success = bytes;
        } else if (result == NO_MEMORY || result == WORKER_KILLED) {
            failure = bytes;
            reason = result;
        } else {
            return EXIT_FAILURE;
        }
    }

    if (success)
        printf("Largest success: %u bytes\n", (unsigned)success);
    else
        puts("No successful allocation");
    if (failure <= UINT32_MAX)
        printf("Smallest failure: %u bytes (%s)\n", (unsigned)failure,
               reason == NO_MEMORY ? "ENOMEM" : "worker SIGKILL");
    else
        puts("The full 32-bit size fits");
    return EXIT_SUCCESS;
}

int main(int argc, char *argv[])
{
    if (argc != 3) {
        fprintf(stderr, "Usage: %s <k/v> <bytes|search>\n", argv[0]);
        return EXIT_FAILURE;
    }

    unsigned long cmd;
    if (strcmp(argv[1], "k") == 0) {
        cmd = MOD_ALLOC_KMALLOC;
    } else if (strcmp(argv[1], "v") == 0) {
        cmd = MOD_ALLOC_VMALLOC;
    } else {
        fprintf(stderr, "Expected k or v\n");
        return EXIT_FAILURE;
    }

    int search = strcmp(argv[2], "search") == 0;
    __u32 bytes;
    if (!search && parse_size(argv[2], &bytes) != EXIT_SUCCESS)
        return EXIT_FAILURE;

    int fd = open("/dev/mod_alloc", O_RDONLY);
    if (fd < 0) {
        perror("open");
        return EXIT_FAILURE;
    }

    int status = EXIT_SUCCESS;
    if (search) {
        status = find_limit(fd, cmd);
    } else if (ioctl(fd, cmd, &bytes) < 0) {
        perror("ioctl");
        status = EXIT_FAILURE;
    }

    close(fd);

    return status;
}
