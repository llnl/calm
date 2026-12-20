# In-memory calculations

The former standalone scripts now live in `in_memory/`. Choose this route for one geometry, an inspection or a file export. Each script runs independently.

## Start

From the checkout root in an activated environment, run

```bash
python -m pip install -e ".[science]"
python examples/in_memory/build_without_project.py --work-dir examples/work/geometry
```

The NumPy deformation example also runs with the base install. The build writes
a POSCAR and JSON companion under `examples/work/geometry/`. For a repeat,
choose a fresh `--work-dir`. The Cu optimization also writes a
fixed filename. To save and reopen the search, use
[lesson 01](../with_project/README.md) with the project extra.

## Choose a script

| Goal | Command | What to inspect |
| --- | --- | --- |
| Build from two ASE bulks without saving a search | `python examples/in_memory/build_without_project.py --work-dir examples/work/geometry` | The chosen occurrence, `first-interface.vasp` and `first-interface.vasp.json` |
| Inspect a small (110) search | `python examples/in_memory/reduced_index_search.py` | Compare the printed maps, atom counts and mismatch for Pareto matches |
| Optimize Cu and generate surfaces with demonstration ASE EMT | `python examples/in_memory/optimize_copper.py` | The convergence result, cell lengths and `optimized-cu.extxyz` |
| Follow rotations and strain through the cell maps using NumPy alone | `python examples/in_memory/deformation_accounting.py` | The composed deformation and the ASE row-cell calculation |

## Method order and interpretation

Choose each bulk and its signed Miller indices, generate surfaces and select
the two faces. Bound the search before choosing a candidate. Check its size
and unstrained mismatch, build at a stated strain partition and inspect both
periodic contacts. A geometric score alone cannot establish stability.
The exported JSON records the occurrence and VASP atom permutation.
`Structures/` contains the LiF and Li₂O POSCAR fixtures used by benchmark
and slab checks. The build script uses CALM's packaged tutorial structures.

[Frames, gauges and deformation accounting](../../docs/understand/coherent-matching.md)
explains how the rotations and strains relate to the cell vectors.
