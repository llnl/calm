---
name: calm-performance
description: Design and evaluate CALM performance comparisons of enumeration, candidate access and snapshot persistence, including peak memory, scaling and database footprint.
---

# Compare matched workloads

Use repository-relative paths. Identify the before and after revisions,
environment, CPU and thread settings, workload and numerical oracle. Record
dirty changes separately. Choose the smallest representative case before a
larger authorized run.

- For matching use the same ordered surface pair, terminations, bounds,
  retention cap and settings. Separate preparation, enumeration, ranking,
  build and serialization. Check scientific outputs before interpreting speed.
- For storage follow P01 in `design/project-redesign-roadmap.md`. Distinguish
  occurrences from unique recipes and built structures. Vary sharing. Measure
  decoding on a small page separately from full materialization. Do not use
  generated scale data to claim scientific equivalence.
- For an explicitly supplied closed test database, run
  `python engineering/qualification/snapshot_size.py /path/to/study.calm`.
  Compare file bytes, free pages and logical payload bytes by kind. Those
  categories overlap. The tool scans payloads and cannot estimate network
  latency, live memory or universal bytes per candidate.
- Run matched repetitions in fresh processes. Separate first access from
  warm access. Report elapsed time, peak resident memory with platform-specific
  units, sample count, dispersion, absolute changes and regressions. Keep
  profiler overhead separate from timing. Include setup or transfer costs
  when they matter to the user.

Check the applicable commands in `benchmarks/` and existing qualification
matrices before inventing a workload. Heavy sweeps, cluster jobs and optional
provider runs need explicit scope. Report missing evidence instead of
extrapolating a local result to a cluster.
