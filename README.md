# CALM: Canonicalized Affine-invariant Lattice Matching for Interface Modeling

CALM is a Python package for modeling coherent solid–solid interfaces.
It matches surface lattices from crystal structures and chosen terminations,
then builds a periodic bicrystal with two contacts. Use CALM to compare
candidate geometries, refine and relax a selected interface, or evaluate
adhesion and interfacial excess energy with a compatible ASE calculator.

**[Documentation](https://software.llnl.gov/calm/)** ·
[Getting started](sphinx-manual/source/first-interface.rst) ·
[User guide](sphinx-manual/source/index.rst) ·
[Theory](sphinx-manual/source/overview.rst) ·
[Python API](sphinx-manual/source/api.rst) · [Examples](examples/README.md)

## Install from source

From this checkout, use Python 3.11 or 3.12 in an active environment.

```sh
python -m pip install .
```

The distribution name for package registries is `calm-interface`; Python code
continues to use `import calm`. See [installation](sphinx-manual/source/install.rst)
for pip, uv, wheel and Conda setup.
Geometry workflows require no calculator. For energies, use ASE calculators
or configure an optional CHGNet, GRACE, LAMMPS, or MACE provider.

## Try a Cu/Ni interface

**In memory.** Lesson 03 runs on its own. It builds a Cu(100)/Ni(110)
interface and exports its POSCAR and site-mapping companion. The full
[in-memory lesson sequence](examples/in_memory/README.md)
explain how signed supercell maps identify the chosen match and how to
compare orientation pairs under an atom budget.

```sh
(cd examples/in_memory && python 03_build_and_export.py)
```

**With a project.** Prepare Cu and Ni using ASE EMT, save the searches and
reopen the study to freeze a specific match. The
[project lessons](examples/with_project/README.md) continue through strain
partitioning, registry, relaxation and compatible energy references.
Snapshot projects are optional. See
[optional snapshot workflows](sphinx-manual/source/projects.rst).

```sh
(cd examples/with_project && python 01_start_study.py && python 02_reopen_and_select.py)
```

Run each route from the checkout root with a fresh outputs directory.
Geometric rankings describe the match. Energy comparisons use explicit
reference states for the same calculator and interface.

## Release status and compatibility

This checkout contains CALM 2.0. For published versions and release
artifacts, see the [GitHub releases](https://github.com/llnl/calm/releases)
and [version tags](https://github.com/llnl/calm/tags).
CALM 2.0 pins `spglib==2.8.0`. Keep 1.0 studies in their original environment
and follow the [migration notes](sphinx-manual/source/migration.rst) to
rebuild from retained inputs in a new project. Legacy databases are preserved
by refusing incompatible opens.

## Development and support

From the repository root, use Python 3.12 for the development and
documentation checks. Follow the [Sphinx manual build instructions](sphinx-manual/README.md)
for LaTeX and `dvisvgm`. Start with fresh documentation output directories.

```bash
python -m pip install -e ".[dev]"
python -m pip install -r engineering/ci/requirements-sphinx-py312.txt
git diff --check
python -m ruff check .
python -m pytest -q
python -m sphinx -j 1 -n -W --keep-going -b html -d build/doctrees sphinx-manual/source build/sphinx
python engineering/documentation/add_sphinx_redirects.py build/sphinx
python engineering/documentation/check_sphinx_links.py build/sphinx
MPLBACKEND=Agg python engineering/documentation/check_sphinx_examples.py
python -m build
```

The public API consistency checks and other qualification reports under
`engineering/qualification/` are maintainer-controlled evidence. Documentation
changes do not by themselves broaden the reviewed workflow scope. Report
concrete defects through the project [issue tracker](https://github.com/llnl/calm/issues).

## Contributing

Contributing to CALM is straightforward. Fork the repository, make your updates, and submit a [pull request](https://github.com/llnl/calm/pulls).

Each pull request must meet these requirements.

1. Target the `main` branch.
2. Pass CALM's unit tests, documentation tests, and package build tests.
3. Be PEP 8 compliant.

## License

CALM is distributed under the terms of the [MIT License](LICENSE). See [MIT License](LICENSE) and [NOTICE](NOTICE) for details.

All new contributions must be made under the MIT license.

SPDX-License-Identifier: MIT

LLNL-CODE-2024998
