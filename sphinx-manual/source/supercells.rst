Surface supercells and basis reduction
======================================

For a runnable example, see :doc:`the 88-atom search <matching>`. The API entry for :ref:`SearchSettings <sec-search-api-searchsettings>` lists the corresponding inputs or result fields.

A surface supercell specifies a larger repeat of the same lattice. Repeats with the same area and atom count can have different shapes and admit different matches.

Take the :ref:`primitive surface cells <sec-planes-count-the-occupied-planes>` from the :ref:`LiF/Li₂O example <sec-derivation-cut-the-two-crystals>`. In separate Cartesian frames aligned with the square edges, write :math:`I` for the two-dimensional identity and :math:`s_A,s_B` for the primitive edge lengths. Their square bases are :math:`s_A I` and :math:`s_B I`, with :math:`s_A=2.8874` Å and :math:`s_B=3.2907` Å. We will change the periodic translations while keeping the atomic spacings fixed.

Relabeling the same lattice, rotating the crystal and choosing a larger repeat leave the interatomic geometry unchanged. A nonrigid deformation changes lengths or angles. Only the last operation is strain.

.. _sec-supercells-which-changes-preserve-the-lattice:

Changes of basis, repeat and geometry
-------------------------------------

CALM stores basis vectors as columns. Let the in-plane basis be the column matrix

.. math::

   \mathbf S=
   \begin{bmatrix}
   \mathbf s_1 & \mathbf s_2
   \end{bmatrix}
   \in\mathbb R^{2\times2}.

Its lattice is

.. math::

   \mathcal L(\mathbf S)
   =
   \{\mathbf S\mathbf n:\mathbf n\in\mathbb Z^2\}.

.. _sec-supercells-equivalent-bases:

Equivalent bases
^^^^^^^^^^^^^^^^

An integer matrix :math:`\mathbf U` with :math:`\det\mathbf U=\pm1` is *unimodular*. The basis

.. math::

   \mathbf S'=\mathbf S\mathbf U

generates the same lattice. Every new vector is an integer combination of old ones, and the inverse :math:`\mathbf U^{-1}=\operatorname{adj}(\mathbf U)/ \det\mathbf U` is integer too. The inverse is what guarantees we can recover **every** point. For a basis with Gram matrix :math:`G=S^{\mathsf T}S`, the new Gram matrix is :math:`U^{\mathsf T}GU`. Its entries may change even though the physical crystal is unchanged.

.. _sec-supercells-integer-supercells:

Integer supercells
^^^^^^^^^^^^^^^^^^

For an integer matrix :math:`\mathbf H` with nonzero determinant,

.. math::

   \mathbf S_H=\mathbf S\mathbf H

defines a surface supercell. Its index is

.. math::

   n=|\det\mathbf H|,

and its area is

.. math::

   A_H=nA_0,
   \qquad
   A_0=|\det\mathbf S|.

For example, choose the LiF translations :math:`2\mathbf s_1+\mathbf s_2` and :math:`-\mathbf s_1+2\mathbf s_2`. The corresponding columns give :math:`n=|2(2)-(-1)(1)|=5`. On the square grid the vectors are orthogonal and each spans :math:`\sqrt{5}` grid intervals. Doubling each primitive Li₂O vector gives index four. The areas before strain are about 41.69 and 43.31 Å². Neither choice alters the spacings within a slab.

An index-:math:`n` supercell contains :math:`n` primitive lattice cells. For a fixed slab motif of :math:`N` atoms, the supercell has :math:`nN` atoms.

.. _sec-supercells-rotation-and-deformation:

Rotation and deformation
^^^^^^^^^^^^^^^^^^^^^^^^

A proper Cartesian rotation :math:`\mathbf Q` produces

.. math::

   \mathbf S'=\mathbf Q\mathbf S,
   \qquad
   \mathbf Q^{\mathsf T}\mathbf Q=\mathbf I,
   \qquad
   \det\mathbf Q=1.

This changes orientation but preserves the Gram metric

.. math::

   \mathbf G=\mathbf S^{\mathsf T}\mathbf S.

A deformation :math:`\mathbf F` applied to the same labeled translations gives :math:`G'=\mathbf S^{\mathsf T}\mathbf F^{\mathsf T}\mathbf F\mathbf S`. This time a change in their lengths or included angle measures strain.

