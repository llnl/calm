Interfacial energy and adhesion
===============================

For runnable examples, compare :ref:`adhesion and interfacial energy for the same 28-atom cell <sec-cu-ni-interfacial-energy>` or follow :doc:`the Cu/Ni adhesion calculation <adhesion>`. The API entry for :ref:`EnergyConvention <sec-energy-api-energyconvention>` lists the corresponding inputs or result fields.

The total energy belongs to the entire periodic bicrystal. An interfacial quantity measures the energy difference between that cell and a specified reference containing the same atoms.

In the :ref:`88-atom cell <sec-registry-two-gaps-per-repeat>`, oxygen faces LiF inside the repeat and lithium faces LiF across its boundary. Sliding Li₂O changes both contacts. Adding a whole common translation restores the arrangement at both. Even a complete :ref:`registry scan <sec-landscapes-registry-energy-landscapes>` measures their combined response. It cannot isolate the binding of the oxygen plane.

.. _sec-energies-choose-a-reference-state:

Choose a reference state
------------------------

A raw total energy is not an interface energy. Start with the :ref:`unrelaxed square <sec-derivation-share-the-strain-and-stack-the-slabs>` at :math:`\alpha=0.5` and zero translation. Choose which physical process the energy difference represents. First work out the composition, strain and area for each one. The :ref:`Cu/Ni example <sec-energies-a-calculated-energy-cycle>` evaluates three complete reference cycles for a different system.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Quantity
     - Reference for the same atoms
     - Difference
   * - Interface excess energy
     - Two coherently strained bulks
     - Joined minus bulk
   * - Unrelaxed work of separation
     - Two freshly cleaved slabs
     - Cleaved minus joined
   * - Relaxed work of adhesion
     - Two independently relaxed slabs
     - Relaxed slabs minus relaxed joined cell

The unrelaxed formula freezes each block as it appears in the selected joined structure, including displacements already present at cleavage. Reconstructing the parent terminations in the common in-plane cell gives a different reference. CALM has no separate formula for that reconstruction.

Relaxed adhesion requires a converged fixed-cell target and converged fixed-cell isolated slabs. Each retains the in-plane cell and has its own fixed height h + 2p at cleavage. Here h is that block’s occupied span and p is the reference padding per face, 10 Å by default and 8 Å in the Cu/Ni tutorial. The relaxed work of separation has the same sign for identical endpoints, constraints and normalization. Positive work is the cost of separating the joined state, or the energy released on reversing the comparison.

Both contacts contribute to the periodic energy. Dividing by 2A gives their mean even when the terminations differ. In a one-contact cell with outer surfaces, strained-bulk subtraction retains the free-surface contributions. Changing the denominator alone cannot isolate the internal contact.

Use total energies in eV from the same calculator and settings. A positive excess places the joined cell above its strained bulks. A positive separation work means that cleavage costs energy. Positive adhesion means that joining lowers the energy relative to the relaxed free slabs under the stated constraints. These are different tests.

.. _sec-energies-count-formula-units-on-each-side:

Count formula units on each side
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Use the atom membership of ``interface``. Lithium occurs on both sides, so the total lithium count alone cannot assign atoms to a reference.

.. code-block:: python

   atoms = interface.to_ase()
   for indices in (interface.side_a_indices, interface.side_b_indices):
       counts = atoms[list(indices)].symbols.formula.count()
       print(sorted(counts.items()))
   print(f"{interface.area_A2:.4f}", f"{2 * interface.area_A2:.4f}")

.. code-block:: text

   [('F', 20), ('Li', 20)]
   [('Li', 32), ('O', 16)]
   42.4922 84.9844

Side A contains 20 LiF formula units and side B contains 16 Li₂O. These account for all :math:`20+2(16)=52` Li atoms. The conventional cells from the :ref:`surface construction <sec-planes-the-100-square-in-both-crystals>` contain four formula units each. Their strained total energies must therefore enter the subtraction with coefficients :math:`20/4=5` and :math:`16/4=4`. These numbers happen to equal the surface indices because we chose four stacking steps. Doubling the slab thickness at the same indices would double the formula-unit counts.

.. _sec-energies-relaxation-and-convergence:

Relaxation and convergence
--------------------------

The built square has an in-plane edge of 6.5186 Å and two initial gaps of 1.5 Å. In a fixed-cell relaxation, the cell :math:`C_0` stays fixed while the atoms move. The two gaps can therefore evolve independently of their initial equality. The force on site :math:`i` and one common convergence diagnostic are

