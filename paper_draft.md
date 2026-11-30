# Beyond RAM: Isolating and Mitigating the Real Cause of Multitasking Slowdown on Modern Computers

Divine ITANGAMAHORO (Student ID: 81808)

## Abstract

Most people assume that a computer slowing down once too many apps or browser tabs are open means
it needs more RAM. This project puts that assumption to the test on an Apple M1 laptop, using a
cache-sensitive CPU-bound benchmark, an I/O-bound benchmark, and a background-load generator that
stands in for extra open applications. Wall-clock latency was measured across seven escalating
background-load levels, from 0 to 32 processes on an 8-core machine, and compared against a simple
model of CPU time-sharing. `dtrace` and `powermetrics` were then used to capture scheduling and
power data at three representative levels. The CPU-bound benchmark slowed by nearly six times
under heavy load, while the I/O-bound benchmark barely changed at all. Once background load
exceeded the machine's core count, the slowdown beyond what simple time-sharing predicts settled
into a steady ~1.43x penalty, pointing to a fixed scheduling and cache cost rather than a shortage
of memory. A mitigation phase then tested whether this lost performance could be recovered without
adding any memory or cores at all: launching the background processes under
`taskpolicy -c background`, an Apple-Silicon-aware scheduling clamp, recovered 98.7% of the lost
performance (5.73 times faster than the unmitigated case), while the classic Unix command
`nice -n 19` made no real difference. Together, these results show that multitasking slowdown on
this architecture comes from CPU scheduling and cache behavior specific to compute-bound work, not
from running out of RAM, and that a fix designed around how the chip actually schedules work
succeeds where a generic, textbook fix does not. The broader lesson is that diagnosing the real
architectural cause of a performance problem is worth doing before reaching for the familiar
explanation.

## Keywords
Computer architecture; CPU scheduling; cache thrashing; context switching; heterogeneous multi-core processors; quality of service (QoS) scheduling

## Research Question

Does the slowdown people experience when running many applications or browser tabs at once
actually come from insufficient RAM, as is commonly assumed, or is it better explained by CPU
scheduling and cache effects on modern multi-core processors? And if the real cause can be
identified, can a fix targeted at that specific cause outperform a generic one?

## 1. Introduction

Almost anyone who has used a computer has felt the same thing: it gets noticeably slower once
enough apps or tabs are open. Ask why, and the answer is almost always "not enough RAM" — a belief
that shapes what people buy and how they troubleshoot a sluggish laptop, yet is rarely tested
directly. Modern processors, including the heterogeneous multi-core chips now standard in laptops
and phones, can produce the same sluggish symptom through several different mechanisms: memory
pressure and swapping, CPU cache thrashing as competing processes evict each other's cached data,
or context-switching overhead as the scheduler divides a fixed number of cores among more
processes. These are not interchangeable: each implies a different fix, and "just add more RAM"
only helps if memory pressure is actually the problem.

This project tests that question directly, on the author's own Apple M1 laptop, a reasonably
representative example of the heterogeneous Performance/Efficiency-core design now common in
consumer hardware. Rather than assuming an explanation, it treats the cause of multitasking
slowdown as something to measure, then asks: once a cause is identified, does fixing it
specifically beat a generic intervention?

The project has two parts. The first is diagnostic: measure how a CPU-bound and an I/O-bound
workload each respond as background processes increase from zero to well past the core count,
using scheduling data to identify which mechanism, rather than memory exhaustion, is responsible.
The second is interventional: test whether a mitigation built around that mechanism recovers lost
performance, and whether a generic alternative fails by comparison. Together these push the
project past description into the "investigate and address" territory expected of original
research.

The rest of the paper is organized as follows. Section 2 describes the benchmarks, the
background-load generator, and the profiling and mitigation tools used to capture scheduling
behavior. Section 3 presents the escalating-load results, the scheduling data that explains them,
and the mitigation experiment. Section 4 discusses what these findings mean, including why they
are specific to Apple Silicon's scheduling model, and is upfront about the project's limitations.
Section 5 concludes.

## 2. Methodology

All experiments ran on a single Apple M1 MacBook Pro (4 Performance cores, 4 Efficiency cores,
macOS), a representative example of the heterogeneous hardware described in Section 1. Two
benchmarks and one background-load generator, all written in C and compiled with `clang -O2`,
formed the basis of every experiment.

