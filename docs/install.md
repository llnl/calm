# Install CALM

<p class="calm-lede">
Install CALM from a tagged source checkout in a Python 3.10–3.12 environment, choose only the dependency layer required by your workflow, and validate that exact environment before beginning a study.
</p>

<div class="calm-page-facts" markdown>
- **Supported Python:** 3.10, 3.11, or 3.12
- **Current distribution:** source checkout
- **Recommended first environment:** baseline science
- **Calculator providers:** installed and validated separately
</div>

## Choose an environment

CALM separates installation into three layers.

| Layer | Use it for | Included capabilities |
| --- | --- | --- |
| **Base** | Import the API and use dependency-light numerical operations | NumPy |
| **Science extra** | Construct atomistic structures, surfaces, searches, and interfaces | Base plus SciPy, ASE, and spglib |
| **Project extra** | Optional named snapshots and saved queries | SQLAlchemy |
| **Calculator provider** | Calculate energies, optimize, and relax | Science plus one registered provider stack and any external runtime or model files it needs |

For atomistic interface construction, start with the **science** environment. The base install alone supports dependency-light objects and numerical operations, but not ASE structure construction.

## Install from a source checkout

Obtain a tagged CALM source checkout and run the commands from its repository root.

### NumPy-only base install

```bash
python -m pip install -e .
python environments/validate_environment.py --profile base
```

This installs the required numerical dependency only. ASE-backed atomistic
structures and interface construction require the `science` extra or Conda
science environment.

### Recommended: baseline science environment

The maintained Conda recipe installs the compiled scientific stack from `conda-forge`:

```bash
conda env create -f environments/calm-science.yml
conda activate calm-science
python -m pip install -e . --no-deps
```

Validate the environment:

```bash
python environments/validate_environment.py --profile science
```

This is the supported environment for the calculator-free tutorials and ASE baseline provider. Add the optional `project` extra to use snapshots and saved queries.

### Alternative: install the science extra with pip

In an existing compatible Python environment:

```bash
python -m pip install -e ".[science]"
python environments/validate_environment.py --profile science
```

This route asks pip to resolve SciPy, ASE, and spglib. The maintained Conda science recipe is generally more predictable when compiled dependencies must be solved together.

### Optional snapshot persistence

The project extra is optional and is not installed by the science recipes. Add it only if you need snapshot persistence or saved queries:

```bash
python -m pip install -e ".[science,project]"
```

Legacy project databases are unsupported. Opening one with the current API rejects it without migration or modification. Preserve the original, create a new snapshot project, and rerun supported workflows from retained scientific inputs.

## Validate the environment

The environment validator checks:

- the supported Python range;
- required package and import availability;
- CALM version identity;
- whether `calm` is imported from the active checkout;
- provider registration and dependency visibility when requested; and
- standalone imports, plus a disposable project create/reopen smoke test only when the project extra is installed.

It does **not** run model inference or certify that a calculator is scientifically suitable.

A successful science validation should be followed by a direct import check:

```bash
python -c "import calm, ase, scipy, spglib; print(calm.__version__)"
```

When multiple CALM checkouts or environments exist, inspect the imported path:

```bash
python -c "import calm; print(calm.__file__)"
```

The path should point into the checkout you intended to install.

## Run the first workflow

Keep tutorial projects and generated outputs under `examples/work/`:

```bash
python examples/01_first_interface.py \
  --work-dir examples/work/first-interface
```

Then inspect the run summary:

```bash
python -m json.tool \
  examples/work/first-interface/outputs/run-summary.json
```

The first tutorial requires no calculator. It produces a constructed,
unrelaxed interface snapshot and an exported ASE structure. See [Build your
first interface](learn/first-interface.md) for interpretation.

## Add a calculator provider

For separate Conda workers, tested checkpoints and CPU or MPS benchmarks, see [ML potentials on Apple Silicon](reference/mlip-workers.md).

Use one primary provider stack per environment. Provider registration, dependency availability, technical compatibility, and scientific suitability are separate questions.

### ASE baseline calculators

The `ase` family is available in the science environment. Validate that provider boundary explicitly:

```bash
python environments/validate_environment.py --provider ase
```

The calculator-backed tutorial uses ASE EMT with package-owned Cu and Ni structures:

