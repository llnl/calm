LiF and Li₂O worked derivation
==============================

The primitive surface spacings of LiF(100) and Li₂O(100) differ by about 14%. This worked derivation shows how a rotated square of five LiF surface cells nearly coincides with four Li₂O cells and how the remaining mismatch is shared in an 88-atom bicrystal.

The :download:`standalone script <../examples/derivation.py>` reproduces the six calculations below.

The key comparison is between **edge lengths**. For primitive square edges :math:`s_A` and :math:`s_B`, the larger squares have edges :math:`\sqrt{5}\,s_A` and :math:`2s_B`. Their ratio is closer to one in both in-plane directions. The derivation separates three operations: cutting the slabs, finding two nearly matching in-plane repeats, and deforming and stacking the slabs to make one periodic cell.

The numerical checks use the inputs and bounds of the :doc:`first tutorial <first-interface>`. To reproduce them after :doc:`installing CALM <install>`, run the Python blocks in order in one session. They need neither a project nor a calculator.

.. _sec-derivation-cut-the-two-crystals:

Cut the two crystals
--------------------

The conventional cubic cells have edge lengths of 4.0834 Å for LiF and 4.6537 Å for Li₂O. In both crystals the first cell vector points along the normal to (100). CALM turns that normal upright in the slab frame.

.. code-block:: python

   import calm

   lif = calm.tutorial_structure("lif")
   oxide = calm.tutorial_structure("li2o")
   a = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4).one(
       termination_top="LiF", termination_shift=0
   )
   b = calm.generate_surfaces(oxide, miller=(1, 0, 0), layers=4).one(
       termination_bottom="O", termination_shift=1
   )

   for slab in (a, b):
       print(slab.n_atoms, slab.termination_bottom, slab.termination_top,
             round(slab.thickness, 3))

.. code-block:: text

   8 LiF LiF 6.125
   12 O Li₂ 8.144

Read each row from bottom to top. The last number is the distance in Å between the outermost atomic planes. Four stacking steps produce four mixed planes in LiF and eight alternating planes in Li₂O. The oxygen plane at the bottom of B will meet the mixed plane at the top of A. Choosing shift 0 on B would put lithium there instead.

.. figure:: _static/figures/understand/surface-construction-workflow.svg
   :alt: Two cuts of the same Li₂O(100) crystal reverse which planes appear at the bottom and top of the slab.
   :target: _static/figures/understand/surface-construction-workflow.svg
   :width: 580px

   Compare the outermost planes. Shift 0 puts lithium at the bottom and shift 1 puts oxygen there. Both cuts retain the same in-plane lattice. The example uses shift 1 so the interior contact meets oxygen. Each shaded Li₂O cut contains eight planes in four stacking steps. Li₂ denotes two Li per primitive surface cell in that plane. Shift 1 puts O against A’s top and Li against the next A bottom.

The :doc:`surface construction <planes>` also finds two independent translations in the plane. In these cubic crystals, each translation runs along half a face diagonal. For a cubic edge :math:`a_0`, its length is :math:`a_0/\sqrt{2}`. The two surface squares therefore have edges of 2.8874 and 3.2907 Å. The latter is 14% longer. The corresponding logarithmic strain is :math:`\ln(3.2907/2.8874)\approx0.131`.

.. _sec-derivation-how-the-search-works:

How the search works
--------------------

Allow the one-to-one pairing to compete with larger repeats. An index limit of 12 lets each crystal contribute up to 12 primitive surface cells. The strain limit of 0.15 admits the small, highly mismatched pair so we can see what a larger model buys us.

.. code-block:: python

   search = calm.search_interfaces(
       a, b, max_principal_strain=0.15, max_supercell_index=12,
       max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
   )
   print(search.n_admitted, search.n_retained, len(search.pareto))
   match = search.top(1)[0]
   print(match.k_a, match.k_b, match.n_atoms_estimate)

.. code-block:: text

   60 60 2
   5 4 88

