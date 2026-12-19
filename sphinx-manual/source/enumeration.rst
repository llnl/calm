Enumeration and equivalence
===========================

Run the first two blocks of the :doc:`worked derivation <derivation>` to define ``search`` and ``match`` for the count checks below.

The :download:`standalone script <../examples/enumeration.py>` includes the worked search and the correspondence counts.

Given two :doc:`surface supercells <supercells>`, the search enumerates correspondences within the specified :doc:`strain bound <strain>` and groups equivalent matches.

.. _sec-enumeration-which-pairs-the-search-tests:

Which pairs the search tests
----------------------------

.. _sec-enumeration-finite-enumeration:

Finite enumeration
^^^^^^^^^^^^^^^^^^

Search bounds apply to the source indices and conditioning of the reduced shapes. A symmetry group that passes a preliminary screen still requires tests of individual member pairs. CALM tests determinant +1 correspondences. After removing a shared repeat, it checks the primitive atom count and the mismatch of the construction cells. Completeness applies within these choices of slabs, symmetries and numerical bounds. Comparisons near a threshold depend on floating-point precision.

The :ref:`worked search <sec-derivation-how-the-search-works>` uses ``max_supercell_index=12`` and a strain limit of :math:`\eta=0.15`. At this index limit, :ref:`supercell enumeration <sec-supercells-enumerating-sublattices>` gives 127 forms per side. First consider only the two indices :math:`k_A,k_B`. Write :math:`A_A,A_B` for the two unstrained areas. Their ratio is the product of the stretches, so

.. math::

   \ln\frac{A_B}{A_A}
   =\ln\frac{k_B s_B^2}{k_A s_A^2}
   =\varepsilon_1+\varepsilon_2.

If both absolute strains are at most :math:`\eta`, the absolute sum is at most :math:`2\eta`. For :math:`k_A=5` the allowable B indices satisfy

.. math::

   5\frac{s_A^2}{s_B^2} e^{-0.30}\le k_B
   \le 5\frac{s_A^2}{s_B^2} e^{0.30}.

Only 3, 4 and 5 survive. Over the whole search, 40 of the :math:`12^2` index pairs pass this necessary test. Weighting each pair by the number of forms on each side leaves 6,632 of 16,129 possible HNF pairs. CALM can also skip groups of symmetry-related cells if their representative shapes admit no correspondence even when both orientations are allowed.

.. _sec-enumeration-which-vectors-can-be-paired:

Admissible vector pairings
^^^^^^^^^^^^^^^^^^^^^^^^^^

Let :math:`D_A,D_B` be the two :ref:`reduced supercell bases <sec-supercells-gauss-reduction-of-the-fourth-pattern>` in Å. Hold :math:`D_A` fixed. Every way to pair its columns with a basis of the same B sublattice has the form :math:`D_B V_B` with :math:`V_B` integer and unimodular. The search requires :math:`\det V_B=+1` for these right-handed bases. The paired bases are now :math:`S_A=D_A` and :math:`S_B=D_BV_B`. Write :math:`C_i=D_i^{\mathsf T}D_i` for the metrics before pairing. A coefficient vector :math:`v` then has squared length ratio

.. math::

   \rho(v)^2=\frac{v^{\mathsf T}V_B^{\mathsf T}C_B V_Bv}
   {v^{\mathsf T}C_Av},\qquad C_i=D_i^{\mathsf T}D_i.

Every nonzero :math:`v` must satisfy :math:`e^{-\eta}\le\rho(v)\le e^\eta`. Equivalently, using :math:`\preceq` for an inequality of quadratic forms,

.. math::

   e^{-2\eta}C_A\preceq V_B^{\mathsf T}C_B V_B\preceq e^{2\eta}C_A.

For unit coordinate vector :math:`e_j` and column :math:`u_j=V_Be_j` we can take :math:`v=e_j`. This confines :math:`u_j` to a band between two ellipses. To bound a component :math:`i`, write it as the dot product of :math:`C_B^{-1/2}e_i` and :math:`C_B^{1/2}u_j`. Cauchy–Schwarz gives a finite search box,

.. math::

   |(V_B)_{ij}|\le e^\eta\sqrt{(C_A)_{jj}(C_B^{-1})_{ii}}.

