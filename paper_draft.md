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
enough apps or browser tabs are open. Ask why, and the answer is almost always the same: not
enough RAM. That belief shapes what people buy, how they troubleshoot a sluggish laptop, and what
"fixing" a slow computer is assumed to mean. Yet it is rarely tested directly. Modern processors,
including the heterogeneous multi-core chips now standard in laptops and phones, can produce the
exact same symptom, a sluggish foreground app, through several different mechanisms: memory
pressure and swapping, CPU cache thrashing as competing processes repeatedly evict each other's
cached data, or context-switching overhead as the scheduler divides a fixed number of cores among
a growing number of runnable processes. These are not interchangeable explanations. Each one
implies a different fix, and "just add more RAM" only helps if memory pressure is actually the
problem.

This project tests that question directly, using the author's own Apple M1 laptop as the test
machine, a reasonably representative example of the heterogeneous Performance/Efficiency-core
design now common in consumer hardware. Rather than starting from an assumed explanation, it
treats the cause of multitasking slowdown as something to actually measure, and then goes a step
further: once a cause is identified, does fixing that specific cause work better than a generic
intervention would?

The project has two parts. The first is diagnostic: measure how a CPU-bound workload and an
I/O-bound workload each respond as the number of background processes increases from zero to well
past the machine's core count, and use OS- and hardware-level scheduling data to work out which
mechanism, rather than memory exhaustion, is actually responsible. The second is interventional:
once the dominant mechanism is known, test whether a mitigation built around that specific
mechanism can recover the lost performance, and whether a generic alternative fails by comparison.
Together these two parts push the project past simple description and into the "investigate and
address" territory expected of original research.

The rest of the paper is organized as follows. Section 2 describes the benchmarks, the
background-load generator, and the profiling and mitigation tools used to capture scheduling
behavior. Section 3 presents the escalating-load results, the scheduling data that explains them,
and the mitigation experiment. Section 4 discusses what these findings mean, including why they
are specific to Apple Silicon's scheduling model, and is upfront about the project's limitations.
Section 5 concludes.

## 2. Methodology

All experiments ran on a single Apple M1 MacBook Pro (4 Performance cores, 4 Efficiency cores,
macOS), used here as a representative example of the heterogeneous consumer hardware described in
Section 1. Two benchmarks and one background-load generator, all written in C and compiled with
`clang -O2`, formed the basis of every experiment.

The CPU-bound benchmark (`cpu_bench`) builds a random cyclic permutation over a 64MB array and
walks it for 50,000,000 steps (`idx = next[idx]`). Because each memory access depends on the
result of the previous one, neither the compiler nor the CPU's out-of-order execution or
prefetching can hide the real cost of a cache miss, so elapsed wall-clock time is a direct, honest
proxy for memory and cache latency. The I/O-bound benchmark (`io_bench`) instead writes, `fsync`s,
and reads back a 64KB buffer 500 times in a row, forcing genuine blocking I/O rather than
page-cache-only access, so that any slowdown specific to CPU and cache contention would show up as
an asymmetry between the two benchmarks rather than affecting both equally. The background-load
generator (`loadgen`) runs the same pointer-chasing workload continuously, one process per
simulated open application or tab, until it is terminated.

