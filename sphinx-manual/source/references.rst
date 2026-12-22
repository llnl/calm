Energy reference calculations
=============================

**Choose the endpoints**
   Use strained bulks for excess energy, frozen slabs for separation, or relaxed slabs for adhesion. :doc:`Interfacial energy and adhesion <energies>`.

**Set normalization**
   For the supported periodic bicrystal, use twice the realized in-plane area. The result averages the two contacts, including when their chemistry differs. :ref:`Area and multiplicity <sec-energies-area-and-multiplicity>`.

**Calculate and derive**
   Evaluate the reference states and check them against the target before subtracting. :ref:`EnergyConvention <sec-energy-api-energyconvention>`.

Choose the :doc:`physical reference state <energies>` before calculating a derived interfacial quantity.

.. _sec-references-calculating-compatible-references:

Calculating compatible references
---------------------------------

The standalone ``evaluate_reference_energies()`` and ``derive_interfacial_energy()`` operations support strained-bulk excess, work of separation, and work of adhesion. Strained-bulk references use the target deformation and unrelaxed scaled positions. Surface references use the exact target A/B atom blocks and preserve their in-plane cells and intrablock geometry at cleavage. Adhesion also requires converged fixed-cell relaxation of the target interface and each isolated slab.

Each isolated reference cell starts with height :math:`h + 2v`, where :math:`h` is the atomic span projected onto the interface normal and :math:`v` is ``reference_vacuum`` in Å. A single atomic plane has zero span and a finite cell height of :math:`2v`. The default is 10 Å per side, independent of the original surface padding and the interface gaps. For manually supplied surface references, declare the actual padding for A and B in that order in ``ManualReferenceEvidence.vacuum_padding_A``.

A positive work of separation means the cleaved slabs have a higher combined energy than the joined cell. For the strained-bulk excess the subtraction runs in the other direction. Keep the same calculator, composition and cell constraints throughout each comparison.

``calm.relax_interface()`` returns the starting model, settings, calculator evidence, terminal structure, status, and convergence diagnostics. Use ``calm.evaluate_energy()`` for a raw total energy. Reference evaluation and ``calm.derive_interfacial_energy()`` combine raw results with an explicit ``EnergyConvention`` and compatible references. The formula identifiers select the following quantities.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Formula identifier
     - Quantity
   * - ``interface_excess_strained_bulk``
     - interface excess energy
   * - ``work_of_separation_unrelaxed_surfaces``
     - unrelaxed work of separation
   * - ``work_of_adhesion_relaxed_surfaces``
     - relaxed-surface work of adhesion

``EnergyConvention.reference_capability()`` describes the required reference kinds, calculated-reference support, and current limitations for the selected formula.

For ``work_of_adhesion_relaxed_surfaces``, CALM constructs two isolated blocks from the selected fixed-cell relaxed interface and relaxes each at fixed cell. CALM verifies calculator identity, atom membership, cell and area compatibility before deriving the quantity. The recorded ``vacuum_padding_A`` is the per-side padding applied at cleavage. The cell height stays fixed as the ions move. Slab thickness and the space between periodic images may change during relaxation.

.. _sec-references-limits-of-the-comparison:

Limits of the comparison
------------------------

The standalone surface workflows require a fixed cell. If a calculation fails, a required relaxation does not converge or a reference is incompatible, report the derived result as unavailable. For manual inputs, supply the target, actual reference geometries and calculator details with ``ManualReferenceEvidence``.

Supply finite real numbers for each manual energy, in eV per formula unit
for bulk or eV per isolated slab for surfaces. CALM rejects Boolean flags,
including those retained in older declarations. If a parser already converted
a flag to numeric zero or one, check the original output. The stored number
alone cannot reveal that conversion.

Geometric rank predicts neither adhesion nor the equilibrium termination. Convergence of one local relaxation does not prove global stability. Check slab thickness, lateral size, vacuum and interactions between the two contacts. The strained-bulk subtraction requires integer formula-unit counts. The formulas omit chemical-potential reservoirs and finite-temperature free-energy contributions.

See :doc:`relaxation and energy evaluation <relaxation>` for the calculation sequence and :doc:`calculator support <calculators>` for model requirements.

.. _sec-references-references:

References
----------

* Y. Lysogorskiy, A. Bochkarev, and R. Drautz, “Graph atomic cluster expansion for foundational machine learning interatomic potentials,” *npj Computational Materials* **12**, 114 (2026), `doi:10.1038/s41524-026-01979-1 <https://doi.org/10.1038/s41524-026-01979-1>`__.
* M. W. Finnis, “The theory of metal–ceramic interfaces,” *Journal of Physics: Condensed Matter* **8**, 5811–5836 (1996), `doi:10.1088/0953-8984/8/32/003 <https://doi.org/10.1088/0953-8984/8/32/003>`__.
* I. G. Batyrev, A. Alavi, and M. W. Finnis, “Equilibrium and adhesion of Nb/sapphire: The effect of oxygen partial pressure,” *Physical Review B* **62**, 4698 (2000), `doi:10.1103/PhysRevB.62.4698 <https://doi.org/10.1103/PhysRevB.62.4698>`__.
* A. H. Larsen *et al.*, “The Atomic Simulation Environment—A Python library for working with atoms,” *Journal of Physics: Condensed Matter* **29**, 273002 (2017), `doi:10.1088/1361-648X/aa680e <https://doi.org/10.1088/1361-648X/aa680e>`__.

Function reference
------------------

.. py:calm-function:: calm.evaluate_reference_energies

   Calculate the reference states specified by the energy convention. See :ref:`parameters and return type <sec-energy-api-evaluate-reference-energies>`.

.. py:calm-function:: calm.derive_interfacial_energy

   Combine a raw total and its compatible reference energies using the specified area and contact count. See :ref:`parameters and return type <sec-energy-api-derive-interfacial-energy>`.