CALM admitted 60 distinct matches and returned all 60. Two lie on the :ref:`Pareto front <sec-ranking-pareto-dominance>`. The first by score uses five LiF cells and four Li₂O cells. Here is how those integers become a pair of squares.

.. _sec-derivation-enumerate-the-possible-repeats:

Enumerate the possible repeats
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

A surface cell has infinitely many choices of basis. CALM enumerates each sublattice once in :ref:`Hermite normal form <sec-supercells-enumerating-sublattices>`. With vectors as columns, the matrices at index :math:`k` have the form

.. math::

   \begin{gathered}
   H=\begin{pmatrix}p&r\\0&q\end{pmatrix},\qquad pq=k,\\
   p,q>0,\quad 0\le r<p.
   \end{gathered}

At index five, :math:`p=1` gives one choice and :math:`p=5` gives five more. At index four, :math:`p=1,2,4` give seven choices in total. Across indices 1 through 12 there are 127 forms per side before accounting for symmetry. The :ref:`area test <sec-enumeration-finite-enumeration>` alone cuts the 16,129 possible pairs down to 6,632.

The selected match records the following representatives. You can inspect them without rerunning the search.

.. code-block:: python

   source = match.source_provenance
   print(source["representative_source_H_A"])
   print(source["representative_source_H_B"])
   print(source["source_index_pairs"])

.. code-block:: text

   [[5, 2], [0, 1]]
   [[2, 0], [0, 2]]
   [[5, 4], [10, 8]]

The first two lines give the integer matrices for the selected LiF and Li₂O repeats, respectively. The last line lists two source index pairs, (5,4) and (10,8), among 32 descriptions of the selected square match. The 10∶8 pair repeats the 5∶4 cell twice. CALM removes the shared repetition and compares symmetry-equivalent pairs only once when counting distinct matches.

.. _sec-derivation-why-five-cells-match-four:

Why five cells match four
-------------------------

Area alone cannot select the right patterns. A five-by-one rectangle and a tilted square can each contain five primitive LiF surface cells. First consider the rectangle. The short edge is only 2.8874 Å. The shortest nonzero translation of the selected Li₂O square is 6.5813 Å. Pairing that LiF edge with **any** translation of this Li₂O square would exceed the 0.15 strain limit.

Now consider the LiF repeat with vectors :math:`(5,0)` and :math:`(2,1)`. The first LiF vector :math:`(5,0)` looks far too long. Keep the second vector :math:`(2,1)`, then subtract the first from twice the second to get :math:`(-1,2)`. This is the short basis found by Gauss reduction. Its vectors are perpendicular and both have length :math:`\sqrt{5}` in units of the LiF surface spacing. The lattice points have stayed fixed.

.. figure:: _static/figures/understand/lif-li2o-supercells.svg
   :alt: LiF has a tilted square spanning two grid intervals to the right and one up. On Li₂O a two-by-two square has nearly the same edge length.
   :target: _static/figures/understand/lif-li2o-supercells.svg
   :width: 580px

   Both surface grids have the same drawing scale. Gold rings follow the same sites. Starting at each dark dot, follow the two arrows to read the columns of the paired matrices. The first paired vectors turn onto +x. Every site turns with its cell. The lengths remain 6.4565 and 6.5813 Å until strain is applied.

The :doc:`matching algorithm <strain>` chooses which translations to pair. In this representative both Li₂O edges reverse, a half-turn that preserves handedness. The matrices used to build the model are

.. math::

   K_A=\begin{pmatrix}2&-1\\1&2\end{pmatrix},
   \qquad K_B=\begin{pmatrix}-2&0\\0&-2\end{pmatrix}.