.. _sec-supercells-enumerating-sublattices:

Enumerating sublattices
-----------------------

A basis can be relabeled infinitely often. To count each sublattice once, work in integer coordinates of the primitive basis. Horizontal and vertical refer to this grid, even for skew Cartesian cells. For index :math:`k`, take the sublattice’s shortest positive **horizontal** translation :math:`(p,0)`. The vertical components of all its vectors are multiples of some smallest positive :math:`q`. Choose a vector reaching that row and subtract multiples of :math:`(p,0)` until its horizontal component :math:`r` lies in :math:`[0,p)`. These choices give the column Hermite normal form (HNF)

.. math::

   H=\begin{pmatrix}p&r\\0&q\end{pmatrix},\qquad
   pq=k,\qquad 0\le r<p.

Any other lattice vector can be reduced to the horizontal axis by subtracting copies of :math:`(r,q)`, then reduced to zero using :math:`(p,0)`. For every divisor :math:`p` of :math:`k` there are exactly :math:`p` choices for :math:`r`. So the number of forms at index :math:`k` is :math:`\sum_{p\mid k}p`.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Side
     - Index
     - Possible :math:`(p,q)`
     - Number of forms
   * - LiF
     - 5
     - (1, 5), (5, 1)
     - 1 + 5 = 6
   * - Li₂O
     - 4
     - (1, 4), (2, 2), (4, 1)
     - 1 + 2 + 4 = 7

For LiF, the first pattern repeats every fifth row. In the remaining five patterns every row is occupied and the filled sites move sideways by :math:`r` intervals per row. Follow the fourth pattern, :math:`r=2`, through the last two frames.

.. raw:: html

   <figure class="calm-figure calm-steps" markdown="">
   <p><a href="_static/figures/understand/cell-map-types.svg"><img alt="The six index-five LiF sublattices. On the fourth, the long skew cell and the tilted square cover the same filled lattice points by translation." src="_static/figures/understand/cell-map-types.svg"/></a>
   <br/>
   <figcaption><span class="calm-still">Filled points satisfy x − 2y ≡ 0 modulo 5. The dashed parallelogram and the solid square generate this same set. Each grid interval is 2.8874 Å.</span><span aria-live="polite" class="calm-narration"></span></figcaption></p>
   </figure>

Print and the linked SVG show the default state.

The count is before symmetry. On the LiF slab, quarter turns exchange rows with columns, and reflection takes :math:`r` to :math:`-r\bmod 5`. These operations group the six patterns into three sets. For a less symmetric termination, a symmetry of the bare grid can exchange unlike atoms. CALM checks the decorated slab before using such an operation.

LiF(111) has a triangular net. In a primitive basis with a 60° angle, consecutive F planes advance by c = (⅓,⅓) in fractional coordinates. A 120° rotation changes c by (−1,0), a lattice translation. A 60° turn changes it by (−⅔,⅓). A compensating translation must also preserve the F plane at zero offset, so it must be integral. Both rotations preserve the net. Only the first preserves this decorated stack.

.. _sec-supercells-gauss-reduction-of-the-fourth-pattern:

Gauss reduction of the fourth pattern
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

To shorten a basis, put a shorter vector :math:`u` first. Subtract from the other vector :math:`v` the nearest integer multiple of :math:`u`,

.. math::

   v'=v-mu,\qquad
   m=\operatorname{round}\frac{u^{\mathsf T}v}{u^{\mathsf T}u}.

This minimizes :math:`\|v-mu\|^2` over integer :math:`m`. Use Cartesian lengths or the surface metric for this calculation. If :math:`v'` is shorter, exchange the roles and repeat. A reduced pair satisfies :math:`\|u\|\le\|v\|` and :math:`2|u^{\mathsf T}v|\le\|u\|^2`. Signs can be chosen to preserve orientation.

On the LiF grid take :math:`u=(2,1)^{\mathsf T}` and :math:`v=(-5,0)^{\mathsf T}`. The minus sign compensates for the column exchange. The projection coefficient is :math:`-10/5=-2`, giving :math:`v'=(-1,2)^{\mathsf T}`. In matrix form,

