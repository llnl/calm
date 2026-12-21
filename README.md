# CALM

CALM searches coherent solid–solid interfaces from explicit bulk structures
and surface terminations. Standalone operations cover bulk optimization,
surface generation, candidate search, periodic bicrystal construction, strain
partitioning, registry refinement, relaxation, and reference-based energetics.
Snapshot projects are optional.

Both routes use bundled LiF/Li₂O structures and run without a calculator.
Run the commands from the checkout root.

**Build and export one geometry**

```bash
python -m pip install -e ".[science]"
python examples/in_memory/build_without_project.py --work-dir examples/work/geometry
```

Choose the contact faces, search within explicit bounds, build a candidate and
export `first-interface.vasp` with its JSON companion under `examples/work/geometry/`.
Choose a fresh `--work-dir` to repeat the run.

**Save and reopen a study**

```bash
python -m pip install -e ".[science,project]"
python examples/with_project/01_first_interface.py \
  --work-dir examples/work/first-interface
```

Save the search and build by name in `first-interface.calm/` under the work
directory. Find the VASP export and its companion under `outputs/`.
Follow the [numbered examples](examples/README.md) to reopen, compare and
select an exact occurrence, then refine a model and calculate adhesion.
See [installation](sphinx-manual/source/install.rst) for Conda setup and
[optional snapshot workflows](sphinx-manual/source/projects.rst) for saved studies.

## Documentation

The [Sphinx manual](sphinx-manual/README.md) is the sole documentation
source. Use its instructions to build, preview, and check documentation
changes.

## Install optional components

The base package requires NumPy. Install `.[science]` for ASE-based geometry
workflows and add `.[project]` when snapshots and saved queries are
needed. Optional dataframe and plotting helpers are `.[dataframe]` and
`.[plot]`/`.[viz]`; registered calculator provider extras are `.[grace]`,
`.[mace]`, and `.[chgnet]`. LAMMPS uses an external runtime and potential files.
Developer/testing tools and the strict documentation toolchain are `.[dev]`
and `.[docs]`. Registered calculator families include ASE, CHGNet, GRACE, MACE,
and LAMMPS; provider packages are optional and LAMMPS additionally needs its
external runtime and parameter files.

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
CALM is released under the MIT license.

The `science` extra requires `spglib==2.8.0`. Projects saved
with a different spglib version may fail to reopen. CALM does not migrate them.

## Unreleased

[Moving from 1.0 to 2.0](sphinx-manual/source/migration.rst) describes the
standalone scientific API, optional snapshot projects and the change from
boundary vacuum to a second periodic contact. Preserve 1.0 projects with
their original environment. New projects require the `project` extra.

The [minimum-based tie-break](sphinx-manual/source/ranking.rst#choosing-a-representative)
can change the selected supercell maps, contact geometry and shortlist.
Recover the recorded occurrence from a compatible snapshot when the
exact choice matters.
