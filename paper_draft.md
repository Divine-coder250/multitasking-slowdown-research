# Beyond RAM: Isolating and Mitigating the Real Cause of Multitasking Slowdown on Modern Computers

Divine ITANGAMAHORO (Student ID: 81808)

## Abstract

When a computer "slows down" after opening many applications or browser tabs, the common
explanation is simply "not enough RAM." This project tests that explanation empirically on an
Apple M1 laptop, using a cache-sensitive CPU-bound benchmark, an I/O-bound benchmark, and a
background-load generator simulating concurrently open applications. Wall-clock latency was
measured across seven escalating background-load levels (0-32 processes on an 8-core machine),
compared against a naive CPU-time-sharing model, and `dtrace`/`powermetrics` were used to capture
scheduling and power data at three representative levels. CPU-bound latency rose nearly sixfold
under heavy load while I/O-bound latency stayed essentially flat, and once load exceeded the core
count, slowdown beyond the naive sharing model stabilized at a consistent ~1.43x excess —
evidence of a fixed scheduling/cache tax rather than memory exhaustion. A mitigation phase then
tested whether demoting background processes, without adding any memory or cores, could recover
the lost performance: launching them under `taskpolicy -c background` (an Apple-Silicon-aware QoS
clamp) recovered 98.7% of lost performance (5.73x faster than unmitigated), while the classic Unix
`nice -n 19` produced no measurable improvement. These results show that multitasking slowdown on
this architecture is a CPU scheduling and cache phenomenon specific to compute-bound work, not a
RAM-capacity problem, and that an intervention matched to the chip's actual QoS-driven,
heterogeneous-core scheduling model succeeds where a generic, architecture-naive one fails
outright. The findings argue for diagnosing the true architectural mechanism behind a performance
problem before assuming a familiar but untested explanation.

## Keywords
Computer architecture; CPU scheduling; cache thrashing; context switching; heterogeneous multi-core processors; quality of service (QoS) scheduling

## 1. Introduction

Almost everyone who has used a computer has experienced the same frustration: the machine feels
noticeably slower once enough applications or browser tabs are open at the same time. The
explanation offered almost universally, by casual users and many practitioners alike, is "not
enough RAM" — a belief that shapes purchasing decisions, troubleshooting advice, and even default
assumptions about how to fix a sluggish machine. Yet this explanation is rarely tested directly.
Modern processors, including the heterogeneous multi-core chips now common in consumer laptops
and phones, can produce the same symptom — a sluggish foreground application — through several
distinct architectural mechanisms: memory pressure and swapping, CPU cache thrashing as competing
processes repeatedly evict each other's cached data, and context-switching overhead as the
scheduler divides a fixed number of cores among a growing number of runnable processes. These
mechanisms are not interchangeable: each implies a different fix, and a generic "add more RAM"
response is only useful if memory pressure is actually the dominant cause.

This project investigates that question directly, using the author's own Apple M1 laptop — a
widely representative example of the heterogeneous Performance/Efficiency-core architecture now
standard across consumer hardware — as the test platform. Rather than assuming an explanation, it
treats the cause of multitasking slowdown as an open empirical question, and goes further by
testing whether identifying the correct cause enables a targeted fix that a generic intervention
would miss.

The project has two objectives. The first is diagnostic: to measure how CPU-bound and I/O-bound
workloads each respond as the number of concurrently active background processes increases from
zero to well beyond the machine's core count, and to use OS- and hardware-level scheduling data
to determine which architectural mechanism — rather than memory exhaustion — actually drives the
observed slowdown. The second is interventional: having identified the dominant mechanism, to test
whether a mitigation matched specifically to it can measurably recover lost performance, and
whether a generic, architecture-naive alternative fails by comparison. Together, these objectives
move the project beyond description and into the "investigate and address" standard expected of
original research.