CALM turns each slab and its repeat together until the first paired vector points along +x. LiF turns clockwise by 26.565° and Li₂O turns by 180° in their slab frames. The lengths remain :math:`L_A=6.4565` and :math:`L_B=6.5813` Å. Both principal strains are therefore :math:`\ln(L_B/L_A)\approx0.01916` using the unrounded lengths. This shortcut works because the cells are square. Equal areas alone can hide a :ref:`large shear <sec-strain-principal-logarithmic-strains>`. For an example from this same search, the :doc:`oblique 136-atom pair <oblique>` has two closely matched edge lengths and an 11.31° change in the angle between them. :ref:`Compare the two cells as they share the strain <sec-oblique-compare-the-square-and-oblique-cells>`, then :ref:`slide the oxide across each contact <sec-oblique-move-the-oxide-across-both-cells>`.

Compare the two nondominated candidates directly.

.. code-block:: python

   for pair in sorted(search.pareto, key=lambda c: c.n_atoms_estimate):
       print(pair.n_atoms_estimate, f"{pair.max_principal_strain:.5f}",
             f"{pair.score:.4f}")

.. code-block:: text

   20 0.13073 0.4358
   88 0.01916 0.2532

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Pairing
     - LiF area (Å²)
     - Li₂O area (Å²)
     - Max. abs. log strain
     - Atoms
     - Score
   * - 1 ∶ 1
     - 8.34
     - 10.83
     - 0.13073
     - 20
     - 0.4358
   * - 5 ∶ 4
     - 41.69
     - 43.31
     - 0.01916
     - 88
     - 0.2532

The smaller model costs fewer atoms. The larger model requires less strain. Both survive the Pareto comparison. With equal weight on normalized size and mismatch, the larger model has the lower :ref:`score <sec-ranking-ranking-and-retention>`. Its atom count is :math:`5\times8+4\times12=88`. A :ref:`second 88-atom match <sec-strain-two-ways-to-build-88-atoms>` uses two rectangles. It falls off the front because the square achieves a smaller mismatch for the same cost.

.. _sec-derivation-share-the-strain-and-stack-the-slabs:

Share the strain and stack the slabs
------------------------------------

Use the same selected occurrence. At ``alpha=0.5``, CALM chooses the :ref:`geometric midpoint <sec-partition-the-metric-path>`. For two squares the common edge is :math:`\sqrt{L_A L_B}=6.5186` Å. LiF stretches by a log strain of +0.00958 while Li₂O compresses by −0.00958. This fixes the two in-plane vectors; it does not set the separation between the slabs.

.. code-block:: python

   interface = match.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
   assert interface.candidate.occurrence_id == match.occurrence_id

   atoms = interface.to_ase()
   print(interface.stage, interface.n_atoms, round(interface.area_A2, 2))
   print(atoms.cell.lengths().round(4).tolist())
   print(interface.gap, interface.periodic_gap)

.. code-block:: text

   built 88 42.49
   [6.5186, 6.5186, 17.2691]
   1.5 1.5

.. figure:: _static/figures/tutorials/first-interface-contacts.svg
   :alt: Side view of the stacked slabs showing the oxygen contact inside the cell and the lithium contact across the boundary.
   :target: _static/figures/tutorials/first-interface-contacts.svg
   :width: 580px

   The stacking normal points up in both projections. The left view spans the interior gap and the right view spans the periodic gap. Each window shows four planes.

Measuring between the outermost planes of each slab gives 6.125 Å of LiF and 8.144 Å of Li₂O. The builder inserts one gap inside the repeat and another across its boundary. The resulting height is :math:`6.125+1.5+8.144+1.5=17.269` Å. The upper LiF block on the right belongs to the next repeat and contributes no additional atoms to the count.

Both gaps are 1.5 Å because ``periodic_gap`` defaults to ``gap``. At one contact LiF faces oxygen. At the other it faces lithium. The area of 42.49 Å² is the area of **one** contact.

.. _sec-derivation-recover-crystal-directions:

Recover crystal directions
^^^^^^^^^^^^^^^^^^^^^^^^^^

