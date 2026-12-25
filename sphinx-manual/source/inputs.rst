Materials and surface functions
===============================

* :doc:`Bulk crystals <materials>` for import and optimization.
* :doc:`Surfaces and terminations <surfaces>` for selecting a cut.
* :doc:`Slab thickness <thickness>` for previewing a span.

See :doc:`surface generation <thickness>` and :doc:`construction and refinement <building>`. For reference settings and units see :doc:`energy conventions <energies>`.

Where a call accepts ``settings`` and ``**controls``, pass either the named settings object or its fields as keywords. Supplying both raises ``TypeError``. For example, ``settings=calm.SearchSettings(max_atoms=200)`` and ``max_atoms=200`` are alternative ways to set the same bound. Explicit parameters such as ``potential`` remain separate. A signature default of ``<factory>`` creates a fresh value on each call.

.. _sec-inputs-material:

Material
--------

Import: ``calm.Material``. Immutable validated snapshot of one periodic bulk-material state.

**Key attributes:** ``formula``, ``scientific_id``, ``optimization``, ``state``, ``standardization``

**Public operations**

* :calm-signature:`Material.from_ase`
* :calm-signature:`Material.to_ase`
* :calm-signature:`Material.conventional_atoms`
* :calm-signature:`Material.primitive_atoms`
* :calm-signature:`Material.single_point`
* :calm-signature:`Material.characterize`
* :calm-signature:`Material.plot`

``single_point`` evaluates only the requested properties on a detached copy. Request ``properties=("energy",)`` for an energy-only calculator. Values in ``result["properties"]`` are finite. Energy is a scalar in eV, forces are N×3 in eV/Å with fixed sites zeroed, and stress is a six-vector in eV/Å³ in ASE order xx, yy, zz, yz, xz, xy. ASE accepts either this form or a 3×3 stress tensor. Missing, malformed or nonfinite requested outputs raise ``calm.CalculationError``. CALM checks forces before applying ``FixAtoms``.

.. _sec-inputs-potential:

Potential
---------

Import: ``calm.Potential``. Typed calculator or machine-learned interatomic-potential input.

.. calm-signature:: calm.Potential

**Key attributes:** ``family``, ``model``, ``device``, ``options``, ``quiet``, ``name``

**Public operations**

* :calm-signature:`Potential.isolated`
* :calm-signature:`Potential.grace`
* :calm-signature:`Potential.mace`
* :calm-signature:`Potential.from_ase` raises ``TypeError``. To use a live ASE calculator, pass it as ``calculator=`` to the scientific operation.
* :calm-signature:`Potential.available`
* :calm-signature:`Potential.info`
* :calm-signature:`Potential.to_spec`
* :calm-signature:`Potential.calculator`
* :calm-signature:`Potential.check`
* :calm-signature:`Potential.validate`
* :calm-signature:`Potential.supports`
* :calm-signature:`Potential.unsupported_elements`
* :calm-signature:`Potential.fingerprint`
* :calm-signature:`Potential.identity`

Use ``potential.identity()`` to compare calculator evidence. A successful
``potential.check()`` confirms construction. For a structure, ``supports()``
returns ``True`` or ``False`` for known coverage and ``None`` for unknown
coverage. CALM checks the ASE EMT parameter table. For other models, check
the provider documentation. ``unsupported_elements()`` returns a tuple of
missing symbols or ``None`` for unknown coverage. Passing a structure to
``validate()`` requires confirmed support.

``quiet=True`` requests quieter construction for GRACE, MACE and CHGNet when the installed loader or constructor accepts a ``quiet`` or ``verbose`` keyword with a Boolean default. Explicit options for that call take precedence. Imports, native libraries and providers without a local control can still emit output. CALM leaves application streams, logging settings and environment variables alone.

.. _sec-inputs-bulkoptimizationsettings:

BulkOptimizationSettings
------------------------

Import: ``calm.BulkOptimizationSettings``. Control calculator-backed bulk relaxation and cell optimization.

.. calm-signature:: calm.BulkOptimizationSettings

**Fields**

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Field
     - Meaning
   * - ``fmax``
     - Positive optimizer residual threshold in eV/Å. At fixed cell this limits the maximum force norm. With cell relaxation it also includes scaled cell gradients. Default is ``0.03``.
   * - ``steps``
     - Maximum number of optimizer steps. Default is ``500``.
   * - ``relax_cell``
     - Allow the bulk cell to change as well as the positions. Requires stress from the calculator. Default is ``True``.
   * - ``optimizer``
     - ASE optimizer name. Choose ``"BFGS"``, ``"LBFGS"`` or ``"FIRE"``. The default is ``"BFGS"``.

**Key attributes:** ``fmax``, ``steps``, ``relax_cell``, ``optimizer``

**Public operations**

* :calm-signature:`BulkOptimizationSettings.to_dict`

.. _sec-inputs-optimize-bulk:

optimize_bulk
-------------

Import: ``calm.optimize_bulk``. Optimize a periodic bulk with an ASE calculator or Potential.

.. calm-signature:: calm.optimize_bulk

.. _sec-inputs-preview-thickness:

preview_thickness
-----------------

Import: ``calm.preview_thickness``. Compare finite, exactly closing and shared slab sizes for each registered cut.

.. calm-signature:: calm.preview_thickness

Return one detached dictionary per registered cut, in generation order. Use a positive minimum atom span in Å and signed Miller indices in the standardized conventional frame. Each row identifies the shift, faces and cut fraction. Compare ``minimum`` for that cut, ``exact`` for whole parent repeats and ``generation`` for the current shared count. Each reports ``layers``, ``thickness_A``, ``overshoot_A``, ``n_atoms``, ``parent_phase_steps``, ``parent_bulk_closes`` and ``within_layer_limit``. Counts exclude in-plane replication. A shared count exceeding ``max_n_layers`` predicts rejection. The exact ``parent_normal_repeat_order`` can greatly exceed the approximate ``stacking_translation_order``. No surface is selected or saved. Invalid inputs and exhausted classification raise as in ``generate_surfaces``. See :ref:`Preview thickness before building <sec-thickness-preview-thickness-before-building>`.

.. _sec-inputs-generate-surfaces:

generate_surfaces
-----------------

Import: ``calm.generate_surfaces``. Return the distinct slab cuts for the signed orientation.

.. calm-signature:: calm.generate_surfaces

Supplying both or neither sizing option raises ``ValueError``. Supply either ``layers`` for an exact stacking count or ``thickness`` for a minimum atom span in Å. Omit ``vacuum`` for an interface. A positive value pads each side of an isolated slab in Å. Use ``build(gap=...)`` for the two initial contacts and ``reference_vacuum`` for isolated energy references. Inspect the selected cut in ``surface.generation["construction"]``. Pass ``cut_phase`` to select an empty gap by its :doc:`standardized conventional phase <surfaces>`.