The remainder of this paper is organized as follows. Section 2 describes the benchmark workloads,
the background-load generator used to simulate concurrent applications, and the profiling and
mitigation tools used to capture scheduling behavior. Section 3 presents the escalating-load
results, the scheduling-mechanism data that explains them, and the mitigation experiment. Section
4 discusses the architectural implications of these findings, including why the results are
specific to Apple Silicon's QoS-driven scheduling model, and acknowledges the project's
limitations. Section 5 concludes.

## 2. Methodology

All experiments were run on a single Apple M1 MacBook Pro (4 Performance cores, 4 Efficiency
cores, macOS), used as a representative example of the heterogeneous consumer hardware described
in Section 1. Two benchmark workloads and one background-load generator, all written in C and
compiled with `clang -O2`, formed the basis of every experiment.

The CPU-bound benchmark (`cpu_bench`) builds a random cyclic permutation over a 64MB array and
repeatedly walks it for 50,000,000 steps (`idx = next[idx]`). This pointer-chasing pattern forces
each memory access to depend on the result of the previous one, so neither the compiler nor the
CPU's out-of-order execution or prefetching can hide the true cost of a cache miss — elapsed
wall-clock time is therefore a direct, honest proxy for real memory/cache latency. The I/O-bound
benchmark (`io_bench`) instead repeatedly writes, `fsync`s, and reads back a 64KB buffer 500
times, forcing genuine blocking I/O rather than page-cache-only access, so that any slowdown
specific to CPU/cache contention (as opposed to a general system effect) would show up as an
asymmetry between the two benchmarks. The background-load generator (`loadgen`) runs the same
pointer-chasing workload continuously, as one process per simulated "open application or tab,"
until terminated.