.. math::

   \begin{aligned}
   \mathbf F_i&=-\nabla_{\mathbf r_i} E(\mathbf R,C_0),\\
   f_{\max}&=\max_i\|\mathbf F_i\|_2.
   \end{aligned}

A small energy change between steps can coexist with a large force on one contact atom. Check the declared stopping rule, final forces in eV/Å and termination reason. Reaching an iteration limit alone gives no evidence of force convergence. Use the actual converged coordinates for both the joined energy and any subsequent cleavage.

.. _sec-energies-area-and-multiplicity:

Area and multiplicity
---------------------

Use the same calculator protocol for the joined cell and the references. Total energies depend on the elements, the number of atoms, strain, cell and electronic or magnetic state.

Let :math:`\mathbf a,\mathbf b` be the common in-plane vectors in Å and :math:`n_{\mathrm{int}}` the number of contacts in the repeat. The area of one contact in Å² is

.. math::

   A=\|\mathbf a\times\mathbf b\|,

using the realized cell. The standalone two-contact calculations require ``area_source="authoritative_interface_area"`` and ``n_interfaces=2``. Thus :math:`n_{\mathrm{int}}A=2A`. This yields a mean over the two contacts. In the LiF/Li₂O cell one contact exposes oxygen and the other lithium, so the mean cannot be assigned to either individual contact.

For the square, :math:`2A=84.9844` Å². If two noninteracting contacts had excesses :math:`\gamma_{\rm O}` and :math:`\gamma_{\rm Li}`, the cell excess would be :math:`A\gamma_{\rm O}+A\gamma_{\rm Li}`. A single total supplies one equation for two unknowns. At finite thickness the two contacts can also interact. Equal gaps do not resolve either ambiguity.

.. _sec-energies-three-energy-differences:

Three energy differences
------------------------

.. _sec-energies-strained-bulk-interface-excess-energy:

Strained-bulk interface excess energy
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Write :math:`E_{\mathrm{int}}` for the total of the joined repeat. For compatible strained-bulk reference energies per formula unit :math:`\mu_A` and :math:`\mu_B` and formula-unit counts :math:`n_A` and :math:`n_B`,

.. math::

   \gamma_{\mathrm{sb}}
   =
   \frac{
   E_{\mathrm{int}}-n_A\mu_A-n_B\mu_B
   }{n_{\mathrm{int}}A}.

The reference deformation must include the strain already present in the target. If :math:`Q_i` takes the aligned slab axes back to conventional Cartesian axes, the deformation in those axes is :math:`Q_i F_i^{\rm total} Q_i^{\mathsf T}`. CALM applies it to the conventional bulk cell and holds the fractional coordinates fixed.

For the :ref:`midpoint square <sec-partition-why-the-midpoint-is-geometric>` the normal is the first conventional axis. Its length is unchanged. Both in-plane lengths scale by :math:`e^{+0.009578}` for LiF and :math:`e^{-0.009578}` for Li₂O. Write :math:`E_A^{c},E_B^{c}` for the resulting **whole conventional cell** totals in eV. In this example,

.. math::

   \gamma_{\mathrm{sb}}=
   \frac{E_{\mathrm{int}}-5E_A^c-4E_B^c}{84.9844\ \mathrm{\mathring A}^2}.

Use the full precision of ``interface.area_A2`` in calculations. A 1 eV change in the numerator corresponds to 0.18853 J/m² here. This conversion factor says nothing about the actual sign or magnitude of the excess.

