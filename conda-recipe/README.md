# CALM conda recipe

This is CALM's **internal local-source qualification recipe** for stable version
`2.0.0`. It is not a public conda-forge recipe and it is not a release-source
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
NumPy-only base runtime dependencies from `pyproject.toml`; verifies the MIT expression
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
