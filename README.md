# CALM

CALM searches coherent solid–solid interfaces from explicit bulk structures
and surface terminations. Standalone operations cover bulk optimization,
surface generation, candidate search, periodic bicrystal construction, strain
partitioning, registry refinement, relaxation, and reference-based energetics.
Snapshot projects, campaigns, and datasets are optional.

```bash
conda env create -f environments/calm-science.yml
conda activate calm-science
python -m pip install -e . --no-deps
python environments/validate_environment.py --profile science
python examples/tutorials/first_interface.py \
  --work-dir examples/work/first-interface --reset
```

The first tutorial uses package-owned LiF/Li₂O structures and no calculator.
It saves a named snapshot and exports the constructed interface.
Continue with the [three executable tutorials](docs/learn/first-interface.md),
then [optional snapshot and dataset workflows](docs/use/projects.md).

## Install optional components

The base package requires NumPy. Install `.[science]` for ASE-based geometry
workflows and add `.[project]` when snapshots, campaigns, and datasets are
needed. Optional dataframe and plotting helpers are `.[dataframe]` and
`.[plot]`/`.[viz]`; registered calculator provider extras are `.[grace]`,
`.[mace]`, and `.[chgnet]`. LAMMPS uses an external runtime and potential files.
Developer/testing tools and the strict documentation toolchain are `.[dev]`
and `.[docs]`. Registered calculator families include ASE, CHGNet, GRACE, MACE,
and LAMMPS; provider packages are optional and LAMMPS additionally needs its
external runtime and parameter files.

## Find documentation

- Learn: [first interface](docs/learn/first-interface.md), [compare candidates](docs/learn/compare-candidates.md), [refine, relax, evaluate](docs/learn/refine-relax-evaluate.md).
- Use: [materials](docs/use/materials.md), [surfaces](docs/use/surfaces.md), [searches](docs/use/searches.md), [build/refine](docs/use/build-refine.md), [relax/evaluate](docs/use/relax-evaluate.md), [projects](docs/use/projects.md), [datasets/campaigns](docs/use/datasets-campaigns.md).
- Understand: [coherent matching](docs/understand/coherent-matching.md), [strain/registry](docs/understand/strain-registry.md), [energetics](docs/understand/energetics.md).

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