```bash
python examples/03_refine_relax_evaluate.py \
  --work-dir examples/work/refine-relax-evaluate
```

EMT demonstrates the CALM workflow and reference bookkeeping. It is not a general interface potential.

### Maintained ML-provider environments

CALM maintains separate source-checkout recipes for the three pip-managed ML provider families:

| Family | Environment recipe | Validation command |
| --- | --- | --- |
| `chgnet` | `environments/calm-chgnet.yml` | `python environments/validate_environment.py --provider chgnet` |
| `grace` | `environments/calm-grace.yml` | `python environments/validate_environment.py --provider grace` |
| `mace` | `environments/calm-mace.yml` | `python environments/validate_environment.py --provider mace` |

For example:

```bash
conda env create -f environments/calm-grace.yml
conda activate calm-grace
python -m pip install -e . --no-deps
python environments/validate_environment.py --provider grace
```

The recipe installs a provider package; it does not select a scientifically appropriate model or prove accuracy for a material system.

### LAMMPS

The `lammps` provider begins with the science environment and additionally requires a compatible external LAMMPS executable or library plus the required potential files. Validate the CALM adapter boundary with:

```bash
python environments/validate_environment.py --provider lammps
```

That command cannot verify external executables, shared libraries, licensed files, parameter files, accelerator drivers, or scientific parameterization.

### Accelerator-specific stacks

CALM does not publish one universal GPU environment. CUDA, ROCm, Apple MPS, TensorFlow, PyTorch, and provider-specific accelerator requirements must follow the selected provider’s upstream instructions.

After installing that stack in a dedicated environment, install the checkout without resolving dependencies again:

```bash
python -m pip install -e . --no-deps
python environments/validate_environment.py --provider <family>
```

## Installation boundaries

Developer, test, dataframe, plotting, provider, and documentation packages are
separate extras; none are base requirements. `pandas` supports dataframe
conversions (`dataframe`), `matplotlib` supports plotting (`plot`/`viz`), and
`grace`, `mace`, and `chgnet` extras install their registered provider packages.
Tests and documentation tools are in `dev` and `docs`, respectively.

The current documented user distribution is a tagged source checkout. A package-registry command such as `pip install calm` is not yet a supported installation instruction.

Installation establishes only that the software and selected dependencies are available. It does not establish that:

- a model covers the required elements or configurations;
- stress is reliable enough for variable-cell work;
- surface, strained-cell, or short-contact environments are in domain;
- energy references are mutually compatible; or
- a result is scientifically converged or validated.

Use [Calculator support](reference/calculator-support.md) before beginning a calculator-backed study.

## Troubleshooting

### Python version is rejected

Create an environment using Python 3.10, 3.11, or 3.12. CALM currently declares `>=3.10,<3.13`.

### `ase` or `spglib` is missing

The core package is installed, but scientific atomistic dependencies are not. Activate the science environment or install the `science` extra.

### spglib warns about `OLD_ERROR_HANDLING`

If spglib reports `Set OLD_ERROR_HANDLING to false and catch the errors directly`,
set `SPGLIB_OLD_ERROR_HANDLING=False` in the environment before starting Python.
For example, from a CALM checkout on macOS or Linux:

```bash
SPGLIB_OLD_ERROR_HANDLING=False python -m pytest
```

This selects spglib's exception-based mode on versions that still default to
legacy handling (including 2.7 and 2.8.0). spglib 2.6 does not use this setting.
CALM handles both failure signals and does not change your environment or
warning filters.

### `calm` imports from the wrong checkout

Activate the intended environment and reinstall from the correct repository root:

```bash
python -m pip install -e . --no-deps
python -c "import calm; print(calm.__file__)"
```

### A provider is registered but unavailable

Install the provider-specific environment or dependency extra, then run the corresponding `--provider` validation. Registration alone does not install the upstream package.

### Validation passes but a calculation fails

The remaining issue may be model configuration, element coverage, device selection, external files, structure compatibility, memory, or scientific suitability. Continue with [Calculation and data troubleshooting](reference/troubleshooting-calculations.md).

## Related documentation

- [Build your first interface](learn/first-interface.md)
- [Calculator support](reference/calculator-support.md)
- [Supported scientific scope](reference/supported-scope.md)
- [Materials](use/materials.md)
- [Relax and evaluate](use/relax-evaluate.md)