The CPU-bound benchmark (`cpu_bench`) builds a random cyclic permutation over a 64MB array and
walks it for 50,000,000 steps (`idx = next[idx]`). Since each access depends on the previous one,
neither the compiler nor out-of-order execution/prefetching can hide the real cost of a cache
miss, so elapsed time is a direct, honest proxy for memory/cache latency. The I/O-bound benchmark
(`io_bench`) writes, `fsync`s, and reads back a 64KB buffer 500 times, forcing genuine blocking I/O
rather than page-cache-only access, so any CPU/cache-specific slowdown would show up as an
asymmetry between the two rather than affecting both equally. The background-load generator
(`loadgen`) runs the same pointer-chasing workload continuously, one process per simulated open
app/tab, until terminated.

The diagnostic phase escalated background load across seven levels (0, 2, 4, 8, 16, 24, 32
`loadgen` processes, bracketing the 8-core count), running 5 trials per benchmark at each level and
logging wall-clock latency (`scripts/run_experiment.sh`). Observed slowdown was compared against a
naive CPU-time-sharing model, `max(1, (level+1)/8)`, to separate ordinary time-division from any
extra architectural cost.

To find out what that additional cost actually consists of, three load levels spanning the
diagnostic curve (0, 8, 32) were chosen for direct scheduling instrumentation: `sudo dtrace`,
counting how many times `cpu_bench` and the competing `loadgen` processes were dispatched onto a
CPU core within a fixed 5-second window (`sched:::on-cpu`), and `sudo powermetrics`, recording
per-cluster CPU core residency and power draw (`scripts/capture_profile.sh`).

A mitigation phase (Phase 2) then tested whether demoting the background `loadgen` processes,
leaving `cpu_bench` untouched, could recover lost performance at the heaviest level (32). Three
conditions were compared, 5 trials each: normal launch (baseline), `taskpolicy -c background` (a
QoS clamp steering processes toward Efficiency cores and the lowest tier), and `nice -n 19`
(classic priority demotion), via `scripts/run_mitigation.sh`. Neither tool needed elevated
privileges, since both only reduce a process's own resource claim; the scheduling-instrumentation
tools above did require `sudo`, reflecting macOS's restriction of fine-grained activity monitoring
to interactively authenticated sessions.

## 3. Results

### 3.1 Wall-clock slowdown scales far beyond simple CPU-time dilution

Table 1 reports mean benchmark latency (5 trials each) as background load rises from 0 to 32
processes on this 8-core (4P+4E) machine.

| Background processes | CPU-bound latency (ms) | CPU slowdown | I/O-bound latency (ms) | I/O slowdown |
|---:|---:|---:|---:|---:|
| 0  | 4,078.7  | 1.00x | 20.43 | 1.00x |
| 2  | 4,958.8  | 1.22x | 20.99 | 1.03x |
| 4  | 5,187.9  | 1.27x | 23.18 | 1.13x |
| 8  | 6,525.5  | 1.60x | 22.37 | 1.09x |
| 16 | 12,575.8 | 3.08x | 21.78 | 1.07x |
| 24 | 18,275.9 | 4.48x | 21.70 | 1.06x |
| 32 | 23,993.9 | 5.88x | 21.89 | 1.07x |

The CPU-bound benchmark slows by nearly six times under heavy load, while the I/O-bound benchmark
barely moves (1.0-1.13x baseline). That asymmetry is the first clue the slowdown is a CPU and
scheduling phenomenon rather than a general system-wide effect, since memory pressure or swapping
would be expected to slow I/O-bound work too.

To check whether this is simply CPU time split among more processes, the slowdown was compared
against a naive CPU-time-sharing model, `naive(level) = max(1, (level + 1) / 8)`, for this 8-core
machine. Table 2 shows the resulting "excess factor": observed slowdown divided by this
prediction.

| Background processes | Naive model | Observed | Excess factor |
|---:|---:|---:|---:|
| 0  | 1.00x | 1.00x | 1.00x |
| 2  | 1.00x | 1.22x | 1.22x |
| 4  | 1.00x | 1.27x | 1.27x |
| 8  | 1.12x | 1.60x | 1.42x |
| 16 | 2.12x | 3.08x | 1.45x |
| 24 | 3.12x | 4.48x | 1.43x |
| 32 | 4.12x | 5.88x | 1.43x |

Once load exceeds the core count (level 8+), the excess factor settles at a remarkably consistent
~1.43x, whether contention is moderate (8) or severe (32) — a fixed architectural tax rather than
a penalty that worsens indefinitely. Even below the core count (levels 2, 4) there is already a
smaller excess of 1.22-1.27x, though the naive model predicts none at all. This likely reflects
Apple Silicon's heterogeneous design: with both Performance and Efficiency cores available, the
scheduler can displace work onto slower Efficiency cores before the system is technically "full"
by core count alone.

