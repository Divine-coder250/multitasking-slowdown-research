#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <unistd.h>

/*
 * Background "noisy neighbor" process - simulates one extra open app/tab.
 * Runs the same pointer-chasing CPU workload as cpu_bench, indefinitely,
 * until it receives SIGTERM/SIGINT from the driver script.
 */

static volatile sig_atomic_t stop = 0;
static void handle_term(int sig) { (void)sig; stop = 1; }

int main(int argc, char **argv) {
    size_t mb = argc > 1 ? (size_t)atol(argv[1]) : 16;
    size_t n = (mb * 1024 * 1024) / sizeof(int);

    int *next = malloc(n * sizeof(int));
    if (!next) { fprintf(stderr, "alloc failed\n"); return 1; }
    for (size_t i = 0; i < n; i++) next[i] = (int)i;
    srand((unsigned)getpid());
    for (size_t i = n - 1; i > 0; i--) {
        size_t j = (size_t)(rand() % (int)(i + 1));
        int tmp = next[i]; next[i] = next[j]; next[j] = tmp;
    }

    signal(SIGTERM, handle_term);
    signal(SIGINT, handle_term);

    volatile long idx = 0;
    long sum = 0;
    while (!stop) {
        for (int k = 0; k < 1000000 && !stop; k++) {
            idx = next[idx];
            sum += idx;
        }
    }
    if (sum == 0) fprintf(stderr, "."); /* keep sum live, avoid dead-code elimination */
    free(next);
    return 0;
}
