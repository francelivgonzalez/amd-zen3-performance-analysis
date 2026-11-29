# Franceli Gonzalez | AMD Architecture and Data Analysis

**Course:** CS3339, Fall 2026  
**Project:** Performance Edge Cases in AMD Zen Architecture  
**System:** AMD EPYC 7V13 (Zen 3) on `brooks.cs.txstate.edu`  
**Branches:** `feature/architecture-analysis` for initial work, `feature/brooks-measured-results` for cache and memory, and `feature/brooks-multicore-results` for my backup multicore sweep  
**Main folders:** `docs/architecture/`, `docs/methodology/`, `analysis/`, `data/raw/`, `data/processed/`, `results/figures/`, and `results/tables/`

## My role

I verified the Brooks hardware, ran the cache-capacity and memory-access experiments, and prepared the timing data and figures. I also ran a backup multicore experiment so the team would have measured results available while Quintin finished his part. In the report, I want to explain where performance changed and what evidence supports each interpretation.

## 1. Hardware and test environment

- [x] Confirmed that the benchmarks ran on Brooks using an AMD EPYC 7V13 processor.
- [x] Used `lscpu` and Linux’s cache information to check CPU placement and cache sharing.
- [x] Verified that CPU 0 has 32 KiB of L1 data cache and 512 KiB of L2. CPUs 0 through 7 share a 32 MiB L3 cache on socket 0, NUMA node 0.
- [x] Pinned the cache and memory tests to CPU 0. For my backup multicore sweep, I used CPU sets `0`, `0-1`, `0-3`, and `0-7`.
- [ ] Check that my methodology notes record the test date, kernel, compiler version, compile commands, and CPU affinity settings.
- [ ] Distinguish what I verified directly on Brooks from architectural background I learned from references. Note that Brooks is shared and that background activity can affect timings.

## 2. Measurements and data format

- [x] Saved the original run logs under `data/raw/` and put the processed cache and memory timings in `data/processed/brooks_timings.csv`.
- [x] Used nanoseconds for elapsed time and bytes for working-set size. Ran one warm-up and ten measured trials per configuration.
- [x] Verified that the measured cache and memory work reached `main`.
- [ ] Document the counter measurement scope if I add `perf` results later, including whether the counts cover the whole process or only the timed work.

The team’s shared CSV uses these columns:

```text
experiment,run_id,size_bytes,access_pattern,threads,operations,elapsed_ns,cycles,instructions,cache_references,cache_misses