CALM enumerates integers inside these bounds with numerical slack, tests the column lengths and determinant, then checks both principal strains. If the required range exceeds a safety limit, ``calm.IncompleteSearchError`` distinguishes that failure from a completed search with zero matches.

For the square pair, :math:`C_A=5s_A^2I` and :math:`C_B=4s_B^2I`. The band reduces to :math:`0.7130\le u_j^{\mathsf T}u_j\le1.2991`. Its only integer squared length is 1. Each column has four choices, :math:`\pm e_1,\pm e_2`. Of the 16 ordered pairs, four have determinant +1. All four pass. Let :math:`N_A,N_B` be the reduced integer maps from the primitive nets, and :math:`K_A,K_B` the maps after pairing. Here :math:`N_A` has columns :math:`(2,1)^{\mathsf T},(-1,2)^{\mathsf T}` and :math:`N_B=2I`. The representative in ``match`` keeps :math:`K_A=N_A` and uses :math:`V_B=-I`, so its B matrix is :math:`K_B=N_B V_B=2I(-I)=-2I`. This half-turn accounts for the signs in the :ref:`worked example <sec-derivation-why-five-cells-match-four>`.

.. _sec-enumeration-when-the-column-tests-miss-shear:

When the column tests miss shear
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Consider the :doc:`shear example <strain>`. Start with two identical 2 by 3 Å rectangles. A column :math:`(a,b)` on B has squared length :math:`4a^2+9b^2` in Å². To pair it with an edge of length :math:`L` on A, its length must be between :math:`L e^{-\eta}` and :math:`L e^\eta`. Each integer point in the shaded band passes that test. Use :math:`L=2` Å for the first column and :math:`L=3` Å for the second.

.. raw:: html

   <figure class="calm-figure calm-steps">
   <p><a href="_static/figures/understand/coupled-common-cell.svg"><img alt="Integer column coordinates for two identical rectangular cells. At a strain limit of 0.30 there are two possible first columns and eight possible second columns." src="_static/figures/understand/coupled-common-cell.svg"/></a>
   </p>
   <figcaption>The horizontal coordinate is a and the vertical coordinate is b. The counts below use orientation-preserving maps before symmetry reduction. The two bands screen integer columns separately. Only complete pairs with determinant +1 and both principal strains within the limit pass.</figcaption>
   </figure>

Print and the linked SVG show the default state.

At :math:`\eta=0.30`, 16 pairs pass the column bounds. Six have determinant +1, but only two survive the full strain test. Raise the limit to 0.33. The same six pairs reach that test and now all six pass. The four newly admitted pairs shear the rectangle. The large limits here make the successive filters visible.

.. _sec-enumeration-which-matches-count-once:

Equivalent matches
------------------

Stack :math:`K_A` above :math:`K_B` to obtain a matrix :math:`M` with four rows and two columns. Every column now specifies one translation on **each** side. For the square,

.. math::

   M=\begin{pmatrix}
   2&-1\\1&2\\-2&0\\0&-2
   \end{pmatrix}.

.. _sec-enumeration-common-repetitions:

Common repetitions
^^^^^^^^^^^^^^^^^^

Multiplying :math:`M` on the right by :math:`R=\operatorname{diag}(2,1)` doubles the first translation on both slabs. The indices become 10 and 8. The paired deformation stays exactly the same, but building the unreduced cell would cost 176 atoms.

CALM recovers the full integer lattice in the rational span of the two columns (lattice saturation). For a rank-two matrix, the repeat index is the greatest common divisor of the absolute determinants of all six two-row submatrices. To see why, integer row and column operations with unimodular matrices preserve that gcd. Each new minor is an integer combination of the old ones, and the inverse operation gives the reverse inclusion. In Smith normal form only one minor survives, the product of the two diagonal entries, which is the index in the saturated lattice.

For :math:`M` the two block determinants 5 and 4 already force the gcd to be one. For :math:`MR` every minor doubles, so the gcd is two. Looking at the block determinants alone would not suffice in general. The mixed minors test whether the two repeats use the same directions.

.. _sec-enumeration-symmetry-of-the-ordered-pair:

Symmetry of the ordered pair
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

For saturated pairs the equivalence relation is

.. math::

   M'=\begin{pmatrix}W_A&0\\0&W_B\end{pmatrix} M U_c.

:math:`W_A,W_B` act independently by allowed symmetries of the decorated surfaces. :math:`U_c` is **one shared** unimodular change of basis. Changing only B can instead change the strains. The search keeps A and B ordered. ``surface_symmetry_mode="identity_only"`` disables nontrivial surface operations. Physical atom placement must preserve handedness.

A mirror preserving the decorated slab and positive normal can enter identification. Between positive-determinant descriptions both slab actions must have the same determinant sign. Two mirrors require a shared basis reversal. No motif is reflected during placement.

In this run, 1,392 accepted correspondences yield 1,024 distinct primitive matrices, 792 classes after shared basis changes and 60 matches after surface symmetry. The square alone accounts for 32 descriptions. You can check the counting against the search result.

.. code-block:: python

   print(search.n_accepted_correspondences, search.n_admitted, search.n_retained)
   print(match.source_provenance["source_count"], match.source_provenance["repeat_indices"])

.. code-block:: text

   1392 60 60
   32 [1, 2]

.. _sec-enumeration-equal-metrics-and-distinct-crystal-directions:

Equal metrics and distinct crystal directions
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Take two square nets with unit spacing and source maps

.. math::

   C_1=\begin{pmatrix}2&-1\\1&2\end{pmatrix},\qquad
   C_2=\begin{pmatrix}1&-2\\2&1\end{pmatrix}.

.. figure:: _static/figures/understand/square-coincidence.svg
   :alt: Every site coincides for the aligned pair. Turning B clockwise leaves one coincidence per five sites.
   :target: _static/figures/understand/square-coincidence.svg
   :width: 580px

   Both source cells have metric 5I and zero mismatch. With A fixed, the aligned pair repeats the primitive relationship five times. Placing B clockwise by 36.87° gives a distinct Σ5 relationship. The arrows track crystal directions before the final Cartesian alignment.

Stacking :math:`C_1` over itself gives absolute minors 5, 0, 5, 5, 0, 5. Stacking it over :math:`C_2` gives 5, 3, 4, 4, 3, 5. Both square source metrics are 5I. The six minors give repeat factors 5 and 1, leaving (1,1) and (5,5). For these columns :math:`C_2C_1^{-1}` maps A to B by +36.87°. With A fixed, placing B on A requires −36.87°. A symmetry-equivalent representative can have a different angle. For the Σ5 pairing the source first columns turn by −26.565° and −63.435° to reach +x. Even when the outlines coincide, the primitive directions differ by 36.87°.

.. _sec-enumeration-from-pairing-to-build:

From pairing to build
^^^^^^^^^^^^^^^^^^^^^

The correspondence :math:`V_B` acts on B alone. Stack :math:`N_A` above :math:`N_B V_B`, remove shared repetitions and identify equivalent descriptions as above. The canonical key identifies the class. Its columns need not be right-handed construction vectors.

CALM reduces the midpoint metric of the jointly primitive cells and applies one determinant +1 integer basis change to both blocks. This choice leaves the strain partition free. Take the maps and rotations from the same candidate.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Stage
     - Operation
     - Retained information
   * - Slab
     - Signed normal to +z, chosen shortest translation to +x
     - ``surface.transforms["R_conv_to_slab"]``
   * - Source
     - :math:`QPN`
     - ``source_provenance`` records the integer maps and correspondence
   * - Build
     - :math:`S_{i,0}=R_i P_i K_i`
     - ``supercell_a``, ``supercell_b`` and ``rotation_a``, ``rotation_b``
   * - Common cell
     - :math:`F_i S_{i,0}=X`
     - The in-plane ASE rows are :math:`X^{\mathsf T}`

The first **build** vector now points along +x. It can differ from the shortest source vector. The returned B map already includes the correspondence. Apply neither the source rotation nor the correspondence a second time. :ref:`Recover the original directions <sec-derivation-recover-crystal-directions>` or :ref:`calculate the aligned oblique bases <sec-oblique-what-the-edges-miss>`.