The diagnostic phase escalated background load across seven levels (0, 2, 4, 8, 16, 24, 32
concurrent `loadgen` processes, bracketing the machine's 8-core count), running 5 trials of each
benchmark at every level and logging wall-clock latency (`scripts/run_experiment.sh`). The observed
slowdown was then compared against a naive CPU-time-sharing model, `max(1, (level+1)/8)`, to
separate ordinary time-division from any additional architectural cost.

To find out what that additional cost actually consists of, three load levels spanning the
diagnostic curve (0, 8, 32) were chosen for direct scheduling instrumentation: `sudo dtrace`,
counting how many times `cpu_bench` and the competing `loadgen` processes were dispatched onto a
CPU core within a fixed 5-second window (`sched:::on-cpu`), and `sudo powermetrics`, recording
per-cluster CPU core residency and power draw (`scripts/capture_profile.sh`).

Once the dominant mechanism was identified, a mitigation phase (Phase 2) tested whether demoting
the background `loadgen` processes, while leaving `cpu_bench` itself untouched, could recover the
lost performance at the heaviest load level (32). Three conditions were compared, 5 trials each:
background processes launched normally (baseline), launched under `taskpolicy -c background` (a
QoS clamp intended to steer them toward Efficiency cores and the lowest scheduling tier), and
launched under `nice -n 19` (classic Unix priority demotion), via `scripts/run_mitigation.sh`.
Neither mitigation tool needed elevated privileges, since both only reduce the resource claim of a
process the user already owns. The scheduling-instrumentation tools above did require `sudo`,
reflecting macOS's deliberate restriction of fine-grained system activity monitoring to
interactively authenticated sessions.

## 3. Results

### 3.1 Wall-clock slowdown scales far beyond simple CPU-time dilution

Table 1 reports mean benchmark latency, averaged over 5 trials, for both benchmarks as background
load increases from 0 to 32 concurrent processes on this 8-core (4P+4E) machine.

| Background processes | CPU-bound latency (ms) | CPU slowdown | I/O-bound latency (ms) | I/O slowdown |
|---:|---:|---:|---:|---:|
| 0  | 4,078.7  | 1.00x | 20.43 | 1.00x |
| 2  | 4,958.8  | 1.22x | 20.99 | 1.03x |
| 4  | 5,187.9  | 1.27x | 23.18 | 1.13x |
| 8  | 6,525.5  | 1.60x | 22.37 | 1.09x |
| 16 | 12,575.8 | 3.08x | 21.78 | 1.07x |
| 24 | 18,275.9 | 4.48x | 21.70 | 1.06x |
| 32 | 23,993.9 | 5.88x | 21.89 | 1.07x |

The CPU-bound benchmark slows by nearly six times under heavy load. The I/O-bound benchmark
barely moves, staying within 1.0 to 1.13 times its baseline across the entire range. That
asymmetry is the first clue that the slowdown is a CPU and scheduling phenomenon rather than a
general system-wide effect: a problem like memory pressure or swapping would be expected to slow
down I/O-bound work too, not just CPU-bound work.

To check whether this is simply explained by splitting a fixed amount of CPU time among more
processes, the observed slowdown was compared against a naive CPU-time-sharing model,
`naive(level) = max(1, (level + 1) / 8)`, using the machine's 8 cores. Table 2 shows the resulting
"excess factor": the ratio of the actual slowdown to what this naive model predicts.

| Background processes | Naive model | Observed | Excess factor |
|---:|---:|---:|---:|
| 0  | 1.00x | 1.00x | 1.00x |
| 2  | 1.00x | 1.22x | 1.22x |
| 4  | 1.00x | 1.27x | 1.27x |
| 8  | 1.12x | 1.60x | 1.42x |
| 16 | 2.12x | 3.08x | 1.45x |
| 24 | 3.12x | 4.48x | 1.43x |
| 32 | 4.12x | 5.88x | 1.43x |

Once load genuinely exceeds the core count (level 8 and above), the excess factor settles at a
remarkably consistent ~1.43x, whether the contention is moderate (8 processes) or severe (32).
That consistency suggests a fixed architectural tax layered on top of ordinary time-sharing,
rather than a penalty that keeps getting worse the more processes pile on. Even below the core
count, at levels 2 and 4, there is already a smaller but real excess of 1.22-1.27x, even though
the naive model predicts no slowdown at all. A likely explanation is Apple Silicon's heterogeneous
core design: with both Performance and Efficiency cores available, the scheduler can start
displacing work onto slower Efficiency cores before the system is technically "full" in a simple
core-counting sense.

### 3.2 Scheduling mechanism: dispatch frequency vs. dispatch cost

To find out what that excess factor actually consists of, `dtrace` was used to count how many
times the benchmark process was dispatched onto a CPU core (`sched:::on-cpu`) during a fixed
5-second window, at three load levels, alongside `powermetrics` CPU power draw as a rough proxy
for overall scheduling activity. Table 3 summarizes these captures.

| Level | `cpu_bench` on-CPU dispatches (5s) | Background `loadgen` dispatches (5s) | CPU power draw |
|---:|---:|---:|---:|
| 0  | 6     | -      | 93 mW   |
| 8  | 2,002 | 16,914 | 2,201 mW |
| 32 | 1,095 | 34,013 | 2,949 mW |

Two things stand out here. Going from 0 to 8 background processes, the benchmark's own on-CPU
dispatch count jumps by more than 300 times, from 6 to 2,002, which is direct evidence that
context-switching increases sharply even at moderate oversubscription. More surprising is what
happens between 8 and 32 processes: the benchmark's dispatch count actually drops, from 2,002 to
1,095, even though its wall-clock slowdown gets much worse (1.60x to 5.88x) and total system power
draw keeps climbing (2,201 to 2,949 mW). That points to a shift in what dominates as
oversubscription deepens. At moderate load, the cost comes mainly from switching frequently. At
heavy load, the benchmark is dispatched less often, but each turn appears to accomplish less,
which fits with each dispatch starting from a colder cache: with a much larger pool of competing
processes now active (`loadgen` dispatch counts rise from 16,914 to 34,013), more of the
benchmark's cached data is likely evicted during its now-longer waits between turns. That
cache-reload explanation is inferred from the dispatch-count and power-draw pattern, not measured
directly with hardware cache-miss counters, which fell outside this project's scope (the
limitations section below explains why).

