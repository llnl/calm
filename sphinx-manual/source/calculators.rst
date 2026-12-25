ASE calculators and potentials
==============================

**Select a calculator**
   Check that it supports the requested properties and is suitable for the bulk, surface and interface states. :ref:`Potential <sec-inputs-potential>`.

**Prepare a scan or a reference**
   Use the calculator identity and optimization history required by the chosen operation. :doc:`Interface construction and refinement <building>`.

Calculator registration does not verify installation, model compatibility or scientific suitability for a given system.

.. _sec-calculators-purpose:

Purpose
-------

For separate Conda workers, tested checkpoints and CPU or MPS benchmarks, see :doc:`ML potentials on Apple Silicon <workers>`.

Calculator-backed workflows include material optimization, energy-based refinement, structural relaxation, raw total-energy evaluation, and calculated thermodynamic references. This page defines the current provider families and the checks required before interpreting their results.

.. _sec-calculators-canonical-import-or-convention:

Canonical import or convention
------------------------------

Users describe calculators with the top-level ``Potential`` input:

.. code-block:: python

   from calm import Potential, optimize_bulk

   potential = Potential(family="ase", model="EMT")
   result = optimize_bulk(material, potential=potential)

Use the exact lowercase provider family and one model accepted by that provider. Calculator specifications are lazy; provider construction occurs when an operation needs a calculator.

.. _sec-calculators-exact-behavior:

Exact behavior
--------------

.. _sec-calculators-four-separate-support-questions:

Four separate support questions
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Treat these as independent questions:

#. **Registered:** Does CALM have a provider adapter for the family?
#. **Available:** Are the provider package and external runtime installed in this environment?
#. **Compatible:** Can the selected model evaluate the elements, structure, properties, and protocol requested?
#. **Scientifically suitable:** Is the model accurate enough for the material system and conclusion being drawn?

Passing one question does not answer the next.

.. _sec-calculators-registered-provider-families:

Registered provider families
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The current registry contains five families.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Family
     - CALM boundary
     - Installation route
     - Important limitations
   * - ``ase``
     - ASE built-in ``EMT``, ``LJ``, and ``Morse`` calculators
     - Baseline science environment
     - Intended for demonstrations, tests, and simple baselines; model element coverage and physical validity are limited
   * - ``chgnet``
     - CHGNet pretrained models
     - ``calm-interface[chgnet]`` in its own environment; see :doc:`install`
     - Requires a supported CHGNet model and its runtime stack
   * - ``grace``
     - GRACE foundation models through ``tensorpotential``
     - ``calm-interface[grace]`` in its own environment; see :doc:`install`
     - Provider/model availability does not establish interface accuracy
   * - ``mace``
     - MACE foundation models through ``mace_mp``
     - ``calm-interface[mace]`` in its own environment; see :doc:`install`
     - Device, model download, precision, and stress support must match the workflow
   * - ``lammps``
     - ASE ``lammpsrun`` or ``lammpslib`` adapter
     - Baseline science environment plus an external LAMMPS runtime and potential files
     - CALM cannot validate external executables, libraries, commands, licensed files, or parameterization

See :doc:`install` for PyPI and Conda-managed environments, or the source-checkout environment guide at ``environments/README.md`` for development recipes.

.. _sec-calculators-environment-validation:

Environment validation
^^^^^^^^^^^^^^^^^^^^^^

From a source checkout, validate one dependency profile explicitly:

.. code-block:: bash

   python environments/validate_environment.py --profile base
   python environments/validate_environment.py --profile science
   python environments/validate_environment.py --provider ase
   python environments/validate_environment.py --provider chgnet
   python environments/validate_environment.py --provider grace
   python environments/validate_environment.py --provider mace
   python environments/validate_environment.py --provider lammps

The validator checks the selected dependency layer, provider registration and availability, version identity, and a disposable project create/reopen smoke test. It does not run model inference or certify scientific accuracy.

.. _sec-calculators-provider-and-model-selection:

Provider and model selection
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

A ``Potential`` specification should preserve all choices required to reconstruct the calculator:

.. code-block:: python

   from calm import Potential

   potential = Potential(
       family="mace",
       model="medium-mpa-0",
       device="cpu",
       options={"default_dtype": "float64"},
   )

Built-in ASE potentials accept inline model settings. EMT takes the Boolean
``asap_cutoff``. LJ accepts ``epsilon``, ``sigma``, ``rc``, ``ro`` and the Boolean
``smooth``. Morse accepts ``epsilon``, ``rho0``, ``r0``, ``rcut1`` and ``rcut2``.
Verified Morse calculations require ASE's standard neighbor list. A custom
callback permits raw energy evaluation only. Older Morse records lack this
evidence. Parameter files and restarts are unsupported for built-in ASE models.

A provider alias does not identify model weights. For example, if a MACE
checkpoint is named ``medium``, use ``./medium`` or its absolute path. Remapping
a manifest checks the relocated file without changing the calculation.

For LAMMPS, declare potential files in ``files`` with distinct basenames.
Supply literal basenames or the declared paths in supported ``pair_coeff``
and native ML-IAP ``pair_style`` file operands. CALM checks the private copies
against the recorded digests and binds these operands to the copies. For the
subprocess backend, keep the declared basenames free in ``tmp_dir``. For
``pair_modify`` or ``special_bonds``, use explicit commands in ``lmpcmds``
with ``backend="lib"``. Hybrid styles and opaque file-loading scripts fall
outside the verified binding path.

