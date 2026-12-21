Installation
============

Use Python 3.11–3.12 on macOS arm64 or Linux x86-64. A standard installation
includes NumPy, SciPy, ASE, spglib, SQLAlchemy, pandas and Matplotlib. It supports
geometry, saved projects, tables and plots. You can run a calculation in memory
without creating a project. Install a separate calculator provider only if
your calculation uses one.

CALM requires ``spglib==2.8.0``. A different spglib version changes scientific
provenance and can prevent an existing project from reopening. See
:doc:`migration` before changing environments for an existing calculation.

From a local wheel
------------------

In a fresh virtual environment, replace the path with the local wheel you
received.

.. code-block:: bash

   python -m pip install "/path/to/calm-VERSION-py3-none-any.whl"

Run ``python -c "import calm; print(calm.__file__)"`` outside the source tree.
Check that the path points into the new environment.

The wheel supplies the tutorial crystals. Download :doc:`interface.py <getting-started>`
for an in-memory geometry or follow :doc:`first-interface`, :doc:`compare` and
:doc:`adhesion` for saved studies. Each download runs independently in a fresh
directory. The numbered scripts, their helper and additional CSV reports belong
to the source checkout.

.. _sec-install-with-conda:

With Conda
----------

From the source checkout, create a Conda environment, then install CALM into
it. The environment file specifies dependencies for developing and running
the source; it does not install a published CALM package. The repository's
Conda build recipe is separate. No public Conda artifact for this candidate
is available yet. Conda already provides the runtime dependencies, so pip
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
Do not use ``pip install calm`` to install this unreleased candidate by name.

.. _sec-install-check-the-installation:

Check the installation
----------------------

If you installed a wheel, run the downloaded :doc:`interface.py <getting-started>`
with ``python interface.py`` in a fresh directory. It writes ``POSCAR``.
Run the separate :doc:`first interface download <first-interface>` if you
also want to save and reopen a project.

If you installed from source, run either example from the checkout root:

.. code-block:: bash

   python examples/in_memory/build_without_project.py --work-dir examples/work/geometry
   python examples/with_project/01_first_interface.py --work-dir examples/work/first-interface

The first writes ``first-interface.vasp`` and its JSON companion in the work
directory. The second writes ``outputs/first-interface_0000.vasp`` beside its
JSON companion and creates a project. Both run without an external calculator.
To repeat a run, choose a different ``--work-dir``.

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
   python examples/with_project/03_refine_relax_evaluate.py --work-dir examples/work/refine-relax-evaluate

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
