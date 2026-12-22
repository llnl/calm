# Which Cu/Ni match should I keep when I allow more orientations?

Build a specific Cu(100)/Ni(110) model from two tied matches. For a
broader comparison, run [lesson 04](in_memory/04_compare_orientations.py)
on its own. Which planes give the lowest lattice distance within 30 atoms
when you can choose among 189 matches?

## Install once

Use Python 3.11 or 3.12 in an activated environment. If the matching wheel
is installed, keep it. Otherwise, from `examples/` run `python -m pip install ..`.
See [installation](../sphinx-manual/source/install.rst).

## Follow the calculation

Open a terminal **in the folder containing the scripts**. Each guide starts
with commands for that folder. The lessons and recipes write to `outputs/`
beside their scripts. Set parameters in the scripts, then run them
without arguments. The research tools retain their command-line controls
and shared study in `examples/work/`.

1. [In memory](in_memory/README.md) · Run 01–04 in order to inspect the
   cuts, choose the maps, measure both contacts and compare nine ordered
   pairs. Each script also runs independently.
2. [With a project](with_project/README.md) · Run 01–04 to save, reopen,
   extend and compare. Optional steps 05–07 use ASE EMT to refine, relax
   and calculate adhesion for the same frozen occurrence.
3. [Recipes](recipes/README.md) · Explore alternative materials, a strain
   partition scan, slab closure, bulk optimization and evidence checks.
4. [Research](research/README.md) · Run 01 to search nine LiF/Li₂O pairs.
   Continue to 02 for refinement and relaxation. Four optional tools read
   the saved study. New calculations require GRACE model access.

The [Sphinx tutorial](../sphinx-manual/source/cu-ni.rst) includes both
sequences and the project helper.
