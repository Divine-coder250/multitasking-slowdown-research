#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>

/*
 * I/O-bound benchmark: repeatedly writes and reads a buffer to/from disk,
 * forcing an fsync each cycle so the process genuinely blocks on I/O
 * (a scheduling event) rather than hitting the page cache only.
 */

static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}

int main(int argc, char **argv) {
    size_t buf_kb = argc > 1 ? (size_t)atol(argv[1]) : 64;
    long reps = argc > 2 ? atol(argv[2]) : 2000;
    const char *path = argc > 3 ? argv[3] : "/tmp/io_bench_tmp.dat";

    size_t buf_size = buf_kb * 1024;
    char *buf = malloc(buf_size);
    if (!buf) { fprintf(stderr, "alloc failed\n"); return 1; }
    memset(buf, 0xAB, buf_size);

    int fd = open(path, O_CREAT | O_RDWR | O_TRUNC, 0644);
    if (fd < 0) { perror("open"); free(buf); return 1; }

    double t0 = now_ms();
    unsigned long checksum = 0;

    for (long r = 0; r < reps; r++) {
        lseek(fd, 0, SEEK_SET);
        if (write(fd, buf, buf_size) < 0) { perror("write"); break; }
        fsync(fd);
        lseek(fd, 0, SEEK_SET);
        if (read(fd, buf, buf_size) < 0) { perror("read"); break; }
        for (size_t i = 0; i < buf_size; i += 4096) checksum += (unsigned char)buf[i];
    }

    double t1 = now_ms();
    close(fd);
    unlink(path);

    printf("elapsed_ms=%.3f checksum=%lu buf_kb=%zu reps=%ld\n",
           t1 - t0, checksum, buf_kb, reps);
    free(buf);
    return 0;
}
