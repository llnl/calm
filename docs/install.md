# Install CALM

<p class="calm-lede">Use Python 3.10–3.12 and run the commands below from the root of a CALM source checkout, where you can see <code>pyproject.toml</code>.</p>

## With Conda

```bash
conda env create -f environments/calm.yml
conda activate calm
python -m pip install -e ".[project]"
python environments/validate_environment.py --profile science
```

The environment includes NumPy, SciPy, ASE, spglib and the MkDocs tools.
The editable installation picks up changes in your checkout. The `project`
extra adds SQLAlchemy so the tutorials can save and reopen their results.

For geometry alone, use `python -m pip install -e . --no-deps` in the new
Conda environment. You can run the [LiF/Li₂O example](understand/strain-registry.md#follow-an-oxygen-across-the-boundary)
without creating any files.

## With pip

In an existing Python environment, install the extras you need.

| Task | Command |
| --- | --- |
| **Base** — use the NumPy API | `python -m pip install -e .` |
| **Science extra** — build atomistic models | `python -m pip install -e ".[science]"` |
| **Project extra** with science — run the numbered tutorials | `python -m pip install -e ".[science,project]"` |
| Plot candidates or work with data frames | `python -m pip install -e ".[plot,dataframe]"` |
| Build this manual | `python -m pip install -e ".[docs,science]"` |

The documentation build imports scientific API objects to generate the
reference. Install the science extra alongside the documentation tools.

Use the checkout for these commands. `pip install calm` is not yet a supported installation instruction.

## Check the installation

With the science extra, build a geometry and check for `first-interface.vasp`
and its JSON companion under `examples/work/geometry/`.

```bash
python examples/in_memory/build_without_project.py --work-dir examples/work/geometry
```

With the science and project extras, run the [first tutorial](learn/first-interface.md)
in a fresh work directory.

```bash
python examples/with_project/01_first_interface.py --work-dir examples/work/first-interface
```

Look for `outputs/first-interface_0000.vasp` in that directory. The script
builds the structure without a calculator and saves it alongside a CSV table
and a project. To repeat a run, choose a different `--work-dir`.

If imports fail, check which interpreter and checkout Python is using.

```bash
python -c "import sys, calm; print(sys.executable, calm.__file__)"
python environments/validate_environment.py --profile science
```

Missing `ase` or `spglib` usually means the base package was installed alone.
For a missing `sqlalchemy`, add the project extra. If spglib prompts you to
change its error handling, set `SPGLIB_OLD_ERROR_HANDLING=False` before
starting Python to use exceptions on versions that support the setting.

## Add a calculator

The [Cu/Ni tutorial](learn/refine-relax-evaluate.md) uses EMT, included with ASE.

```bash
python environments/validate_environment.py --provider ase
python examples/with_project/03_refine_relax_evaluate.py --work-dir examples/work/refine-relax-evaluate
```

To keep CALM in this environment and run a model in a separate local
worker, see [ML potentials on Apple Silicon](reference/mlip-workers.md)
for tested checkpoints, installation and CPU or MPS checks.

To install a framework directly, use a separate environment for each provider. Reuse
the same file and give the environment a distinct name.

```bash
conda env create -n calm-grace -f environments/calm.yml
conda activate calm-grace
python -m pip install -e ".[grace]"
python environments/validate_environment.py --provider grace
```

| Calculator provider | Install after creating the environment | Check with `python environments/validate_environment.py` |
| --- | --- | --- |
| `ase` | Included in the science dependencies | `--provider ase` |
| `chgnet` | `python -m pip install -e ".[chgnet]"` | `--provider chgnet` |
| `grace` | `python -m pip install -e ".[grace]"` | `--provider grace` |
| `mace` | `python -m pip install -e ".[mace]"` | `--provider mace` |
| `lammps` | External LAMMPS executable or library and potential files | `--provider lammps` |

Validation checks imports and registration. It cannot test a particular
potential, accelerator, external LAMMPS installation or model accuracy.
See [calculator support](reference/calculator-support.md) for those checks.