The diagnostic phase escalated background load across seven levels (0, 2, 4, 8, 16, 24, 32
concurrent `loadgen` processes, bracketing the machine's 8-core count), running 5 trials of each
benchmark at every level and logging wall-clock latency (`scripts/run_experiment.sh`). Observed
slowdown was compared against a naive CPU-time-sharing model, `max(1, (level+1)/8)`, to separate
ordinary time-division from any additional architectural cost.

To identify the mechanism behind that additional cost, three load levels spanning the diagnostic
curve (0, 8, 32) were selected for direct scheduling instrumentation: `sudo dtrace`, counting how
many times `cpu_bench` and the competing `loadgen` processes were dispatched onto a CPU core within
a fixed 5-second window (`sched:::on-cpu`), and `sudo powermetrics`, recording per-cluster CPU core
residency and power draw (`scripts/capture_profile.sh`).

Having identified the dominant mechanism, a mitigation phase (Phase 2) tested whether demoting the
background `loadgen` processes — leaving `cpu_bench` itself untouched — could recover the lost
performance at the heaviest load level (32). Three conditions were compared, 5 trials each:
background processes launched normally (baseline), launched under `taskpolicy -c background` (a
QoS clamp intended to steer them toward Efficiency cores and the lowest scheduling tier), and
launched under `nice -n 19` (classic Unix priority demotion), via `scripts/run_mitigation.sh`.
Neither mitigation tool required elevated privileges, since both only reduce the resource claim of
a process the user already owns; the scheduling-instrumentation tools above did require `sudo`,
reflecting macOS's deliberate restriction of fine-grained system activity monitoring to
interactively authenticated sessions.

## 3. Results

### 3.1 Wall-clock slowdown scales far beyond simple CPU-time dilution

Table 1 reports mean benchmark latency (5 trials per level) for both the CPU-bound and I/O-bound
benchmarks as background load increases from 0 to 32 concurrent processes on an 8-core (4P+4E)
Apple M1 system.

| Background processes | CPU-bound latency (ms) | CPU slowdown | I/O-bound latency (ms) | I/O slowdown |
|---:|---:|---:|---:|---:|
| 0  | 4,078.7  | 1.00x | 20.43 | 1.00x |
| 2  | 4,958.8  | 1.22x | 20.99 | 1.03x |
| 4  | 5,187.9  | 1.27x | 23.18 | 1.13x |
| 8  | 6,525.5  | 1.60x | 22.37 | 1.09x |
| 16 | 12,575.8 | 3.08x | 21.78 | 1.07x |
| 24 | 18,275.9 | 4.48x | 21.70 | 1.06x |
| 32 | 23,993.9 | 5.88x | 21.89 | 1.07x |

The CPU-bound benchmark slows by nearly 6x under heavy load, while the I/O-bound benchmark
remains essentially flat (1.0-1.13x) across the entire range. This asymmetry is the first piece
of evidence that the slowdown is a CPU/scheduling phenomenon rather than a general system-wide
effect (which would be expected to degrade I/O-bound work too, e.g. via memory pressure or
swapping).

To test whether this slowdown is simply explained by dividing a fixed amount of CPU time among
more processes, we compared the observed slowdown against a naive CPU-time-sharing model,
`naive(level) = max(1, (level + 1) / 8)` (8 cores on this machine). Table 2 shows the "excess
factor" — the ratio of observed slowdown to what this naive model predicts.

| Background processes | Naive model | Observed | Excess factor |
|---:|---:|---:|---:|
| 0  | 1.00x | 1.00x | 1.00x |
| 2  | 1.00x | 1.22x | 1.22x |
| 4  | 1.00x | 1.27x | 1.27x |
| 8  | 1.12x | 1.60x | 1.42x |
| 16 | 2.12x | 3.08x | 1.45x |
| 24 | 3.12x | 4.48x | 1.43x |
| 32 | 4.12x | 5.88x | 1.43x |

Once load genuinely exceeds the core count (level >= 8), the excess factor stabilizes at a
remarkably consistent **~1.43x** regardless of whether contention is moderate (8) or severe (32).
This stability indicates a fixed architectural tax layered on top of simple time-sharing, rather
than slowdown that is purely proportional to how many processes are competing. Below the core
count (levels 2 and 4), a smaller but already non-trivial excess (1.22-1.27x) appears even though
the naive model predicts no slowdown at all — plausibly because Apple Silicon's heterogeneous
core design (4 Performance + 4 Efficiency cores) allows the scheduler to displace work onto slower
Efficiency cores before the system is "full" in a simple core-count sense.

### 3.2 Scheduling mechanism: dispatch frequency vs. dispatch cost

To identify what the excess factor consists of, `dtrace` was used to count how many times the
benchmark process itself was dispatched onto a CPU core (`sched:::on-cpu`) during a 5-second
window at three load levels, alongside `powermetrics` CPU power draw as a proxy for overall
scheduling/switching activity. Table 3 summarizes these captures.

| Level | `cpu_bench` on-CPU dispatches (5s) | Background `loadgen` dispatches (5s) | CPU power draw |
|---:|---:|---:|---:|
| 0  | 6     | -      | 93 mW   |
| 8  | 2,002 | 16,914 | 2,201 mW |
| 32 | 1,095 | 34,013 | 2,949 mW |

Two findings stand out. First, going from 0 to 8 background processes, the benchmark's own
on-CPU dispatch count increases by over 300x (6 to 2,002) — direct evidence of substantially
increased context-switching even at moderate oversubscription. Second, and more surprising, going
from 8 to 32 background processes, the benchmark's dispatch count *decreases* (2,002 to 1,095)
even as its wall-clock slowdown worsens from 1.60x to 5.88x, and total system CPU power draw
continues to rise (2,201 to 2,949 mW). This indicates a shift in the dominant mechanism as
oversubscription deepens: at moderate load, the penalty comes primarily from switching
*frequently*; at heavy load, the benchmark is instead dispatched *less often but for effectively
less productive turns* — consistent with each dispatch finding a colder cache, since a much
larger pool of competing processes (dispatch count 16,914 to 34,013) is actively evicting cache
state during the benchmark's now-longer waits between turns. This cache-reload explanation is
inferred from the dispatch-count and power-draw pattern rather than measured directly via
hardware cache-miss counters, which were outside this project's scope.

### 3.3 Mitigation results

Phase 2 tested whether demoting the 32 background `loadgen` processes — leaving the benchmark
itself untouched — could recover the lost performance identified above. Three conditions were
compared at load level 32, 5 trials each: an unmitigated baseline, background processes launched
under `taskpolicy -c background` (a QoS clamp), and background processes launched under
`nice -n 19` (classic Unix priority demotion). Table 4 summarizes the results.

| Condition | Mean latency | Std. dev. | vs. baseline |
|---|---:|---:|---:|
| Baseline (unmitigated) | 24,954.5 ms | 510.7 | 1.00x |
| `taskpolicy -c background` | 4,355.7 ms | 30.6 | **0.175x (5.73x faster)** |
| `nice -n 19` | 25,292.0 ms | 803.9 | 1.01x (no effect) |

`taskpolicy` recovered performance to within 7% of the original solo, no-load baseline measured
in Phase 1 (4,078.7 ms) — effectively eliminating the entire 32-process contention penalty.
`nice`, by contrast, produced no measurable improvement at all, and if anything trended slightly
worse. This sharp contrast is itself an architectural finding: on Apple Silicon, the scheduler's
decision to place work on Performance vs. Efficiency cores is governed by QoS class, not by the
legacy Unix priority number that `nice` adjusts. A generic, textbook mitigation (`nice`) fails
completely on this architecture, while a mitigation designed around the chip's actual
heterogeneous-core scheduling model succeeds dramatically — directly supporting the project's
central claim that architecture-aware diagnosis and intervention outperforms generic assumptions
about system performance.

## 4. Discussion

The results reframe the common "too many tabs" complaint in a way that directly contradicts its
usual explanation. If the slowdown were a general resource-exhaustion effect — insufficient RAM,
swapping, or an overloaded storage subsystem — the I/O-bound benchmark should have degraded
alongside the CPU-bound one, since both ultimately depend on shared system resources. It did not:
I/O latency stayed within 13% of baseline across the entire range, while CPU-bound latency grew
nearly sixfold. The slowdown is therefore best understood as a CPU scheduling and cache phenomenon
specific to compute-bound work, not a symptom of the machine running low on a shared resource like
memory.

The stability of the "excess factor" once load exceeds the core count (a consistent ~1.43x from
level 8 through level 32, Table 2) is itself informative. A mechanism that worsened indefinitely
with more competing processes would suggest runaway, cascading degradation — for example, a cache
that becomes progressively less useful the more processes compete for it. Instead, the tax
plateaus, suggesting a comparatively fixed architectural cost (the overhead of a context switch
and the cache state it displaces) that is incurred once oversubscription begins, rather than one
that compounds with its severity. The smaller but non-zero excess observed even below the core
count (levels 2 and 4) points to a second, Apple-Silicon-specific detail: because the scheduler
can place threads on either Performance or Efficiency cores, contention effects can appear before
the system is "full" in the naive core-counting sense used in Table 2's model.

The mitigation result is the strongest evidence that this is fundamentally a scheduling problem,
not a capacity problem. `taskpolicy -c background` did not add any memory, CPU cores, or cache —
it only changed how the existing hardware was allocated among competing processes, and that alone
recovered 98.7% of the lost performance. If the original slowdown had genuinely been caused by
insufficient RAM, no scheduling-only intervention could have fixed it; the fact that one did
confirms the diagnostic conclusion from Section 3.1. The sharp contrast between `taskpolicy`
(5.73x faster) and `nice` (no measurable effect) adds a further, more specific point: on Apple
Silicon, the operating system's heterogeneous-core placement decisions are driven by QoS class,
not by the legacy Unix priority value that `nice` adjusts. A mitigation strategy built around how
this specific architecture actually schedules work succeeded where a generic, architecture-naive
strategy failed outright — the central argument of this project in microcosm.

Two limitations should be noted. First, the explanation for *why* each of `cpu_bench`'s dispatches
becomes less productive under heavy contention (Section 3.2) — more cache state evicted by a
larger pool of competing processes during each wait — is inferred from dispatch-count and
power-draw patterns rather than measured directly with hardware cache-miss counters. This was a
deliberate scope decision rather than an oversight: Apple does not publicly document a full
hardware performance-counter event list for Apple Silicon the way Intel and Linux's `perf` do, so
attempting direct cache-miss measurement carried a real risk of consuming a disproportionate share
of the one-month project window for an inconclusive result. Given that the dispatch-count and
power-draw evidence already converged cleanly and consistently across load levels, priority was
given to breadth — seven load levels, three mechanism captures, and three mitigation conditions —
over exhaustively instrumenting every intermediate inference. Second, all results come from a
single machine (one Apple M1
system) running synthetic microbenchmarks rather than real applications or browser tabs; the
specific numbers (a ~1.43x excess factor, a 5.73x mitigation speedup) are unlikely to transfer
exactly to other chips, operating systems, or real-world workloads. The broader principle this
project demonstrates — that diagnosing the actual scheduling mechanism before choosing a fix
outperforms a generic assumption about the cause — is architecture-independent even where the
exact numbers are not.

## 5. Conclusion

This project set out to test a belief almost everyone holds but rarely examines: that a computer
slowing down under heavy multitasking is a RAM problem. The evidence says otherwise. CPU-bound
work slowed by nearly 6x under escalating background load while I/O-bound work barely moved,
and once load exceeded the machine's core count, the slowdown settled into a consistent ~1.43x
tax beyond what simple CPU-time-sharing would predict — the signature of a scheduling and cache
phenomenon, not a memory-capacity one. Most decisively, a mitigation that added no memory or
cores at all, only a smarter scheduling policy for background processes, recovered 98.7% of the
lost performance, while the generic textbook fix did nothing. The cause was never insufficient
RAM; it was where and how the operating system chose to run competing work on a heterogeneous
chip. More broadly, this project demonstrates that diagnosing the actual architectural mechanism
behind a performance problem, before reaching for a familiar but untested explanation, is what
makes a real fix possible. Future work could extend this diagnostic-then-intervene approach to
other architectures and to real application workloads rather than synthetic benchmarks, to test
how far the underlying principle generalizes beyond the single machine studied here.

## 6. References

Apple Inc. 2026. "dtrace(1) — DTrace Dynamic Tracing Compiler and Tracing Utility." *Darwin/macOS
Manual Pages*. Accessed November 2026.

Apple Inc. 2026. "powermetrics(8) — Report System Power and Thermal Information." *Darwin/macOS
Manual Pages*. Accessed November 2026.

Apple Inc. 2026. "taskpolicy(8) — Execute a Program with an Altered I/O or Scheduling Policy."
*Darwin/macOS Manual Pages*. Accessed November 2026.

Apple Inc. 2026. "nice(1) and renice(8) — Set or Alter Process Scheduling Priority." *Darwin/macOS
Manual Pages*. Accessed November 2026.

*Note: this project is original empirical research rather than a literature synthesis, so its
references are the primary technical documentation for the system tools used in the methodology
(Section 2) rather than an academic literature review. No academic sources were consulted or
relied upon for the project's core claims, which rest entirely on the experiments described in
Sections 2-3.*

## 7. Appendices

### Appendix A: Benchmark and load-generator source code (C, compiled with `clang -O2`)

**A.1 `cpu_bench.c`** (CPU-bound pointer-chasing benchmark)
```c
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
```

**A.2 `io_bench.c`** (I/O-bound benchmark)
```c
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
```

**A.3 `loadgen.c`** (background "noisy neighbor" process)
```c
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
```

### Appendix B: Raw diagnostic-phase data (`results/diagnostic_results.csv`)

5 trials per benchmark (`cpu`/`io`) at each of 7 background-load levels (0, 2, 4, 8, 16, 24, 32),
underlying Tables 1 and 2 in Section 3.1.

```csv
level,trial,benchmark,elapsed_ms
0,1,cpu,4130.000
0,1,io,22.077
0,2,cpu,4096.954
0,2,io,21.183
0,3,cpu,4080.692
0,3,io,20.274
0,4,cpu,4067.132
0,4,io,18.765
0,5,cpu,4018.757
0,5,io,19.864
2,1,cpu,4879.475
2,1,io,19.784
2,2,cpu,4900.501
2,2,io,20.494
2,3,cpu,4890.572
2,3,io,21.562
2,4,cpu,4960.274
2,4,io,21.807
2,5,cpu,5163.231
2,5,io,21.281
4,1,cpu,5210.296
4,1,io,22.748
4,2,cpu,5173.287
4,2,io,22.773
4,3,cpu,5197.882
4,3,io,23.370
4,4,cpu,5201.981
4,4,io,24.214
4,5,cpu,5156.272
4,5,io,22.789
8,1,cpu,6547.866
8,1,io,21.571
8,2,cpu,6447.883
8,2,io,22.133
8,3,cpu,6590.791
8,3,io,22.089
8,4,cpu,6544.590
8,4,io,23.875
8,5,cpu,6496.607
8,5,io,22.159
16,1,cpu,12972.243
16,1,io,22.211
16,2,cpu,12510.885
16,2,io,21.584
16,3,cpu,12326.379
16,3,io,21.451
16,4,cpu,12449.286
16,4,io,22.153
16,5,cpu,12620.451
16,5,io,21.523
24,1,cpu,18064.163
24,1,io,21.350
24,2,cpu,18253.730
24,2,io,22.118
24,3,cpu,18287.707
24,3,io,21.904
24,4,cpu,18411.929
24,4,io,21.628
24,5,cpu,18362.103
24,5,io,21.506
32,1,cpu,23992.132
32,1,io,20.829
32,2,cpu,23975.116
32,2,io,21.978
32,3,cpu,23832.639
32,3,io,22.334
32,4,cpu,24085.092
32,4,io,22.057
32,5,cpu,24084.568
32,5,io,22.258
```

### Appendix C: Raw mitigation-phase data (`results/mitigation_results.csv`)

5 trials per condition at load level 32, underlying Table 4 in Section 3.3.

```csv
condition,trial,elapsed_ms
baseline,1,25955.842
baseline,2,24551.215
baseline,3,24757.356
baseline,4,24852.358
baseline,5,24655.616
taskpolicy,1,4408.361
taskpolicy,2,4367.871
taskpolicy,3,4347.385
taskpolicy,4,4333.382
taskpolicy,5,4321.330
nice,1,24481.820
nice,2,24588.473
nice,3,24867.380
nice,4,26364.450
nice,5,26157.843
```

### Appendix D: Scheduling/power instrumentation captures

Full `dtrace` (`sched:::on-cpu` dispatch counts, 5-second window) and `powermetrics`
(`tasks,cpu_power` samplers) output at load levels 0, 8, and 32 — six files totaling several
hundred lines each — are provided as supplementary files accompanying this submission
(`dtrace_level0.txt`, `dtrace_level8.txt`, `dtrace_level32.txt`, `powermetrics_level0.txt`,
`powermetrics_level8.txt`, `powermetrics_level32.txt`), rather than reproduced in full here. The
specific figures extracted from these captures and used in Table 3 (Section 3.2) are: `cpu_bench`
on-CPU dispatch counts of 6, 2,002, and 1,095 at levels 0, 8, and 32 respectively; `loadgen`
dispatch counts of 16,914 and 34,013 at levels 8 and 32; and CPU power draw of 93 mW, 2,201 mW,
and 2,949 mW at levels 0, 8, and 32 respectively.
