# CALM conda recipe

This is CALM's **internal local-source qualification recipe** for stable version
`2.0.1`. It is not a public conda-forge recipe and it is not a release-source
recipe.

## Package policy

The recipe mirrors the default runtime dependencies from `pyproject.toml`:
NumPy, SciPy, ASE, spglib 2.8.0, SQLAlchemy, pandas, and Matplotlib on
Python 3.11 or 3.12. It does not install documentation or calculator
provider environments. The single package supports both in-memory workflows and
saved projects without pip extras.

`meta.yaml` is the sole build authority. It installs with:

```text
python -m pip install . -vv --no-deps --no-build-isolation
```

The removed `build.sh` and `bld.bat` files must not return.

## Static validation

From the repository root:

```bash
python engineering/qualification/check_conda_recipe.py --show-current
```

The checker derives the package version, Python range, build requirements, and
base runtime dependencies from `pyproject.toml`; verifies the MIT expression
and the exact `LICENSE` and `NOTICE` files; and rejects additional or competing
recipe files.

## Qualified local build

A local `source.path` recipe copies the working tree, including uncommitted
changes. Qualification evidence therefore requires an exact clean commit.
Before building:

```bash
git status --short
git rev-parse HEAD
git rev-parse HEAD^{tree}
```

`git status --short` must produce no output. Then build without upload and keep
repository-local output under the ignored `build/` tree:

```bash
rm -rf build/qualification/conda-channel
conda build conda-recipe \
  --no-anaconda-upload \
  --output-folder "$PWD/build/qualification/conda-channel"
```

Conda-build automatically executes `conda-recipe/run_test.py` in a fresh test
environment after the build. The test verifies package version, standalone
top-level API import, noarch package record, the default direct dependencies, all four tutorial structures, and the
installed CLI. Fresh-install release tests also exercise modeling and persistence.

Inspect the expected artifact path with:

```bash
conda build conda-recipe --output
```

## Publication boundary

A future publication recipe must be created separately from an immutable source
archive with a recorded SHA-256 digest. Do not convert this local-path recipe by
adding commented URL placeholders or by treating a dirty local build as release
evidence.

The local package is licensed under the MIT License. `meta.yaml` publishes the
`MIT` expression and packages both the repository `LICENSE` and `NOTICE` files.
This resolves license metadata only; a public conda recipe still requires the
separate immutable-source and digest policy described above.

## Related documentation

- [Repository README](../README.md)
- [Installation guide](../sphinx-manual/source/install.rst)
- [Environment overview](../environments/README.md)

## Public distribution workflow

The package distribution name is `calm-interface` on PyPI and conda-forge;
the Python import and console script remain `calm`. Use a fresh environment
when moving from the older distribution name. Do not co-install both names.

The `.github/workflows/publish-pypi.yml` workflow builds and checks the exact
source revision, tests the wheel and source distribution on supported Python
versions, and publishes only after the configured GitHub environment permits
its Trusted Publisher to run. Configure separate pending Trusted Publishers
on TestPyPI and PyPI for project `calm-interface`, owner `llnl`, repository
`calm`, workflow `publish-pypi.yml`, and environments `testpypi` and `pypi`.
Restrict deployment of the GitHub environments to the protected default branch;
require maintainer approval where supported. A production publish requires an
existing non-draft, non-prerelease GitHub release with matching version tag.
TestPyPI can use an exact reviewed main commit SHA. Test its distribution with
normal PyPI dependencies by downloading the candidate alone before installing:

```bash
python -m pip download --no-deps --index-url https://test.pypi.org/simple/ calm-interface==2.0.1
python -m pip install ./calm_interface-2.0.1-py3-none-any.whl
```

Do not upload credentials or API tokens through the repository.

After the official source distribution is available on PyPI, download the
exact release archive and verify its digest. Generate the separate candidate:

```bash
python engineering/qualification/prepare_conda_forge_recipe.py \
  --sdist /path/to/calm_interface-2.0.1.tar.gz \
  --output-dir /path/to/staged-recipes/recipes/calm-interface
```

The generated recipe uses the immutable archive URL and SHA-256 rather than a
local source path. Verify the URL against the published PyPI artifact, run the
conda-forge recipe linter and clean build/install tests, then submit it to
[conda-forge/staged-recipes](https://github.com/conda-forge/staged-recipes) for
review. The package is available through conda-forge only after acceptance and
successful feedstock builds. Keep the internal local-source recipe separate.
