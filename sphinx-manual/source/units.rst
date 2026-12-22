Units and conventions reference
===============================

Start with :doc:`Definitions and conventions <conventions>` for the basis and strain equations. This page collects the exact units, axis choices, signs and normalization used by CALM results.

Lengths are in ångströms, energies in electronvolts and strains in dimensionless logarithmic units. Field names such as ``area_A2`` give the unit explicitly.

.. _sec-units-units:

Units
-----

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Quantity
     - Unit or convention
   * - Cartesian length, slab thickness, contact gaps, isolated-surface vacuum, and cell-vector magnitude
     - Å
   * - Area
     - Å²
   * - Volume
     - Å³
   * - Total energy
     - eV
   * - Energy per formula unit
     - eV per formula unit
   * - Force and force-convergence threshold
     - eV/Å
   * - Energy per area
     - eV/Å², with J/m² supplied as a secondary representation where supported
   * - Strain
     - Dimensionless natural logarithmic strain
   * - Strain-partition coordinate
     - Dimensionless ``alpha`` in ``[0, 1]``
   * - Registry translation
     - Fractional coordinates of the final common in-plane cell, reduced periodically to ``[0, 1)``
   * - Fractional atomic position
     - Fraction of the corresponding cell vectors
   * - Miller orientation
     - Integer triplet ``(h, k, l)``

The energy-per-area conversion used by CALM is

.. math::

   1\ \mathrm{eV/\text{\AA}^2}=16.02176634\ \mathrm{J/m^2}.

.. _sec-units-basis-vector-layout:

Basis-vector layout
-------------------

CALM stores basis vectors as **columns** in the equations used throughout this manual. This is the canonical basis-vector convention for the documentation. For example,

.. math::

   \mathbf A=
   \begin{bmatrix}
   \mathbf a_1 & \mathbf a_2 & \mathbf a_3
   \end{bmatrix}.

ASE stores the same cell vectors as rows in ``atoms.cell.array``. Transposing between these layouts changes the array convention; it does not rotate, stretch, or shear the crystal.

Shape comparisons may identify reflected lattice bases. Rotations used to place atoms must be orthogonal with determinant +1. A signed basis change can restore a right-handed cell while leaving a motif mirrored. CALM rejects such physical placements.

.. _sec-units-surface-and-interface-axes:

Surface and interface axes
--------------------------

:ref:`Recover the crystal directions <sec-derivation-recover-crystal-directions>` using the :ref:`surface <sec-results-surface>` transforms and :ref:`candidate <sec-results-interfacecandidate>` rotations for the chosen :ref:`interface <sec-results-interface>`.

The first two cell vectors span the surface plane. Their cross product defines the positive stacking normal. In generated slabs and built bicrystals the third vector is parallel to this normal. The two in-plane vectors need not be perpendicular to each other.

``Surface.to_ase()`` returns a slab with ``pbc=(True, True, True)``, including when the cell contains vacuum. POSCAR stores the full periodic cell and has no per-axis PBC flags. In ``calm.generate_surfaces``, positive ``vacuum`` specifies padding in Å **per side**. For example, ``vacuum=5`` gives ``surface.vacuum_per_side == 5`` and a total normal gap (``surface.vacuum``) of 10 Å between the outermost atom planes of successive images. With ``vacuum=0``, CALM keeps the normal height of the selected bulk repeat. The outermost planes can still be separated by a natural interlayer spacing across the boundary. The bicrystal builder sets both contact distances from ``gap`` and ``periodic_gap``, independently of this spacing.

For isolated surface energies, ``evaluate_reference_energies(reference_vacuum=...)`` sets the padding per side in Å at cleavage. The default is 10 Å per side regardless of the value passed to ``generate_surfaces``.

For in-plane vectors :math:`\mathbf a` and :math:`\mathbf b`, the realized interface area is

.. math::

   A=\|\mathbf a\times\mathbf b\|.

Inside the cell A’s **top** face meets B’s **bottom** face. Across the boundary B’s top meets A’s bottom.

.. _sec-units-fractional-coordinates-and-periodic-equivalence:

Fractional coordinates and periodic equivalence
-----------------------------------------------

Fractional coordinates are coefficients of the current cell vectors. A registry coordinate

.. math::

   \mathbf q=(q_1,q_2)^{\mathsf T}

represents the Cartesian translation :math:`\mathbf t=\mathbf X\mathbf q` in the final common cell :math:`\mathbf X`. Adding an integer pair produces the same periodic registry. CALM therefore reports registry coordinates in a representative interval such as ``[0, 1)``.

.. _sec-units-strain-convention:

Strain convention
-----------------

CALM reports principal logarithmic, or Hencky, strains. If :math:`\mu_i` are the eigenvalues of the relative metric, the principal strains are

.. math::

   \varepsilon_i=\frac12\ln\mu_i.

These values are dimensionless. A reported value of ``0.02`` means a logarithmic strain of 0.02; it is not stored as the percentage ``2``.

``max_principal_strain`` limits the largest absolute principal strain admitted by an interface search. Other mismatch fields combine the principal strains as described in :doc:`Coherent matching, strain, and Pareto selection <strain>`.

.. _sec-units-strain-partition:

Strain partition
----------------

The partition coordinate satisfies

.. math::

   0\le\alpha\le1.

The endpoint meanings are:

* ``alpha = 0``: side A has zero in-plane stretch;
* ``alpha = 1``: side B has zero in-plane stretch;
* intermediate values share the coherent mismatch.

These values select the partition when ``strain_partition="both"``. For a one-sided build, the named side receives the mismatch: ``"a"`` uses effective α = 1 and ``"b"`` uses effective α = 0. The midpoint is geometric. It is not automatically the elastic-energy minimum.

.. _sec-units-raw-and-derived-energy-quantities:

Raw and derived energy quantities
---------------------------------

A calculator energy is stored as a total energy in eV. CALM does not reinterpret that number as an interface energy.

A derived interfacial quantity additionally requires:

* one explicit ``EnergyConvention.formula``;
* a normalization area selected by ``area_source``;
* an exact positive ``n_interfaces``; and
* compatible reference energies.

The public ``area_source`` values are:

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Value
     - Meaning
   * - ``authoritative_interface_area``
     - Use the realized atomistic interface cell
   * - ``prototype_interface_area``
     - Area of the search prototype. Unsupported for standalone two-contact reference calculations

.. _sec-units-interface-multiplicity:

Interface multiplicity
----------------------

The standalone bicrystal reference calculations require ``n_interfaces=2`` and the realized interface area. The denominator is twice the area of the shared in-plane cell. The result averages over the two contacts, which can differ in chemistry and spacing.

.. _sec-units-formula-units-and-composition:

Formula units and composition
-----------------------------

Bulk-reference energies are expressed per reduced chemical formula unit where the selected convention requires them. Formula-unit counts must be exact integers for the supported strained-bulk workflow. CALM does not infer non-stoichiometric reservoir chemical potentials.

.. _sec-units-related-workflow:

Related workflow
----------------

* :doc:`Materials <materials>` explains cell and periodicity checks.
* :doc:`Surfaces and terminations <surfaces>` applies the surface-axis and contact-face conventions.
* :doc:`Coherent matching, strain, and Pareto selection <strain>` defines CALM's strain measures.
* :doc:`Strain partitioning <partition>` defines ``alpha``. See :doc:`Periodic contacts and registry <registry>` for fractional translations.
* :doc:`Relaxation, energy, and reference conventions <energies>` defines the supported derived quantities.
* :doc:`Inputs and settings <inputs>` gives the exact public fields and defaults.
