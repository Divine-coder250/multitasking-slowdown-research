# Beyond RAM: Isolating and Mitigating the Real Cause of Multitasking Slowdown on Modern Computers

Code, raw data, and reproduction instructions for the Student Research Challenge paper by
Divine ITANGAMAHORO (Student ID: 81808).

## What this is

An empirical test of whether "too many apps/tabs open" slowdown is caused by insufficient RAM,
or by CPU scheduling/cache effects instead - and whether a targeted fix can address the real
cause. Full writeup is in the submitted paper; this repository holds everything needed to
reproduce the experiments.

## Repository layout

- `src/` - the three C programs used in every experiment (compiled with `clang -O2`)
  - `cpu_bench.c` - cache-sensitive CPU-bound benchmark (pointer-chasing traversal)
  - `io_bench.c` - I/O-bound benchmark (write/fsync/read cycles)
  - `loadgen.c` - background "noisy neighbor" process simulating an open app/tab
- `scripts/` - experiment drivers
  - `run_experiment.sh` - escalating background-load diagnostic (Section 3.1-3.2 data)
  - `capture_profile.sh` - `dtrace`/`powermetrics` scheduling capture at a given load level
  - `hold_background.sh` / `hold_load.sh` - helper scripts for manual profiling sessions
  - `run_mitigation.sh` - Phase 2 mitigation comparison (baseline / `taskpolicy` / `nice`)
- `results/` - raw output from every run: `diagnostic_results.csv`, `mitigation_results.csv`,
  and the `dtrace_level*.txt` / `powermetrics_level*.txt` scheduling captures at levels 0, 8, 32
- `paper_draft.md` - the full manuscript in Markdown (source for the submitted PDF)

## How to reproduce

Requires macOS with Xcode command line tools (`clang`). Tested on Apple M1, macOS.

```bash
make                                   # builds bin/cpu_bench, bin/io_bench, bin/loadgen
caffeinate -d -i -s bash scripts/run_experiment.sh      # diagnostic phase -> results/diagnostic_results.csv
bash scripts/capture_profile.sh 0                        # repeat for 0, 8, 32
bash scripts/capture_profile.sh 8                         # requires sudo (powermetrics/dtrace)
bash scripts/capture_profile.sh 32
caffeinate -d -i -s bash scripts/run_mitigation.sh 32 5 # mitigation phase -> results/mitigation_results.csv
```

Each script and the rationale behind every design choice (why pointer-chasing, why these load
levels, why `taskpolicy` vs `nice`) is documented in the paper's Methodology section.

## Key results

- CPU-bound latency rose ~5.9x under 32 concurrent background processes; I/O-bound latency
  barely moved (within 13%).
- Once background load exceeded the machine's 8-core count, slowdown beyond a naive CPU-time-
  sharing model stabilized at a consistent ~1.43x excess.
- Demoting background processes with `taskpolicy -c background` recovered 98.7% of lost
  performance (5.73x faster); the classic Unix `nice -n 19` had no measurable effect.

## AI use disclosure

Generative AI (Claude, Anthropic) was used to help write the benchmark/driver code, run and
interpret experiments, and draft the manuscript prose, under the author's direction and review.
See the paper's "Declaration of Generative AI Use" section for the full disclosure.
