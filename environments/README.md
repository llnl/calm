# CALM source environment

Use one Conda specification for all source checkouts. It installs the
scientific dependencies from conda-forge and the MkDocs tools from the
Python `docs` extra via pip. The version ranges in `pyproject.toml` and
`calm.yml` are not lock files. The separate [package build
recipe](../conda-recipe/README.md) builds the base package, which requires NumPy only.

## Base package only

A plain Python environment is sufficient for importing the standalone API and
using dependency-light scientific operations:

```bash
python -m pip install -e .
python environments/validate_environment.py --profile base
```

The base package does not install ASE, SciPy, spglib, plotting tools, notebooks,
documentation tools, SQLAlchemy, or calculator runtimes. Install
`python -m pip install -e ".[project]"` for optional snapshot persistence,
campaigns, and datasets. Install `.[science]` for atomistic geometry operations.

## Create the CALM environment

The shared environment supports geometry, crystallography, matching,
ASE calculators and the manual.

```bash
conda env create -f environments/calm.yml
conda activate calm
python -m pip install -e . --no-deps
python environments/validate_environment.py --profile science
```

To save projects or run the numbered lessons, install the optional
`calm[project]` dependencies with
`python -m pip install -e ".[project]"`.

## Build the manual

From the checkout root, use the same interpreter as the science examples.

```bash
python -m mkdocs build --strict
python -m mkdocs serve
```

For an existing environment without the documentation tools, install
`python -m pip install -e ".[docs,science]"` to enable build-time scientific
examples. For test and notebook tools use
`python -m pip install -e ".[dev]"`.

CALM uses `mkdocs>=1.6,<2`. New environments created from `calm.yml` and
the CI documentation jobs disable the Material and ProperDocs migration
notices. Strict builds still fail on documentation warnings.

In an existing environment, use the same settings for a single build.

```bash
NO_MKDOCS_2_WARNING=1 DISABLE_MKDOCS_2_WARNING=true python -m mkdocs build --strict
```

### Verify generated content

MkDocs still handles builds and live preview. To inspect the Markdown before
rendering, run the same tutorial extractor and API generator independently.
Choose a new destination outside `docs/` for each run.

```bash
work=$(mktemp -d)
python -m engineering.documentation.prepare "$work/manual"
```

Open `$work/manual/learn/first-interface.md` to see the Python excerpts.
Preparation reads the numbered scripts without executing them, regenerates
`reference/api/` from CALM and its public contract, and copies the site assets.
It leaves the source pages and checked-in API snapshots untouched.

Run the offline documentation tests and build the manual from the checkout root.

```bash
python -m pytest -q tests/repository/test_documentation_*.py
python -m mkdocs build --strict
```

For a separate browser regression check, run the following against that build.
It requires Chrome or Chromium and access to the manual's MathJax CDN. The
check uses a temporary profile and serves a copy of the site on loopback.
It compares code, API descriptions and anchors with the prepared Markdown,
checks typeset equations and exercises the interactive SVG controls.

```bash
python -m engineering.documentation.check_browser site
```

The default executable is `google-chrome`. On macOS, append
`--chrome "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"`.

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

CALM does not maintain a generic GPU recipe. CUDA, ROCm, Apple MPS, TensorFlow,
and PyTorch accelerator installation must follow the selected provider's
upstream instructions. Install that provider stack in a dedicated environment,
then install CALM without asking pip to resolve it again:

```bash
python -m pip install -e . --no-deps
python environments/validate_environment.py --provider <family>
```

## Frameworks without registered CALM providers

M3GNet, MatGL, SevenNet, NequIP/Allegro, MatterSim, and Orb are not registered
`Potential.family` values in the current CALM contract. CALM therefore does not
maintain source environment recipes for them. An independently managed
framework environment does not create a CALM provider or broaden CALM's
qualification claims.

## Reference numerical environment for macOS qualification

Record the NumPy wheel tag and BLAS configuration with the qualification
report. Wheels with the same NumPy version can use different numerical
libraries. The macOS arm64 comparison at commit d794c03 used OpenBLAS
wheels as the reference for the existing search, contact geometry, and SVG
assertions. Accelerate produced a different winning in-plane match in a
near tie. The reference build keeps those assertions reproducible and
qualification of the alternative backend remains separate.

For a disposable macOS arm64 Python 3.10 or 3.11 qualification environment,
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

See [calculator provider support](../docs/reference/calculator-support.md)
for the distinction between registration, environment availability,
qualification evidence, and scientific responsibility.
