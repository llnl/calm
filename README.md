# CALM

CALM searches coherent solid–solid interfaces from explicit bulk structures
and surface terminations. Standalone operations cover bulk optimization,
surface generation, candidate search, periodic bicrystal construction, strain
partitioning, registry refinement, relaxation, and reference-based energetics.
Snapshot projects are optional.

```bash
conda env create -f environments/calm.yml
conda activate calm
python -m pip install -e ".[project]"
python environments/validate_environment.py --profile science
python examples/01_first_interface.py \
  --work-dir examples/work/first-interface
```

The first tutorial uses package-owned LiF/Li₂O structures and no calculator.
It saves a named snapshot and exports the constructed interface.
Follow the [numbered examples](examples/README.md) to compare candidates and calculate adhesion,
then [optional snapshot workflows](docs/use/projects.md).

## Documentation

The published manual uses MkDocs. The repository also contains a
[Sphinx comparison manual](sphinx-manual/README.md) with local build and
verification instructions.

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

- Getting started with [first interface](docs/learn/first-interface.md), [compare candidates](docs/learn/compare-candidates.md), [refine, relax, evaluate](docs/learn/refine-relax-evaluate.md).
- User guide for [materials](docs/use/materials.md), [surfaces](docs/use/surfaces.md), [searches](docs/use/searches.md), [build/refine](docs/use/build-refine.md), [relax/evaluate](docs/use/relax-evaluate.md), [projects](docs/use/projects.md).
- [Theory and algorithms](docs/understand/overview.md) including [coherent matching](docs/understand/coherent-matching.md), [strain and registry](docs/understand/strain-registry.md), [energetics](docs/understand/energetics.md) and a [worked LiF/Li₂O derivation](docs/understand/index.md).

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

See [installation](docs/install.md), [the user guide](docs/index.md), and the
[generated API reference](docs/reference/public-api.md). The source checkout
targets Python 3.10–3.12 and is released under the MIT license.