Let :math:`R_0` be the conventional-to-slab rotation and :math:`R` the candidate rotation extended along z. Before strain the first build direction in conventional axes is :math:`R_0^{\mathsf T}R^{\mathsf T}(1,0,0)^{\mathsf T}`. For the :ref:`square match <sec-derivation-how-the-search-works>` these cubic directions are LiF [0 1 3] and Li₂O [0 −1 −1].

.. code-block:: python

   import numpy as np

   match = interface.candidate
   for slab, rotation in ((match.surface_a, match.rotation_a), (match.surface_b, match.rotation_b)):
       R0 = np.asarray(slab.transforms["R_conv_to_slab"])
       R = np.eye(3)
       R[:2, :2] = rotation
       print((R0.T @ R.T @ [1., 0., 0.]).round(6).tolist())

.. code-block:: text

   [0.0, 0.316228, 0.948683]
   [0.0, -0.707107, -0.707107]

A physical construction shear :math:`D` moves the sites. Relabelling an integer basis or replacing a boundary vector alone does not. In aligned axes the total homogeneous deformation is :math:`F_t=F_{\rm int}RDR^{\mathsf T}`. A later cell deformation multiplies on the left. A material line follows :math:`v_b=F_t RR_0v_0`. Express the **current** line in conventional axes with :math:`R_0^{\mathsf T}R^{\mathsf T}v_b`. To recover its **parent**, first undo the deformation with :math:`F_t^{-1}`. Normals transform by inverse transpose. Ionic relaxation can also introduce nonaffine displacements.

For ASE row arrays a Cartesian map multiplies on the right by its transpose. Track corresponding periodic images and subtract the block translation when comparing positions. See :ref:`surface axes <sec-units-surface-and-interface-axes>`.

.. _sec-derivation-from-a-match-to-an-energy:

From a match to an energy
-------------------------

The positions in ``atoms`` are unrelaxed. The integer search establishes geometric compatibility. It cannot tell us whether this termination or :ref:`registry <sec-registry-registry-coordinates>` is energetically favored. :ref:`Slide the square and oblique cells across their GRACE energy maps <sec-landscapes-registry-energy-landscapes>` to compare changes in energy at fixed strain. Dividing by twice the area gives a mean over the two chemically distinct contacts.

To inspect the coordinates in a viewer, :ref:`export the first interface <sec-first-interface-build-and-export-one-candidate>`. For a calculation with a potential, see the :doc:`Cu/Ni example <adhesion>` and :ref:`energy references <sec-energies-a-calculated-energy-cycle>`. If the bulk contains molecular groups, check :doc:`bonds across the cut <molecular>` before matching. The :doc:`units and conventions <units>` and :doc:`Python API <api>` cover the coordinate layout and returned quantities.

.. _sec-derivation-explore-the-algorithms:

Related derivations
-------------------

The :doc:`Theory overview <overview>` connects the methods used here. For the optional Python checks in each chapter, the table lists the variables defined in this derivation.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Topic
     - Variables
   * - :ref:`Stacking steps and occupied planes <sec-planes-the-100-square-in-both-crystals>`
     - ``lif``, ``oxide``, ``a``, ``b``
   * - :ref:`Neighbor images at the oxygen termination <sec-molecular-which-lithium-neighbor-survives>`
     - ``oxide``, ``b``
   * - :ref:`Reduction of an index-five supercell <sec-supercells-enumerating-sublattices>`
     - ``match``
   * - :ref:`Two 88-atom correspondences with different strains <sec-strain-two-ways-to-build-88-atoms>`
     - ``a``, ``b``, ``search``, ``match``
   * - :ref:`Atomic arrangements at equal area <sec-partition-same-area-different-atomic-arrangements>`
     - ``search``, ``match``
   * - :doc:`Principal strain in an oblique cell <oblique>`
     - ``a``, ``b``, ``search``, ``match``
   * - :ref:`Formula-unit counts for bulk references <sec-energies-count-formula-units-on-each-side>`
     - ``interface``
