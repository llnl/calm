# Standalone calculations

These independent examples skip project storage. Run any one from the
checkout root after the [lesson setup](../README.md). Read the two
structure-writing examples before rerunning them. They write fixed
filenames in the current directory.

| Goal | Command | What to inspect |
| --- | --- | --- |
| Build from two ASE bulks without saving a search | `python examples/standalone/build_without_project.py` | The chosen candidate and `first-interface.vasp` |
| Inspect a small (110) search | `python examples/standalone/reduced_index_search.py` | Compare the printed maps, atom counts and mismatch for Pareto matches |
| Optimize Cu and generate surfaces with demonstration ASE EMT | `python examples/standalone/optimize_copper.py` | The convergence result, cell lengths and `optimized-cu.extxyz` |
| Follow rotations and strain through the cell maps using NumPy alone | `python examples/standalone/deformation_accounting.py` | The composed deformation and the ASE row-cell calculation |

[Frames, gauges and deformation accounting](../../docs/understand/coherent-matching.md)
explains how the rotations and strains relate to the cell vectors.