.. math::

   \underbrace{\begin{pmatrix}5&2\\0&1\end{pmatrix}}_{H_A}
   \underbrace{\begin{pmatrix}0&-1\\1&2\end{pmatrix}}_{U_A}
   =\underbrace{\begin{pmatrix}2&-1\\1&2\end{pmatrix}}_{N_A}.

Here :math:`\det U_A=1` and :math:`N_A^{\mathsf T}N_A=5I`. This proves the new basis spans the original sublattice and encloses a square. The second Li₂O form is already reduced, :math:`N_B=2I`. Read the two reductions from ``match`` in the :ref:`worked search <sec-derivation-how-the-search-works>`.

.. code-block:: python

   import numpy as np

   for side in ("A", "B"):
       hnf = np.array(match.source_provenance[f"representative_source_H_{side}"])
       short = np.array(match.source_provenance[f"representative_source_N_{side}"])
       change = np.rint(np.linalg.solve(hnf, short)).astype(int)
       assert np.array_equal(hnf @ change, short)
       print(side, change.tolist(), (short.T @ short).tolist())

.. code-block:: text

   A [[0, -1], [1, 2]] [[5, 0], [0, 5]]
   B [[1, 0], [0, 1]] [[4, 0], [0, 4]]

The first matrix in each row is the integer basis change. The second is the Gram matrix in grid units. Multiplying the Gram matrices by :math:`s_A^2` and :math:`s_B^2` gives the physical metrics in Å². CALM checks the conditioning of the reduced bases (``cond_max``). Choosing which B vectors correspond to A is a separate step. That is why ``match.supercell_b`` can differ from the reduced B matrix here.

For an oriented supercell, write :math:`P` for the in-plane primitive basis. The HNF :math:`H` selects a sublattice. A unimodular change of generators :math:`U_r` with determinant +1 keeps every lattice point fixed. The reduced drawing uses

.. math::

   \widetilde S=QPHU_r=QPN,\qquad N=HU_r .

The proper rotation :math:`Q` puts the first reduced supercell vector along +x. Rotate the atoms with the cell. The integer map :math:`N` retains the original directions for :ref:`pairing the two lattices <sec-enumeration-which-vectors-can-be-paired>`.

.. _sec-supercells-counting-atoms:

Counting atoms
--------------

Let :math:`n_A` and :math:`n_B` be the input slab atom counts. With paired integer maps :math:`K_A,K_B` after removing common repetitions, the exact atom count of the periodic interface is

.. math::

   N=|\det K_A|n_A+|\det K_B|n_B.

The candidate property ``n_atoms`` gives this integer before construction.
Strain partition, translation and contact gaps change the geometry while
preserving the number of atoms. Changing the prepared slabs can change
both the count and the set of admitted matches.

For the selected LiF square, two grid points :math:`(x,y)` belong to the same copy of the motif modulo the supercell if their :math:`x-2y` values agree modulo 5. The five remainders label the five copies. For Li₂O, the parities of the two coordinates label four copies. This gives :math:`5(8)+4(12)=88` atoms, whether we use the long basis or the short one.

With ``max_supercell_index=12`` there are 127 HNFs per side and :math:`127^2=16\,129` possible pairs before filtering. The :ref:`matching calculation <sec-enumeration-finite-enumeration>` uses the area and the strain bound to discard many of these at once.

Increasing slab thickness raises this cost even if the in-plane cells are unchanged. ``max_atoms`` bounds the paired count. ``max_candidates`` only limits how many matches you receive after classification. “No candidates” can mean zero admitted or zero retained. Check :ref:`the two counts <sec-selection-diagnose-an-empty-or-incomplete-search>` before increasing the index limit.

.. _sec-supercells-references:

References
----------

* R. W. Grosse-Kunstleve, N. K. Sauter, and P. D. Adams, “Numerically stable algorithms for the computation of reduced unit cells,” *Acta Crystallographica A* **60**, 1–6 (2004), `doi:10.1107/S010876730302186X <https://doi.org/10.1107/S010876730302186X>`__.
* G. L. W. Hart and R. W. Forcade, “Algorithm for generating derivative structures,” *Physical Review B* **77**, 224115 (2008), `doi:10.1103/PhysRevB.77.224115 <https://doi.org/10.1103/PhysRevB.77.224115>`__.
