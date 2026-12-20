# Standalone calculations

Run from the checkout root after installing `python -m pip install -e ".[science]"`.
The NumPy deformation example also runs with the base install. The build writes
a POSCAR and JSON companion to the current directory. On a repeat, use an empty
directory and pass the script's full path. The Cu optimization also writes a
fixed filename. To save and reopen the search, use
[lesson 01](../README.md#01--build-your-first-interface) with the project extra.

| Goal | Command | What to inspect |
| --- | --- | --- |
| Build from two ASE bulks without saving a search | `python examples/standalone/build_without_project.py` | The chosen occurrence, `first-interface.vasp` and `first-interface.vasp.json` |
| Inspect a small (110) search | `python examples/standalone/reduced_index_search.py` | Compare the printed maps, atom counts and mismatch for Pareto matches |
| Optimize Cu and generate surfaces with demonstration ASE EMT | `python examples/standalone/optimize_copper.py` | The convergence result, cell lengths and `optimized-cu.extxyz` |
| Follow rotations and strain through the cell maps using NumPy alone | `python examples/standalone/deformation_accounting.py` | The composed deformation and the ASE row-cell calculation |

[Frames, gauges and deformation accounting](../../docs/understand/coherent-matching.md)
explains how the rotations and strains relate to the cell vectors.