### 3.3 Mitigation results

Phase 2 tested whether demoting the 32 background `loadgen` processes, while leaving the benchmark
itself untouched, could recover the performance lost above. Three conditions were compared at
load level 32, 5 trials each: an unmitigated baseline, background processes launched under
`taskpolicy -c background` (a QoS clamp), and background processes launched under `nice -n 19`
(the classic Unix way to demote a process's priority). Table 4 summarizes the results.

| Condition | Mean latency | Std. dev. | vs. baseline |
|---|---:|---:|---:|
| Baseline (unmitigated) | 24,954.5 ms | 510.7 | 1.00x |
| `taskpolicy -c background` | 4,355.7 ms | 30.6 | **0.175x (5.73x faster)** |
| `nice -n 19` | 25,292.0 ms | 803.9 | 1.01x (no effect) |

`taskpolicy` brought performance back to within 7% of the original solo, no-load baseline from
Phase 1 (4,078.7 ms), essentially erasing the entire 32-process contention penalty. `nice`, on the
other hand, made no real difference at all, and if anything trended slightly worse. That contrast
is itself an architectural finding: on Apple Silicon, whether work runs on a Performance or an
Efficiency core is governed by QoS class, not by the legacy priority number that `nice` adjusts. A
generic, textbook fix failed completely on this architecture, while a fix built around how the
chip actually schedules work succeeded dramatically, which is the central argument of this
project in miniature.

## 4. Discussion

These results push back against the usual explanation for the "too many tabs" complaint. If the
slowdown were a general resource-exhaustion problem, insufficient RAM, swapping, or an overloaded
disk, the I/O-bound benchmark should have degraded along with the CPU-bound one, since both
ultimately share the same system resources. It did not: I/O latency stayed within 13% of baseline
the whole time, while CPU-bound latency grew by almost six times. The slowdown looks like a CPU
scheduling and cache phenomenon specific to compute-bound work, not a sign that the machine is
running low on something like memory.

The fact that the excess factor plateaus, holding at roughly 1.43x from level 8 all the way to
level 32, is informative in its own right. If the underlying mechanism kept getting worse the more
processes piled on, that would point to runaway, cascading degradation, a cache that becomes
progressively less useful the more it gets fought over. Instead the tax levels off, which fits
better with a comparatively fixed cost, the overhead of a context switch and the cache state it
displaces, that kicks in once oversubscription begins rather than one that keeps compounding with
severity. The smaller excess already visible below the core count, at levels 2 and 4, points to
something more specific to this chip: because the scheduler can place threads on either
Performance or Efficiency cores, contention can start showing up before the system is "full" in
the simple core-counting sense used for Table 2.

The mitigation result is the strongest evidence that this is a scheduling problem rather than a
capacity problem. `taskpolicy -c background` did not add any memory, cores, or cache; it only
changed how the existing hardware was allocated among competing processes, and that alone
recovered 98.7% of the lost performance. If the original slowdown had genuinely been caused by too
little RAM, a scheduling-only fix should not have worked, so the fact that it did backs up the
diagnosis from Section 3.1. The sharp difference between `taskpolicy` (5.73 times faster) and
`nice` (no measurable effect) adds something more specific: on Apple Silicon, where work lands,
Performance core or Efficiency core, is decided by QoS class, not by the legacy Unix priority value
that `nice` adjusts. A mitigation built around how this particular architecture actually schedules
work succeeded where a generic, architecture-naive one failed outright.

Two things limit how far these results should be taken. The explanation for why each dispatch
becomes less productive under heavy contention, more cache state evicted by a larger pool of
competing processes during each wait, is inferred from the dispatch-count and power-draw pattern
rather than measured directly with hardware cache-miss counters. That was a deliberate choice, not
an oversight: Apple does not publicly document a full hardware performance-counter event list for
Apple Silicon the way Intel and Linux's `perf` do, so attempting direct cache-miss measurement
risked eating a disproportionate share of the one-month project window for an inconclusive result.
Given that the dispatch-count and power-draw evidence already converged cleanly across load
levels, the priority was breadth (seven load levels, three mechanism captures, three mitigation
conditions) rather than instrumenting every intermediate inference as deeply as possible. On top
of that, every result here comes from a single machine, one Apple M1 system, running synthetic
microbenchmarks rather than real applications or browser tabs, so the specific numbers (a ~1.43x
excess factor, a 5.73x mitigation speedup) are unlikely to carry over exactly to other chips,
operating systems, or real workloads. What should generalize is the broader principle: diagnosing
the actual scheduling mechanism before reaching for a fix beats assuming a generic cause, even if
the exact numbers do not travel.

## 5. Conclusion

This project set out to test a belief almost everyone holds but rarely checks: that a computer
slowing down under heavy multitasking means it needs more RAM. The evidence says otherwise.
CPU-bound work slowed by nearly six times under escalating background load while I/O-bound work
barely moved, and once load passed the machine's core count, the slowdown settled into a steady
~1.43x tax beyond what simple CPU-time-sharing would predict, the signature of a scheduling and
cache problem rather than a memory one. Most convincingly, a fix that added no memory and no cores
at all, just a smarter scheduling policy for background processes, recovered 98.7% of the lost
performance, while the generic textbook fix did nothing. The cause was never insufficient RAM; it
was how the operating system chose to place competing work on a chip with two different kinds of
cores. More broadly, this project shows that figuring out the actual architectural mechanism
behind a performance problem, instead of reaching for a familiar but untested explanation, is what
makes a real fix possible in the first place. Future work could extend this diagnose-then-intervene
approach to other chips and to real application workloads instead of synthetic benchmarks, to see
how far the underlying principle actually travels beyond the one machine studied here.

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

*Note: this project is original empirical research rather than a literature synthesis, so its
references are the primary technical documentation for the system tools used in the methodology
(Section 2) rather than an academic literature review. No academic sources were consulted or
relied upon for the project's core claims, which rest entirely on the experiments described in
Sections 2-3 and are independently verifiable through the repository linked in Section 6.*
