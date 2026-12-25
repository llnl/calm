Installation
============

CALM 2.0 targets CPython 3.11–3.12 on macOS arm64 and Linux x86-64.
The standard installation supports in-memory geometry, saved projects, tables
and plots. Additional calculator providers have separate
:doc:`runtime and model requirements <calculators>`.

.. warning::

   The `calm distribution on PyPI <https://pypi.org/project/calm/>`_ is an
   unrelated project. ``pip install calm`` installs that distribution.
   The CALM distribution is named ``calm-interface``; the import remains ``calm``.
   CALM 2.0.1 is available on
   `PyPI <https://pypi.org/project/calm-interface/>`_.
   Older versions are available from
   `GitHub releases <https://github.com/llnl/calm/releases>`_.

The declared dependency floors are NumPy 1.26, SciPy 1.11.2, ASE 3.25,
SQLAlchemy 2.0, pandas 2.1.4 and Matplotlib 3.8, with spglib pinned to 2.8.0.
Wheels and source distributions were tested with current and minimum
dependencies on both platforms and Python versions. Locally built 2.0.1
Conda packages were also tested on macOS arm64 and Linux x86-64 with
Python 3.11 and 3.12. A public conda-forge package is not yet available.
For calculator-specific platform and runtime limitations, see :doc:`calculators`.
Windows and Intel macOS are outside the target matrix.

CALM requires ``spglib==2.8.0``. A different spglib version changes scientific
provenance and can prevent an existing project from reopening. See
:doc:`migration` before changing environments for an existing calculation.

From a package index
--------------------

CALM 2.0.1 and later published versions use the ``calm-interface``
distribution on PyPI. The import name is ``calm``. The base installation
includes ASE, NumPy, SciPy, spglib, SQLAlchemy, pandas and Matplotlib;
MLIP frameworks are optional.

pip
^^^

Create a fresh environment with a supported interpreter:

.. code-block:: bash

   python3.12 -m venv .venv
   source .venv/bin/activate
   python -m pip install calm-interface

To install a particular published version, use
``python -m pip install calm-interface==2.0.1``.

uv
^^

In an existing uv-managed project with Python 3.11 or 3.12:

.. code-block:: bash

   uv add calm-interface

If starting a new project, initialize it with a supported Python version
first (for example, ``uv init --python 3.12``); use ``uv run python``
or ``uv run calm --help`` inside that project.

Conda-managed Python environment
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

A public conda-forge CALM package is not yet available. Conda can manage a
supported Python environment while pip installs the published package:

.. code-block:: bash

   conda create -n calm -c conda-forge python=3.12 pip
   conda activate calm
   python -m pip install calm-interface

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

If you installed from PyPI or a wheel, run the downloaded :doc:`interface.py <getting-started>`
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

   python -c "import sys, calm; print(sys.executable, calm.__version__, calm.__file__)"
   python -m pip check
   calm --help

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

Install a provider in its own environment
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Use a fresh environment for each MLIP provider to avoid mixing conflicting
versions of PyTorch, TensorFlow, and accelerator dependencies. For example,
create a Conda environment and install GRACE together with CALM from PyPI:

.. code-block:: bash

   conda create -n calm-grace -c conda-forge python=3.12 pip
   conda activate calm-grace
   python -m pip install 'calm-interface[grace]'
   python -c "import calm, tensorpotential; print(calm.__version__)"
   python -m pip check

For MACE or CHGNet, create a distinct environment and substitute the
corresponding extra and provider module below. With uv, use a separate
compatible project and substitute ``uv add 'calm-interface[grace]'`` for
the pip installation command.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Calculator provider
     - Package installation
     - Dependency import check
   * - ``ase``
     - Included in the standard installation
     - ``import ase``
   * - ``chgnet``
     - ``python -m pip install 'calm-interface[chgnet]'``
     - ``import chgnet``
   * - ``grace``
     - ``python -m pip install 'calm-interface[grace]'``
     - ``import tensorpotential``
   * - ``mace``
     - ``python -m pip install 'calm-interface[mace]'``
     - ``import mace``
   * - ``lammps``
     - Install a compatible external LAMMPS executable or library and potential files
     - Verify the selected ASE LAMMPS adapter and run a small native calculation

A provider extra installs its Python requirements. Model checkpoint
selection, supported device/precision, external runtime configuration and
scientific accuracy are separate requirements. The above commands are
installation routes, not a claim that every provider/model/hardware
combination is qualified.

For source development, use the repository environment file and an editable
extra instead:

.. code-block:: bash

   conda env create -n calm-grace -f environments/calm.yml
   conda activate calm-grace
   python -m pip install -e '.[grace]'
   python environments/validate_environment.py --provider grace

Substitute ``mace`` or ``chgnet`` for the extra and provider flag.
The environment validator is a repository tool, so run it from a source
checkout using the corresponding active environment.

Validation checks imports and registration. It cannot test a particular potential, accelerator, external LAMMPS installation or model accuracy. See :doc:`calculator support <calculators>` for those checks.
