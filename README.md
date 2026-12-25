# CALM

**This branch contains unreleased CALM 2.0 development.** For the stable
version, use the [v1.0.0 tag on GitHub](https://github.com/llnl/calm/tree/v1.0.0).
Read the [migration guide](sphinx-manual/source/migration.rst) before moving
a 1.0 study to 2.0.

CALM searches coherent solid–solid interfaces from explicit bulk structures
and surface terminations. Standalone operations cover bulk optimization,
surface generation, candidate search, periodic bicrystal construction, strain
partitioning, registry refinement, relaxation, and reference-based energetics.
Snapshot projects are optional.

## Choose and follow a Cu/Ni interface

Install once from the checkout root with Python 3.11 or 3.12 in an
activated environment. Skip installation if the matching wheel is installed.

```bash
python -m pip install .
```

From the checkout root, enter the first script folder.

```bash
cd examples/in_memory
python 01_choose_surfaces.py
python 02_choose_a_match.py
python 03_build_and_export.py
python 04_compare_orientations.py
```

Choose the signed diagonal correspondence among two tied matches.
Inspect the 28-atom cell in `outputs/selected/POSCAR` from `examples/in_memory/`.
Lesson 04 compares 189 matches under a 30-atom budget. Inspect
`outputs/orientations/all.png` and the tied choices in `front.csv`.
The [project sequence](examples/with_project/README.md) follows the
28-atom model across separate processes, from two saved searches to
four ordered pairs and optional EMT refinement. See [optional snapshot workflows](sphinx-manual/source/projects.rst),
[all examples](examples/README.md) and the [tutorial downloads](sphinx-manual/source/cu-ni.rst).

## Documentation

The [Sphinx manual](sphinx-manual/README.md) is the sole documentation
source. Use its instructions to build, preview, and check documentation
changes.

## Installation and calculator providers

A standard install provides NumPy, SciPy, ASE, spglib, SQLAlchemy, pandas,
and Matplotlib. The same installation supports in-memory calculations,
saved projects, tables, and plots. Creating a project is optional.

See [installation](sphinx-manual/source/install.rst) for a local wheel or
a Conda environment for the source checkout. The source environment
file is not a published Conda package.

The `grace`, `mace`, and `chgnet` extras remain available for their
respective calculator providers. ASE provides EMT in the standard install.
LAMMPS also requires an external runtime and parameter files. The `dev`
extra adds development, test, and documentation tooling.

Other machine-learned potentials (MACE, CHGNet, SevenNet, NequIP and Allegro,
GRACE, UMA, MatterSim, Orb, MatGL, PET and Nequix) run as workers: separate
Python processes, each in the Conda environment of its own model family, so
their dependencies stay out of the CALM environment. `calm.Potential.isolated`
starts one. [ML potential workers](sphinx-manual/source/workers.rst) names
the families and the checkpoints that passed the worker checks, on macOS
arm64 and on Linux x86-64 with CPU and AMD GPUs. The recipes are in
[`environments/workers`](environments/workers).

## Find documentation

- Getting started with [first interface](sphinx-manual/source/first-interface.rst), [compare candidates](sphinx-manual/source/compare.rst), [refine, relax, evaluate](sphinx-manual/source/adhesion.rst).
- User guide for [materials](sphinx-manual/source/materials.rst), [surfaces](sphinx-manual/source/surfaces.rst), [searches](sphinx-manual/source/matching.rst), [build/refine](sphinx-manual/source/building.rst), [relax/evaluate](sphinx-manual/source/energies.rst), [projects](sphinx-manual/source/projects.rst).
- [Theory and algorithms](sphinx-manual/source/overview.rst) including [coherent matching](sphinx-manual/source/matching.rst), [strain and registry](sphinx-manual/source/strain.rst), [energetics](sphinx-manual/source/energies.rst) and a [worked LiF/Li₂O derivation](sphinx-manual/source/derivation.rst).

Use ASE structures directly:

```python
import calm

material = calm.Material.from_ase(calm.tutorial_structure("lif"))
surfaces = calm.generate_surfaces(material, miller=(1, 0, 0), layers=4)
surface = surfaces.one(termination_top="LiF", termination_shift=0)
```

CALM constructs a periodic bicrystal with two specified contact separations
and no external vacuum. Isolated reference slabs use vacuum separately. Raw
total energy, interface excess energy, work of separation, and work of adhesion
are different quantities with distinct reference states and normalization.
They require a suitable identified calculator and compatible converged
structures; availability or convergence is not scientific validation.

Legacy project databases are unsupported. CALM rejects incompatible databases
without migrating or modifying them. Create a new snapshot project and rerun
from retained scientific inputs.

See [installation](sphinx-manual/source/install.rst), [the user guide](sphinx-manual/source/index.rst), and the
[generated API reference](sphinx-manual/source/api.rst). The source checkout
targets Python 3.11–3.12 on macOS arm64 and Linux x86-64.
CALM is licensed under the MIT license.

CALM requires `spglib==2.8.0`. Projects saved
with a different spglib version may fail to reopen. CALM does not migrate them.

## Unreleased

The default installation includes dependencies for interface construction,
saved projects, pandas tables, and Matplotlib plots. Development tools and
machine-learning calculator providers remain separate.

[Moving from 1.0 to 2.0](sphinx-manual/source/migration.rst) describes the
standalone scientific API, optional snapshot projects and the change from
boundary vacuum to a second periodic contact. Preserve 1.0 projects with
their original environment.

The [minimum-based tie-break](sphinx-manual/source/ranking.rst#choosing-a-representative)
can change the selected supercell maps, contact geometry and shortlist.
Recover the recorded occurrence from a compatible snapshot when the
exact choice matters.
