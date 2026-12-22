Relaxation and energy functions
===============================

* :doc:`Relaxation and energy evaluation <relaxation>` for a fixed-cell calculation.
* :doc:`Energy reference calculations <references>` for compatible references and normalization.

See :doc:`relaxation` for a fixed-cell example and :doc:`energies` for the sign and normalization of each energy difference.

.. _sec-energy-api-relax-interface:

relax_interface
---------------

Import: ``calm.relax_interface``. Relax an interface with fixed-cell or supported in-plane cell controls.

.. calm-signature:: calm.relax_interface

Check ``converged`` before using ``interface``. A nonconverged result keeps ``terminal_interface`` and ``termination_reason`` for diagnosis. :ref:`Check the stopping criterion <sec-relaxation-relax-at-fixed-cell>`.

.. _sec-energy-api-evaluate-energy:

evaluate_energy
---------------

Import: ``calm.evaluate_energy``. Evaluate raw total potential energy for one exact interface snapshot.

.. calm-signature:: calm.evaluate_energy

The raw total is in eV for the whole cell. A failed calculator evaluation can raise ``calm.CalculationError``.

.. _sec-energy-api-manualreferenceevidence:

ManualReferenceEvidence
-----------------------

Import: ``calm.ManualReferenceEvidence``. Provide typed target, actual reference structures, calculator identity, deformation, composition, and applicable convergence evidence for declared manual energies.

.. calm-signature:: calm.ManualReferenceEvidence

.. calm-signature:: ManualReferenceEvidence.from_ase

For unrelaxed separation, supply both cleaved ASE structures in A/B order
and the calculator UID recorded with the reference calculations. Here
``raw`` is the joined CALM energy and the padding is 10 Å per face.

.. code-block:: python

   convention = calm.EnergyConvention("work_of_separation_unrelaxed_surfaces", 2)
   evidence = calm.ManualReferenceEvidence.from_ase(
       raw, convention=convention, reference_atoms=(a, b),
       calculator_uid=reference_uid, vacuum_padding_A=(10., 10.),
   )
   settings = calm.ReferenceEnergySettings(
       reference_evidence=evidence,
       surface_a_total_energy_eV=energy_a, surface_b_total_energy_eV=energy_b,
   )
   refs = calm.manual_reference_energies(raw, convention=convention, settings=settings)

The factory computes geometry fingerprints without evaluating a calculator.
For strained bulk, supply both formula counts, reduced compositions and
conventional deformation gradients. For adhesion, supply the initial slabs
or their fingerprints and the terminal slabs. The joined and both surface
records must identify the target and calculator and declare
``converged=True`` with fixed-cell settings. The joined status must be
``"completed"`` and each surface must declare ``cell_fixed=True``.
See :doc:`evidence` for the fields. CALM cannot independently verify
external energies or convergence. DFT totals alone lack this evidence.

**Key attributes:** ``target_interface_id``, ``target_structure_fingerprint``, ``normal_contact_convention``, ``area_A2``, ``calculator_uid``, ``calculator_status``, ``reference_kind``, ``reference_atoms``, ``vacuum_padding_A``, ``interface_formula_units``, ``reference_formula_units``, ``deformation_gradients``, ``source_formula_counts``, ``interface_relaxation``, ``surface_relaxations``

.. _sec-energy-api-evaluate-reference-energies:

evaluate_reference_energies
---------------------------

Import: ``calm.evaluate_reference_energies``. Calculate strained-bulk or isolated-surface references required by a supported formula for one exact interface.

.. calm-signature:: calm.evaluate_reference_energies

For separation and adhesion, ``reference_vacuum`` sets positive finite padding in Å on each side of each isolated slab at cleavage. Omitting it or passing ``None`` uses 10 Å per side independently of the original surface padding. Strained-bulk references reject a vacuum value.

.. _sec-energy-api-manual-reference-energies:

manual_reference_energies
-------------------------

Import: ``calm.manual_reference_energies``. Bind explicit manual reference energies to compatible typed calculated geometry and convergence evidence.

.. calm-signature:: calm.manual_reference_energies

.. _sec-energy-api-derive-interfacial-energy:

derive_interfacial_energy
-------------------------

Import: ``calm.derive_interfacial_energy``. Validate compatible calculated references and derive the selected interfacial energy quantity.

.. calm-signature:: calm.derive_interfacial_energy

Use compatible energies and references for the same target. Inspect ``value_eV_per_A2`` and ``value_J_per_m2``. Inconsistent reference evidence can raise ``calm.IncompatibleReferenceError``.

.. _sec-energy-api-relaxsettings:

RelaxSettings
-------------

