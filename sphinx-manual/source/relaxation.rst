Relaxation and energy evaluation
================================

**Inspect the terminal state**
   Check convergence before using the structure as an adhesion target. :ref:`RelaxationResult <sec-results-relaxationresult>`.

**Report a raw energy**
   Use the calculator total in eV for the specified geometry. :ref:`evaluate_energy <sec-energy-api-evaluate-energy>`.

**Evaluate an interfacial quantity**
   Choose compatible bulk or slab references. Use two contacts when normalizing the energy difference. :doc:`Energy reference calculations <references>`.

Start with the Cu/Ni registry result from :doc:`building`. The examples use the same ASE EMT potential for the interface and reference slabs.

:download:`Download the Cu/Ni script <../examples/building.py>` to run the calculation from bulk optimization to adhesion.

The raw energy belongs to the whole periodic cell. To obtain the work of adhesion, calculate two relaxed slab references at the same in-plane strain.

.. _sec-relaxation-relax-at-fixed-cell:

Relax at fixed cell
-------------------

.. code-block:: python

   import calm

   potential = calm.Potential("ase", "EMT")
   relaxation = calm.relax_interface(
       registry.best_interface,
       potential=potential,
       settings=calm.RelaxSettings(fmax=0.03, steps=500, relax_cell=False),
   )
   if not relaxation.converged:
       raise RuntimeError(relaxation.termination_reason)

When ``relaxation.status == "nonconverged"``, ``converged`` is false and ``interface`` is ``None``. Inspect ``terminal_interface`` for short contacts and read ``termination_reason``, ``n_steps`` and ``max_force_eV_per_A``. If the step budget ran out (``maximum_steps_reached``) with sensible geometry, try more steps at the same force threshold. A final force alone gives no trend. Otherwise check both gaps, constraints and calculator support before repeating. A calculator exception requires :doc:`separate diagnosis <energy-help>`.

Continue only after convergence. Meeting the stopping criterion does not establish a global minimum. See the :ref:`relaxation result fields <sec-results-relaxationresult>`.

In the :ref:`Cu/Ni tutorial <sec-adhesion-relax-the-registry-refined-interface>`, both contacts narrow as the atoms move within a fixed cell. The figure uses that tutorial’s 0.5 eV/Å stopping threshold. The tighter 0.03 eV/Å threshold above can require further steps.

.. figure:: _static/figures/use/fixed-cell-relaxation.svg
   :alt: The cell height stays at 8.365 Å. The two Cu planes move apart by 0.114 Å each along the normal and the Ni planes by 0.094 Å each.
   :target: _static/figures/use/fixed-cell-relaxation.svg
   :width: 580px

   ASE EMT relaxation of the registry selected in the tutorial. Positions are drawn to scale. Arrows magnify only the normal displacement by a factor of eight. Each outline spans two in-plane repeats and one repeat along the normal. Each row shows two images of one site. Positive Δz points upward.

.. _sec-relaxation-raw-potential-energy:

Raw potential energy
--------------------

.. code-block:: python

   raw = calm.evaluate_energy(relaxation.interface, potential=potential)
   print(raw.total_energy_eV, raw.calculator_evidence)

This is a total potential energy for one exact structure and calculator specification. It is extensive and is not by itself an interface energy, separation work, or adhesion work. A calculator name alone may not capture external model-file identity, runtime version, or environment; retain the calculator's declared evidence and separately preserve external files needed for reproduction.

.. _sec-relaxation-choose-and-calculate-references:

Choose and calculate references
-------------------------------

CALM distinguishes three common quantities:

* ``interface_excess_strained_bulk``: interface energy relative to coherently strained bulk references;
* ``work_of_separation_unrelaxed_surfaces``: energy to separate the interface into unrelaxed, compatible isolated surface slabs; and
* ``work_of_adhesion_relaxed_surfaces``: energy relative to independently relaxed fixed-cell isolated surface slabs.

For separation and adhesion, ``reference_vacuum`` sets the positive finite padding in Å on each side of each isolated reference slab. It defaults to 10 Å per side, independently of ``generate_surfaces(vacuum=...)`` and both bicrystal gaps. Omit this argument for strained-bulk references.

For a two-contact periodic bicrystal, ``n_interfaces=2`` reports an average over the two junctions. The junctions may have different terminations.

The :doc:`Cu/Ni example <adhesion>` shows the relaxed bicrystal and the two isolated slabs. To calculate the work of adhesion from a converged fixed-cell interface, use the following convention.

.. code-block:: python

   convention = calm.EnergyConvention(
       formula="work_of_adhesion_relaxed_surfaces",
       n_interfaces=2,
   )
   references = calm.evaluate_reference_energies(
       relaxation,
       convention=convention,
       potential=potential,
       reference_vacuum=8.0,
       surface_relaxation=calm.RelaxSettings(fmax=0.03, steps=500, relax_cell=False),
   )
   thermodynamic = calm.derive_interfacial_energy(raw, references, convention=convention)
   print(thermodynamic.value_eV_per_A2, thermodynamic.value_J_per_m2)

To test convergence with vacuum, reuse the same interface and raw energy. Recalculate the references and derived quantity at each padding. Inspect ``references.reference_a.vacuum_padding_A`` and ``references.reference_b.vacuum_padding_A`` to check the values applied at cleavage.

The raw result and references must use compatible calculator identities and target structure. Missing, failed, unconverged, or incompatible references must stop derivation; do not combine energies from different calculators or incompatible structures.

.. _sec-relaxation-optional-snapshot-persistence:

Optional snapshot persistence
-----------------------------

.. code-block:: python

   with calm.open_project("cu-ni-emt.calm", potential=potential) as project:
       for name, result in (("relaxation", relaxation), ("raw-energy", raw),
                            ("references", references), ("adhesion", thermodynamic)):
           project.save(result, name=name)

Use a new name for changed structures, settings or reference conventions. Use a separate project for a different potential. Legacy project databases are unsupported and are not migrated or modified; rerun from retained inputs into a new project.

The periodic interface is normalized by its in-plane area and declared number of equivalent interfaces. ASE structures use row cell vectors; CALM's mathematical cell conventions use columns. See :doc:`units and conventions <units>`.

Function reference
------------------

.. py:calm-function:: calm.relax_interface

   Optimize an interface and report convergence and the terminal geometry. See :ref:`parameters and return type <sec-energy-api-relax-interface>`.

.. py:calm-function:: calm.evaluate_energy

   Calculate the total energy in eV for a single configuration. See :ref:`parameters and return type <sec-energy-api-evaluate-energy>`.