Local macOS arm64 checks with serial LAMMPS and ASE 3.30 covered LJ, EAM
and one Cu neural ML-IAP single point, plus a fixed-cell Cu/Ni EAM adhesion
study with both surfaces and fresh-process reopening. These checks establish
interoperability for those fixtures. Linux x86-64 checks covered ASE
adapter behavior. Native LAMMPS execution on Linux is unverified for 2.0
and deferred to a future release. Model accuracy and native library-mode
support require separate evidence.

A live ASE calculator can be passed directly to one standalone operation. A ``Potential`` preserves its reconstructible provider specification. Neither necessarily captures external model files or the host environment.

.. _sec-calculators-calculator-backed-workflow-requirements:

Calculator-backed workflow requirements
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Workflow
     - Calculator requirement
   * - Standalone structures, surfaces, matching, and geometry
     - None
   * - Snapshot persistence and saved queries
     - None. Project storage uses SQLAlchemy from the standard installation.
   * - Material import
     - None
   * - Material optimization
     - Energy, forces, and any requested stress/cell behavior
   * - Surface generation
     - None
   * - Coherent search and interface construction
     - None
   * - Choosing ``alpha`` and ``translation`` during construction
     - None
   * - Strain scan or registry search
     - Energy for every sample, an unrelaxed candidate-built interface and :ref:`both source bulks optimized with the same identified calculator used for the scan <sec-building-compare-strain-partitions>`
   * - Fixed-cell atomic relaxation
     - Energy and force support
   * - Variable-cell relaxation
     - Energy, force, and reliable stress support
   * - Raw energy
     - Energy support
   * - Calculated references
     - The same reconstructible calculator identity required by the selected reference process

Strain scans, registry searches and interface relaxations check recorded
file digests against the optimized bulks before the first evaluation. A
changed model or auxiliary file can invalidate a calculation even when the
calculator UID is unchanged. For borrowed calculators without file digests,
verify the files independently.

.. _sec-calculators-scientific-compatibility-checklist:

Scientific compatibility checklist
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Before interpreting a calculator-backed result, verify:

* all chemical elements are supported;
* surfaces, strained cells, short contacts, and interface environments are within the model's intended domain;
* the requested stress convention is supported before enabling cell relaxation;
* charge, spin, magnetic state, long-range electrostatics, dispersion, and other relevant physics are represented appropriately;
* energy zeros and reference calculations are internally compatible;
* device and precision choices are recorded;
* model and external potential files are preserved for portability; and
* numerical convergence has been checked independently of model validity.

A model that runs without raising an exception can still give scientifically misleading results.

.. _sec-calculators-reference-calculation-support:

Reference-calculation support
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

CALM can calculate references for the following public energy formulas:

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Formula
     - Calculated reference kinds
     - Required scientific consistency
   * - ``interface_excess_strained_bulk``
     - ``strained_bulk_a``, ``strained_bulk_b``
     - Exact strain partition, integer formula-unit counts, compatible calculator identity
   * - ``work_of_separation_unrelaxed_surfaces``
     - ``isolated_surface_a``, ``isolated_surface_b``
     - Fixed-cell interface state and corresponding unrelaxed cleaved slabs
   * - ``work_of_adhesion_relaxed_surfaces``
     - ``relaxed_surface_a``, ``relaxed_surface_b``
     - Fixed-cell relaxed interface, independently relaxed fixed-cell surfaces, same calculator identity

Inspect the live capability rather than maintaining separate assumptions in user code:

.. code-block:: python

   capability = convention.reference_capability()
   print(capability.summary())
   capability.raise_for_calculated_references()

When a required reference is missing, failed, unconverged, or incompatible, the derived quantity should remain unavailable with an explanation. Do not replace it with a number from a different calculator or reference process.

.. _sec-calculators-common-provider-failures:

Common provider failures
^^^^^^^^^^^^^^^^^^^^^^^^

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Symptom
     - Likely layer
     - First action
   * - Unknown family
     - Registration/specification
     - Use one of the five exact registered family names
   * - Optional dependency missing
     - Availability
     - Install the matching calculator provider or worker environment
   * - Calculator construction fails
     - Specification/upstream API
     - Check model, device, and option names against the selected provider
   * - Evaluation fails on a structure
     - Compatibility/runtime
     - Check elements, geometry, external files, memory, device, and upstream traceback
   * - Relaxation converges to an implausible state
     - Scientific suitability/model domain
     - Reassess model, constraints, initial geometry, cell size, and reference calculation
   * - Reference result is unavailable
     - Workflow compatibility
     - Inspect ``reference_capability()``, calculator identity, convergence, cell constraints, and required reference kinds

.. _sec-calculators-related-workflow:

Related workflow
----------------

* :doc:`Install CALM <install>` provides the supported base, science, and calculator-provider installation paths.
* :doc:`Materials <materials>` explains calculator-backed bulk preparation.
* :doc:`Build and refine interfaces <building>` covers direct construction and calculator-backed scans.
* :doc:`Relax and evaluate <relaxation>` gives the operational calculator workflow.
* :doc:`Supported scientific scope <scope>` states what calculator completion does and does not establish.
* :doc:`Calculation and data troubleshooting <energy-help>` routes common failure symptoms.
* :doc:`Inputs and settings <inputs>` gives the exact ``Potential``, ``RelaxSettings``, and energy-reference signatures.