The :ref:`rectangle <sec-partition-same-area-different-atomic-arrangements>` has the same counts and denominator, but different directional strains. Reusing the square's bulk totals would include a change in bulk strain energy in the comparison. By contrast, translating the square at fixed strain leaves the bulk references unchanged. For two such registries the difference in mean excess is simply :math:`[E_{\mathrm{int}}(q')-E_{\mathrm{int}}(q)]/(2A)`.

.. _sec-energies-unrelaxed-work-of-separation:

Unrelaxed work of separation
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Separate A and B without relaxing the newly exposed faces. Write :math:`E_i^{\mathrm{surf,unrel}}` for the resulting isolated total of slab :math:`i`, retaining its coordinates at cleavage. The work per area is

.. math::

   W_{\mathrm{sep}}^{\mathrm{unrel}}
   =
   \frac{
   E_A^{\mathrm{surf,unrel}}
   +E_B^{\mathrm{surf,unrel}}
   -E_{\mathrm{int}}
   }{n_{\mathrm{int}}A}.

Cleavage breaks both contacts and exposes four faces. The two isolated slab totals already include all four. The area opened is :math:`2A`. With 10 Å padding on each side, the **as-built** LiF and Li₂O blocks would occupy isolated cells of heights 26.1251 and 28.1440 Å. For a relaxed target, recompute the two spans at cleavage.

.. _sec-energies-relaxed-work-of-adhesion:

Relaxed work of adhesion
^^^^^^^^^^^^^^^^^^^^^^^^

Start with a relaxed joined cell of energy :math:`E_{\mathrm{int}}^{\mathrm{rel}}`. After cleavage, relax each isolated slab independently at fixed cell, giving totals :math:`E_i^{\mathrm{surf,rel}}`. The work per area is

.. math::

   W_{\mathrm{ad}}^{\mathrm{rel}}
   =
   \frac{
   E_A^{\mathrm{surf,rel}}
   +E_B^{\mathrm{surf,rel}}
   -E_{\mathrm{int}}^{\mathrm{rel}}
   }{n_{\mathrm{int}}A}.

Here both isolated slabs relax in their own fixed cells. If we start both separation and adhesion from the **same relaxed joined cell**, its energy cancels in the difference,

.. math::

   \begin{aligned}
   W_{\mathrm{sep}}^{\mathrm{unrel}}-W_{\mathrm{ad}}^{\mathrm{rel}}
   &=\frac{\Delta E_A+\Delta E_B}{2A},\\
   \Delta E_i&=E_i^u-E_i^r,
   \end{aligned}

where :math:`u` and :math:`r` denote freshly cleaved and relaxed slabs. This isolates the energy released by relaxing the two free slabs.

CALM reports energy densities in eV/Å² and, where provided, J/m² using

.. math::

   1\ \mathrm{eV/\mathring A^2}
   =
   16.02176634\ \mathrm{J/m^2}.

.. _sec-energies-a-calculated-energy-cycle:

A calculated energy cycle
^^^^^^^^^^^^^^^^^^^^^^^^^

For actual energies we use the :doc:`Cu/Ni tutorial <adhesion>` with ASE EMT. It evaluates adhesion. We also evaluated strained bulk and frozen cleavage on the same relaxed Cu/Ni target with that calculator. The following totals and areas apply to Cu(100)/Ni(100). The :ref:`numbered lessons <sec-cu-ni-interfacial-energy>` use Cu(100)/Ni(110) and a different area.

.. figure:: _static/figures/understand/cu-ni-reference-states.svg
   :alt: The relaxed joined Cu/Ni cell is compared with strained bulk Cu and Ni, freshly cleaved slabs and independently relaxed slabs. Both slabs contract upon relaxation.
   :target: _static/figures/understand/cu-ni-reference-states.svg
   :width: 580px

   The upper left shows conventional cells with boundary images. Half the energy of each four-atom conventional cell accounts for two Cu and two Ni atoms in total. The other views show three in-plane repeats and omit vacuum. Labels in Å give the spans between atomic planes. All energies refer to one Cu₂Ni₂ composition.

Read the upper row from the strained bulks to the joined cell for the excess energy. Starting instead at the joined cell, cleavage preserves the Cu and Ni plane spacings in the lower left. Allowing the free surfaces to relax gives the reference on the lower right. For each pair of slabs, subtract the same joined energy from the sum of their energies.

.. figure:: _static/figures/understand/interface-energy-reference-cycles.svg
   :alt: On a common energy scale, strained bulk lies below the joined Cu/Ni cell. Cleaved and relaxed slabs lie above it. The mean excess, separation and adhesion are 0.9187, 2.2273 and 2.0207 J/m².
   :target: _static/figures/understand/interface-energy-reference-cycles.svg
   :width: 580px

   Each arrow runs from the energy being subtracted to the other energy. Divide its interval by twice the contact area, then convert to J/m². The dashed line marks the same relaxed Cu/Ni cell in every row. Values use unrounded totals and average the two contacts.

The bulk energies cover two Cu and two Ni atoms. Each cleaved slab has 8 Å of vacuum per side at cleavage. Relaxation lowers their combined energy by 0.1598 eV. Dividing by :math:`2(6.1952)` Å² and converting units gives :math:`0.2066` J/m², the difference between 2.2273 and 2.0207 J/m². The thin slabs illustrate the arithmetic. Converged material predictions would require separate tests.
