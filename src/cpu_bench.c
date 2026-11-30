#include <stdio.h>
#include <stdlib.h>
#include <time.h>

/*
 * Pointer-chasing cache benchmark.
 *
 * Builds a random cyclic permutation over an array of `mb` megabytes, then
 * walks it `steps` times: idx = next[idx]. Each load depends on the result
 * of the previous one, so the CPU cannot prefetch or reorder around the
 * memory access - elapsed time is a direct, honest measurement of real
 * memory/cache latency, not something the compiler or hardware can hide.
 */

static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}

int main(int argc, char **argv) {
    size_t mb = argc > 1 ? (size_t)atol(argv[1]) : 64;
    long steps = argc > 2 ? atol(argv[2]) : 50000000L;

    size_t n = (mb * 1024 * 1024) / sizeof(int);
    int *next = malloc(n * sizeof(int));
    if (!next) { fprintf(stderr, "alloc failed\n"); return 1; }

    for (size_t i = 0; i < n; i++) next[i] = (int)i;
    srand(12345); /* fixed seed: same permutation every trial */
    for (size_t i = n - 1; i > 0; i--) {
        size_t j = (size_t)(rand() % (int)(i + 1));
        int tmp = next[i]; next[i] = next[j]; next[j] = tmp;
    }

    double t0 = now_ms();
    volatile long idx = 0;
    long sum = 0;
    for (long s = 0; s < steps; s++) {
        idx = next[idx];
        sum += idx;
    }
    double t1 = now_ms();

    printf("elapsed_ms=%.3f sum=%ld working_set_mb=%zu steps=%ld\n",
           t1 - t0, sum, mb, steps);
    free(next);
    return 0;
}