Import: ``calm.RelaxSettings``. Control structural relaxation and convergence.

.. calm-signature:: calm.RelaxSettings

**Fields**

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Field
     - Meaning
   * - ``fmax``
     - Required maximum residual force for convergence, in eV/Å. Default: ``0.05``.
   * - ``steps``
     - Maximum optimizer steps per target. Default: ``500``.
   * - ``relax_cell``
     - ``False`` selects ionic/position-only relaxation. ``True`` additionally permits the in-plane ``xx``, ``yy``, and ``xy`` cell components to relax. Default: ``False``.

**Key attributes:** ``fmax``, ``steps``, ``relax_cell``, ``protocol``

**Public operations**

* :calm-signature:`RelaxSettings.validate`
* :calm-signature:`RelaxSettings.to_dict`

.. _sec-energy-api-energysettings:

EnergySettings
--------------

Import: ``calm.EnergySettings``. Control raw total-energy evaluation.

.. calm-signature:: calm.EnergySettings

**Fields**

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Field
     - Meaning
   * - ``mode``
     - Calculation protocol. The current public API supports exactly ``"single_point"``. Default: ``"single_point"``.

**Key attributes:** ``mode``

**Public operations**

* :calm-signature:`EnergySettings.validate`
* :calm-signature:`EnergySettings.to_dict`

.. _sec-energy-api-energyconvention:

EnergyConvention
----------------

Import: ``calm.EnergyConvention``. Declare the formula and normalization for a derived interfacial quantity.

.. calm-signature:: calm.EnergyConvention

**Fields**

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Field
     - Meaning
   * - ``formula``
     - Exact reference-process identifier. Supported values are ``"interface_excess_strained_bulk"``, ``"work_of_separation_unrelaxed_surfaces"``, and ``"work_of_adhesion_relaxed_surfaces"``.
   * - ``n_interfaces``
     - Contact count in the periodic repeat. Required, with no default. Use ``2`` for the periodic bicrystal. The result is a mean even when the two contacts differ chemically.
   * - ``area_source``
     - Choice of area for one contact in Å². The standalone two-contact calculation requires the realized cell area, the default ``"authoritative_interface_area"``.

**Key attributes:** ``formula``, ``n_interfaces``, ``area_source``, ``quantity``

**Public operations**

* :calm-signature:`EnergyConvention.reference_capability`
* :calm-signature:`EnergyConvention.validate`
* :calm-signature:`EnergyConvention.to_dict`

See :ref:`ReferenceCapability <sec-evidence-types-referencecapability>` for the result of ``reference_capability()``.

.. _sec-energy-api-referenceenergysettings:

ReferenceEnergySettings
-----------------------

Import: ``calm.ReferenceEnergySettings``. Supply explicit thermodynamic reference energies with named units.

.. calm-signature:: calm.ReferenceEnergySettings

**Fields**

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Field
     - Meaning
   * - ``bulk_a_eV_per_formula_unit``
     - Strained-bulk A energy per formula unit, in eV. Required only by ``interface_excess_strained_bulk``. Default: ``None``.
   * - ``bulk_b_eV_per_formula_unit``
     - Strained-bulk B energy per formula unit, in eV. Required only by ``interface_excess_strained_bulk``. Default: ``None``.
   * - ``n_formula_units_a``
     - Positive number of bulk-A formula units represented in the interface cell. Default: ``None``.
   * - ``n_formula_units_b``
     - Positive number of bulk-B formula units represented in the interface cell. Default: ``None``.
   * - ``surface_a_total_energy_eV``
     - Total energy of the selected isolated surface-A reference, in eV. Used by separation and adhesion conventions. Default: ``None``.
   * - ``surface_b_total_energy_eV``
     - Total energy of the selected isolated surface-B reference, in eV. Used by separation and adhesion conventions. Default: ``None``.
   * - ``metadata``
     - Additional JSON-compatible provenance for manual references. Default: an empty mapping.
   * - ``reference_evidence``
     - Typed exact-target reference structures, calculator identity and applicable convergence evidence for standalone manual references. Default: ``None``.

**Key attributes:** ``bulk_a_eV_per_formula_unit``, ``bulk_b_eV_per_formula_unit``, ``n_formula_units_a``, ``n_formula_units_b``, ``surface_a_total_energy_eV``, ``surface_b_total_energy_eV``, ``metadata``, ``reference_evidence``

**Public operations**

* :calm-signature:`ReferenceEnergySettings.validate_for`
* :calm-signature:`ReferenceEnergySettings.to_dict`

.. _sec-energy-api-plot:

plot
----

Import: ``calm.plot``. Plot existing scientific observations and inspect the underlying data.

.. calm-signature:: calm.plot