### 3.2 Scheduling mechanism: dispatch frequency vs. dispatch cost

To identify what the excess factor consists of, `dtrace` counted how many times the benchmark was
dispatched onto a CPU core (`sched:::on-cpu`) in a fixed 5-second window at three load levels,
alongside `powermetrics` power draw as a rough activity proxy. Table 3 summarizes these captures.

| Level | `cpu_bench` on-CPU dispatches (5s) | Background `loadgen` dispatches (5s) | CPU power draw |
|---:|---:|---:|---:|
| 0  | 6     | -      | 93 mW   |
| 8  | 2,002 | 16,914 | 2,201 mW |
| 32 | 1,095 | 34,013 | 2,949 mW |

Two things stand out. From 0 to 8 background processes, the benchmark's own dispatch count jumps
over 300x (6 to 2,002), direct evidence that context-switching rises sharply even at moderate
oversubscription. More surprising: from 8 to 32 processes, dispatch count actually drops (2,002 to
1,095) even as wall-clock slowdown worsens (1.60x to 5.88x) and power draw keeps climbing (2,201
to 2,949 mW). This points to a mechanism shift: at moderate load the cost comes from switching
frequently; at heavy load the benchmark is dispatched less often but each turn accomplishes less,
consistent with a colder cache each time, since a much larger pool of competitors (`loadgen`
dispatches: 16,914 to 34,013) evicts more of its cached data during the now-longer waits between
turns. This cache-reload explanation is inferred from dispatch-count and power-draw patterns, not
measured directly via hardware cache-miss counters (see limitations in Section 4).

### 3.3 Mitigation results

Phase 2 tested whether demoting the 32 background `loadgen` processes (leaving the benchmark
untouched) could recover this lost performance. Three conditions were compared at load level 32,
5 trials each: an unmitigated baseline, `loadgen` launched under `taskpolicy -c background` (a
QoS clamp), and under `nice -n 19` (classic Unix priority demotion). Table 4 summarizes the
results.

| Condition | Mean latency | Std. dev. | vs. baseline |
|---|---:|---:|---:|
| Baseline (unmitigated) | 24,954.5 ms | 510.7 | 1.00x |
| `taskpolicy -c background` | 4,355.7 ms | 30.6 | **0.175x (5.73x faster)** |
| `nice -n 19` | 25,292.0 ms | 803.9 | 1.01x (no effect) |

`taskpolicy` brought performance back to within 7% of the original no-load baseline (4,078.7 ms),
essentially erasing the entire contention penalty. `nice` made no real difference, if anything
trending slightly worse. This contrast is itself an architectural finding: on Apple Silicon,
Performance-vs-Efficiency core placement is governed by QoS class, not the legacy priority number
`nice` adjusts — a generic textbook fix failed completely, while a fix matched to the chip's real
scheduling model succeeded dramatically.

## 4. Discussion

These results push back against the usual explanation for "too many tabs" slowdown. A general
resource-exhaustion problem (insufficient RAM, swapping, an overloaded disk) should have degraded
the I/O-bound benchmark along with the CPU-bound one, since both share the same system resources.
It did not: I/O latency stayed within 13% of baseline while CPU-bound latency grew almost six
times. This looks like a CPU scheduling and cache phenomenon specific to compute-bound work, not a
sign the machine is low on memory.

The excess factor plateauing at roughly 1.43x from level 8 to level 32 is informative on its own.
A mechanism that worsened indefinitely with more competing processes would suggest runaway,
cascading degradation. Instead it levels off, fitting a comparatively fixed cost, the overhead of
a context switch and the cache state it displaces, that kicks in once oversubscription begins
rather than compounding with severity. The smaller excess already visible below the core count
(levels 2, 4) points to something Apple-Silicon-specific: since the scheduler can place threads on
either core type, contention can appear before the system is "full" by simple core count.

The mitigation result is the strongest evidence this is a scheduling problem, not a capacity one.
`taskpolicy -c background` added no memory, cores, or cache; it only changed how existing hardware
was allocated, and that alone recovered 98.7% of the lost performance. If the slowdown had
genuinely been caused by too little RAM, a scheduling-only fix should not have worked, so the fact
that it did confirms the diagnosis in Section 3.1. The sharp `taskpolicy`/`nice` difference adds a
more specific point: Performance-vs-Efficiency core placement on Apple Silicon is decided by QoS
class, not the legacy priority value `nice` adjusts, so a fix matched to the real scheduling model
succeeded where a generic one failed outright.

