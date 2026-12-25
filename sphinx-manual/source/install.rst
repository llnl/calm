Installation
============

CALM 2.0 targets CPython 3.11–3.12 on macOS arm64 and Linux x86-64.
The standard installation supports in-memory geometry, saved projects, tables
and plots. Additional calculator providers have separate
:doc:`runtime requirements and qualification <calculators>`.

.. warning::

   The `calm distribution on PyPI <https://pypi.org/project/calm/>`_ is an
   unrelated project. ``pip install calm`` installs that distribution.
   The CALM distribution is named ``calm-interface``; the import remains ``calm``.
   For versions not yet published on PyPI, install from the `official GitHub checkout <https://github.com/llnl/calm>`_
   or from the official release artifacts listed on `GitHub releases <https://github.com/llnl/calm/releases>`_.

The declared dependency floors are NumPy 1.26, SciPy 1.11.2, ASE 3.25,
SQLAlchemy 2.0, pandas 2.1.4 and Matplotlib 3.8, with spglib pinned to 2.8.0.
Qualification covered clean pip installs from wheels and source distributions
with current and minimum dependencies on both platforms and Python versions.
Fresh Conda package installs were verified on macOS arm64. Fresh Linux
Conda installs are unverified for 2.0 and deferred to a future release.
Windows and Intel macOS are outside the target matrix.

CALM requires ``spglib==2.8.0``. A different spglib version changes scientific
provenance and can prevent an existing project from reopening. See
:doc:`migration` before changing environments for an existing calculation.

From a package index
--------------------

For versions published on PyPI, install the ``calm-interface`` distribution in
a fresh Python 3.11 or 3.12 environment. The import name is ``calm``.

.. code-block:: bash

   python -m pip install calm-interface

With uv, add CALM to an existing Python project:

.. code-block:: bash

   uv add calm-interface

For versions available on conda-forge, create a fresh environment:

.. code-block:: bash

   conda create -n calm-interface -c conda-forge python=3.12 calm-interface
   conda activate calm-interface

Check the available release on the relevant index before using these commands.
If a version is not published there, use the wheel or source instructions
below.

.. note::

   Moving from CALM 2.0.0 or earlier to ``calm-interface`` is not an in-place
   package upgrade. The two distribution names install overlapping ``calm``
   module files; uninstalling the old distribution after installing the new
   one can remove files from the new installation. Keep the previous
   environment intact and install ``calm-interface`` in a new environment.
   Reopen a copy of an existing 2.0 project if you plan to modify it.

From a local wheel
------------------

In a fresh virtual environment, replace the path with the local wheel you
received.

.. code-block:: bash

   python -m pip install "/path/to/calm_interface-VERSION-py3-none-any.whl"

Run ``python -c "import calm; print(calm.__file__)"`` outside the source tree.
Check that the path points into the new environment.

The wheel supplies the tutorial crystals. Follow :doc:`cu-ni` for two
numbered sequences. Each in-memory script runs on its own. The separate
:doc:`LiF/Li₂O example <getting-started>` runs as a single file.

.. _sec-install-with-conda:

With Conda
----------

From the source checkout, create a Conda environment, then install CALM into
it. The environment file specifies dependencies for developing and running
the source; it does not install a published CALM package. The repository's
Conda build recipe is separate. For source development, a public Conda package is not required. Conda already provides the runtime dependencies, so pip
need not install them again.

.. code-block:: bash

   conda env create -f environments/calm.yml
   conda activate calm
   python -m pip install -e . --no-deps
   python environments/validate_environment.py --profile science

.. _sec-install-with-pip:

With pip
--------

From the source checkout, with your Python environment active, run:

.. code-block:: bash

   python -m pip install -e .

The editable install reflects changes in your checkout. For development,
tests and documentation tooling, use ``python -m pip install -e ".[dev]"``.

.. _sec-install-check-the-installation:

Check the installation
----------------------

If you installed a wheel, run the downloaded :doc:`interface.py <getting-started>`
with ``python interface.py`` in a fresh directory. It writes ``POSCAR``.
Run the separate :doc:`first interface download <first-interface>` if you
also want to save and reopen a project.

With the source checkout, run the geometry lesson from
``examples/in_memory/``.

.. code-block:: bash

   python 03_build_and_export.py

Inspect ``outputs/selected/POSCAR`` and its JSON companion.
Then switch to ``examples/with_project/`` to start the saved study.

.. code-block:: bash

   python 01_start_study.py

The study command creates ``outputs/cu-ni.calm``.
Follow :doc:`cu-ni` to reopen and extend it.

If imports fail, check the active interpreter and the installed dependencies:

.. code-block:: bash

   python -c "import sys, calm; print(sys.executable, calm.__file__)"
   python -m pip check

Reinstall from the checkout or the wheel in that environment if a required
dependency is missing. The source checkout also provides
``python environments/validate_environment.py --profile science``.

.. _sec-install-add-a-calculator:

Add a calculator
----------------

The :doc:`Cu/Ni tutorial <adhesion>` uses EMT, included with ASE. From the
source checkout:

.. code-block:: bash

   python environments/validate_environment.py --provider ase
   python examples/recipes/scan_partition.py

To keep CALM in this environment and run a model in a separate local worker, see :doc:`ML potentials on Apple Silicon <workers>` for tested checkpoints, installation and CPU or MPS checks.

To install a framework directly, use a separate environment for each provider. Reuse the same file and give the environment a distinct name.

.. code-block:: bash

   conda env create -n calm-grace -f environments/calm.yml
   conda activate calm-grace
   python -m pip install -e ".[grace]"
   python environments/validate_environment.py --provider grace

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Calculator provider
     - Install after creating the environment
     - Check with ``python environments/validate_environment.py``
   * - ``ase``
     - Included in the standard installation
     - ``--provider ase``
   * - ``chgnet``
     - ``python -m pip install -e ".[chgnet]"``
     - ``--provider chgnet``
   * - ``grace``
     - ``python -m pip install -e ".[grace]"``
     - ``--provider grace``
   * - ``mace``
     - ``python -m pip install -e ".[mace]"``
     - ``--provider mace``
   * - ``lammps``
     - External LAMMPS executable or library and potential files
     - ``--provider lammps``

Validation checks imports and registration. It cannot test a particular potential, accelerator, external LAMMPS installation or model accuracy. See :doc:`calculator support <calculators>` for those checks.
