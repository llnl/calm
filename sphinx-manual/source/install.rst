Installation
============

Use Python 3.10–3.12 and run the commands below from the root of a CALM source checkout, where you can see ``pyproject.toml``.

.. _sec-install-with-conda:

With Conda
----------

.. code-block:: bash

   conda env create -f environments/calm.yml
   conda activate calm
   python -m pip install -e ".[project]"
   python environments/validate_environment.py --profile science

The environment includes NumPy, SciPy, ASE and spglib. The editable installation picks up changes in your checkout. The ``project`` extra adds SQLAlchemy so the tutorials can save and reopen their results.

For geometry alone, use ``python -m pip install -e . --no-deps`` in the new Conda environment. You can run the :ref:`LiF/Li₂O example <sec-registry-follow-an-oxygen-across-the-boundary>` without creating any files.

.. _sec-install-with-pip:

With pip
--------

In an existing Python environment, install the extras you need.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Task
     - Command
   * - **Base** — use the NumPy API
     - ``python -m pip install -e .``
   * - **Science extra** — build atomistic models
     - ``python -m pip install -e ".[science]"``
   * - **Project extra** with science — run the numbered tutorials
     - ``python -m pip install -e ".[science,project]"``
   * - Plot candidates or work with data frames
     - ``python -m pip install -e ".[plot,dataframe]"``


Use the checkout for these commands. ``pip install calm`` is not yet a supported installation instruction.

.. _sec-install-check-the-installation:

Check the installation
----------------------

With the science extra, build a geometry and check for ``first-interface.vasp``
and its JSON companion under ``examples/work/geometry/``.

.. code-block:: bash

   python examples/in_memory/build_without_project.py --work-dir examples/work/geometry

With the science and project extras, run the :doc:`first tutorial <first-interface>`
in a fresh work directory.

.. code-block:: bash

   python examples/with_project/01_first_interface.py --work-dir examples/work/first-interface

Look for ``outputs/first-interface_0000.vasp`` in that directory. The script builds the structure without a calculator and saves it alongside a CSV table and a project. To repeat a run, choose a different ``--work-dir``.

If imports fail, check which interpreter and checkout Python is using.

.. code-block:: bash

   python -c "import sys, calm; print(sys.executable, calm.__file__)"
   python environments/validate_environment.py --profile science

Missing ``ase`` or ``spglib`` usually means the base package was installed alone. For a missing ``sqlalchemy``, add the project extra. If spglib prompts you to change its error handling, set ``SPGLIB_OLD_ERROR_HANDLING=False`` before starting Python to use exceptions on versions that support the setting.

.. _sec-install-add-a-calculator:

Add a calculator
----------------

The :doc:`Cu/Ni tutorial <adhesion>` uses EMT, included with ASE.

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
     - Included in the science dependencies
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