Two things limit these results. First, the explanation for why each dispatch becomes less
productive under heavy contention (more cache state evicted during longer waits) is inferred from
dispatch-count and power-draw patterns, not measured directly via hardware cache-miss counters.
This was deliberate, not an oversight: Apple does not publicly document a full performance-counter
event list for Apple Silicon the way Intel and Linux's `perf` do, so direct cache-miss measurement
risked consuming a disproportionate share of the one-month window for an inconclusive result;
given that the available evidence already converged cleanly, priority went to breadth (seven load
levels, three mechanism captures, three mitigation conditions) instead. Second, every result comes
from a single Apple M1 machine running synthetic microbenchmarks, not real applications, so the
specific numbers (~1.43x excess, 5.73x speedup) are unlikely to transfer exactly elsewhere. What
should generalize is the principle: diagnosing the real mechanism before fixing it beats assuming
a generic cause, even where the numbers don't travel.

## 5. Conclusion

This project set out to test a belief almost everyone holds but rarely checks: that multitasking
slowdown means a computer needs more RAM. The evidence says otherwise. CPU-bound work slowed
nearly six times under escalating background load while I/O-bound work barely moved, and once
load passed the core count, slowdown settled into a steady ~1.43x tax beyond what simple
time-sharing predicts, the signature of a scheduling and cache problem, not a memory one. Most
convincingly, a fix adding no memory or cores at all, just a smarter scheduling policy for
background processes, recovered 98.7% of the lost performance, while the generic textbook fix did
nothing. The cause was never insufficient RAM; it was how the operating system placed competing
work on a chip with two different kinds of cores. More broadly, this project shows that
identifying the actual mechanism behind a performance problem, instead of reaching for a familiar
but untested explanation, is what makes a real fix possible. Future work could extend this
diagnose-then-intervene approach to other chips and real application workloads, to see how far the
principle travels beyond the one machine studied here.

## 6. Data and Code Availability

All source code (the three C benchmarks and the experiment driver scripts), the raw CSV results
from both the diagnostic and mitigation phases, and the full `dtrace`/`powermetrics` scheduling
captures used in this paper are publicly available at:

**https://github.com/Divine-coder250/multitasking-slowdown-research**

The repository's README explains how to rebuild and rerun every experiment described in Section 2
on a similar machine.

## 7. Declaration of Generative AI Use

Generative AI (Claude, developed by Anthropic) was used throughout this project as a working tool,
under the author's direction and review, in the following ways:

- Helping design and write the C benchmark programs and the shell scripts used to run the
  experiments described in Section 2.
- Helping troubleshoot practical issues encountered while actually running the experiments (for
  example, catching and correcting a profiling capture that had not actually been run under real
  background load before the data was accepted).
- Performing the statistical calculations reported in Tables 1-4 (means, standard deviations, the
  naive-model comparison, and the recovery-percentage calculation in Section 3.3), which were then
  checked against the raw data in the linked repository.
- Assisting with drafting and revising the prose of this manuscript.

The author chose the research question, decided what to test and how, personally ran every
experiment on their own machine, reviewed the code before executing it, and takes responsibility
for understanding, defending, and standing behind every claim, method, and result in this paper.
No results, references, or data in this paper were fabricated or generated without a corresponding
real experiment; all raw data is available in the linked repository for independent verification.

## 8. References

Apple Inc. 2026. "dtrace(1) — DTrace Dynamic Tracing Compiler and Tracing Utility." *Darwin/macOS
Manual Pages*. Accessed November 2026.

Apple Inc. 2026. "powermetrics(8) — Report System Power and Thermal Information." *Darwin/macOS
Manual Pages*. Accessed November 2026.

Apple Inc. 2026. "taskpolicy(8) — Execute a Program with an Altered I/O or Scheduling Policy."
*Darwin/macOS Manual Pages*. Accessed November 2026.

Apple Inc. 2026. "nice(1) and renice(8) — Set or Alter Process Scheduling Priority." *Darwin/macOS
Manual Pages*. Accessed November 2026.

*Note: this is original empirical research, not a literature synthesis, so these references are
the technical documentation for the tools used in Section 2 rather than an academic literature
review. No academic sources were relied upon for the project's core claims, which rest entirely on
the experiments in Sections 2-3 and are independently verifiable through the repository linked in
Section 6.*
