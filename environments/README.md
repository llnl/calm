# CALM source environment

Use Python 3.11–3.12 on macOS arm64 or Linux x86-64. The standard
installation and the Conda source environment require `spglib==2.8.0`.
Both provide NumPy, SciPy, ASE, spglib, SQLAlchemy, pandas and Matplotlib.
Creating a snapshot project is optional.

The environment file supplies dependencies from conda-forge but does not
install CALM. The separate [package build recipe](../conda-recipe/README.md)
builds an installable CALM package. No public Conda artifact for this
candidate is available yet. The version ranges in `pyproject.toml` and
`calm.yml` are not lock files.

## Install from source with pip

From the checkout root in an activated Python environment, run:

```bash
python -m pip install -e .
python environments/validate_environment.py --profile base
```

## Create the Conda source environment

```bash
conda env create -f environments/calm.yml
conda activate calm
python -m pip install -e . --no-deps
python environments/validate_environment.py --profile science
```

Conda already supplies the runtime dependencies, so pip need not install
them again. The `base` and `science` validation profiles both check the
standard runtime.

## Build the manual

Use Python 3.12 and the [manual instructions](../sphinx-manual/README.md)
for pinned dependencies, system fonts, TeX, redirects and download checks.
The strict HTML build starts with the following command.

```bash
python -m sphinx -j 1 -n -W --keep-going -b html sphinx-manual/source build/sphinx
```

## Calculator providers

Use one primary provider per environment. To keep ML frameworks isolated,
create a fresh copy of the same environment under a different name and
install the desired extra. For example, to use GRACE, run

```bash
conda env create -n calm-grace -f environments/calm.yml
conda activate calm-grace
python -m pip install -e ".[grace]"
python environments/validate_environment.py --provider grace
```

For CHGNet or MACE substitute `chgnet` or `mace` for `grace` in the name,
extra and validation command. Each provider still needs an appropriate model.

The `ase` provider uses `calm.yml`. The `lammps` provider also starts
from `calm.yml`, but it additionally requires an external LAMMPS runtime
and compatible potential files. Environment validation can confirm the CALM and
ASE adapter boundary; it cannot validate an external executable, shared
library, model file, accelerator driver, or scientific parameterization.

## Accelerator-specific provider stacks

CALM does not maintain a generic GPU recipe for host providers; the ROCm
worker recipes under `workers/` are separate and are described in the next
section. CUDA, ROCm, Apple MPS, TensorFlow,
and PyTorch accelerator installation must follow the selected provider's
upstream instructions. Supply the standard CALM dependencies in a dedicated
environment, then install the provider stack there. Once both sets of
dependencies are present, install CALM without resolving them again:

```bash
python -m pip install -e . --no-deps
python environments/validate_environment.py --provider <family>
```

## Frameworks without registered CALM providers

M3GNet, MatGL, SevenNet, NequIP/Allegro, MatterSim, and Orb are not registered
`Potential.family` values in the current CALM contract, so CALM does not
maintain source environment recipes for them as host environments: none has a
`calm-<framework>.yml` recipe and none is installable through a packaging
extra.

MatGL, SevenNet, NequIP/Allegro, MatterSim and Orb run as isolated workers
instead, as do CHGNet, MACE, GRACE, UMA, PET and Nequix. M3GNet has no worker
recipe. A worker recipe under `workers/` pins one framework's native stack in
its own prefix, reached through `Potential.isolated`, and grants no host
provider: an independently managed framework environment does not create a CALM
provider or broaden CALM's qualification claims.

The end of a worker recipe's file name gives its platform: `-osx-arm64` for
macOS arm64, `-linux-x86_64` for a CPU build on Linux x86-64, and
`-linux-x86_64-rocm` for a ROCm build of PyTorch, which serves an AMD GPU
through the `cuda` device. A recipe for one platform makes no claim about
another. [ML potential workers](../sphinx-manual/source/workers.rst) lists the
recipe for each family and platform, the commands to create and check a worker,
and the recorded runs.

## Reference numerical environment for macOS qualification

Record the NumPy wheel tag and BLAS configuration with the qualification
report. Wheels with the same NumPy version can use different numerical
libraries. The macOS arm64 comparison at commit d794c03 used OpenBLAS
wheels as the reference for the existing search, contact geometry, and SVG
assertions. Accelerate produced a different winning in-plane match in a
near tie. The reference build keeps those assertions reproducible and
qualification of the alternative backend remains separate.

For a disposable macOS arm64 Python 3.11 or 3.12 qualification environment,
install the normal test, docs, and build requirements first. Set
`CALM_NUMPY_OVERLAY` to an empty directory outside the checkout. The
following selects the older macOS wheel tag to obtain the OpenBLAS wheel
without changing the resolved NumPy version. Check the actual backend
printed by the last command before relying on the result.

```bash
calm_numpy_version="$(python -c 'import numpy; print(numpy.__version__)')"
python -m pip install --only-binary=:all: --no-deps \
  --platform macosx_13_0_arm64 --target "$CALM_NUMPY_OVERLAY" \
  "numpy==$calm_numpy_version"
export PYTHONPATH="$CALM_NUMPY_OVERLAY"
python -c 'import numpy; numpy.show_config()'
python engineering/qualification/qualify.py --current-cell
```

The qualification report captures the imported NumPy version, wheel tags
when available, and build metadata for BLAS and LAPACK. For packages that
report generic library names, retain the environment manager's BLAS package
selection alongside the report. Keep failures from other supported
environments in the evidence. Existing projects, fixtures, and stored
energy values do not need to change for this procedure.

## Validation boundary

Run one explicit validation profile after installation:

```bash
python environments/validate_environment.py --profile base
python environments/validate_environment.py --profile science
python environments/validate_environment.py --provider chgnet
python environments/validate_environment.py --provider grace
python environments/validate_environment.py --provider mace
python environments/validate_environment.py --provider ase
python environments/validate_environment.py --provider lammps
```

The validator checks the selected dependency layer, import availability, CALM
version identity, registered-provider availability, and a disposable project
create/reopen smoke test. It does not run model inference or certify scientific
adequacy.

Repository maintainers can verify the environment and ownership contract without
solving the environments:

```bash
python engineering/qualification/check_source_environments.py --show-current
```

See [calculator provider support](../sphinx-manual/source/calculators.rst)
for the distinction between registration, environment availability,
qualification evidence, and scientific responsibility.
