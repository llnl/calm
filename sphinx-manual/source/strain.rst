Correspondence and lattice strain
=================================

See :ref:`Principal mismatch <mismatch>` for field names and units, or
run the :doc:`88-atom search and build <matching>`.

A lattice correspondence pairs two independent translations of one surface supercell with two translations of the other. The deformation between the paired bases determines the principal logarithmic mismatch. Supercells with the same areas and atom counts can require very different deformations.

.. _sec-strain-from-two-supercells-to-a-correspondence:

From two supercells to a correspondence
---------------------------------------

First pair one translation on side A, of length :math:`L_A`, with one on side B, of length :math:`L_B`. Align them by a rigid rotation. The stretch from A to B is :math:`\lambda=L_B/L_A` and its logarithmic mismatch is :math:`\varepsilon=\ln\lambda`. This number is dimensionless. Reversing the comparison reverses its sign. Positive values mean extension from A to B.

For the :ref:`square surface repeats <sec-supercells-integer-supercells>` of LiF and Li₂O, :math:`L_A=6.4565` Å and :math:`L_B=6.5813` Å. The ratio is about 1.01934, giving :math:`\varepsilon\simeq+0.01916` using unrounded lengths. The second perpendicular pair has the same ratio. Neither slab has yet been strained.

Now consider LiF(100) and Li₂O(100) slabs four stacking steps thick. Five primitive surface cells of LiF and four of Li₂O give 88 atoms whether the paired supercells are squares or long rectangles. The maximum absolute principal logarithmic mismatch before strain partitioning is 0.01916 for the squares and 0.13073 for the rectangles.

The table gives edge lengths in units of each crystal’s :ref:`surface spacing <sec-planes-count-the-occupied-planes>`, :math:`s_A=2.8874` Å for LiF and :math:`s_B=3.2907` Å for Li₂O. The ratios compare the physical lengths.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Pair of cells
     - LiF edges
     - Li₂O edges
     - Ratios of B to A
   * - Tilted square and square
     - :math:`\sqrt5,\sqrt5`
     - :math:`2,2`
     - 1.01934, 1.01934
   * - Two long rectangles
     - :math:`1,5`
     - :math:`1,4`
     - 1.13966, 0.91173

In both rows we pair perpendicular edges in the order shown. For these cells the ratios are the principal stretches. Their **product** is the same. Their **individual values** determine whether a given strain limit can be met. With a tighter limit of 0.03 only the square would qualify.

.. _sec-strain-one-direction-is-insufficient:

One direction is insufficient
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Consider a 2 by 3 Å rectangle. Keep the lower edge fixed and translate the upper edge by 2 Å to the right. Both the area and the horizontal edge length stay fixed. The two originally equal diagonals, each :math:`\sqrt{13}` Å long, now measure 5 and 3 Å. A single length ratio cannot describe this shear.

.. figure:: _static/figures/concepts/shear-diagonals.svg
   :alt: Two diagonals with equal initial lengths separate into a longer solid diagonal and a shorter dashed one when the rectangle shears.
   :target: _static/figures/concepts/shear-diagonals.svg
   :width: 580px

   Shifting the top edge 2 Å to the right preserves the area and changes the lengths of the diagonals.

Pair the horizontal edges first and the upward edges second. Each column below gives the Cartesian components of one edge in Å. The dimensionless map :math:`F` takes vectors on A to their partners on B.

.. math::

   S_A=\begin{pmatrix}2&0\\0&3\end{pmatrix},\quad
   S_B=\begin{pmatrix}2&2\\0&3\end{pmatrix},\quad
   F=S_BS_A^{-1}=\begin{pmatrix}1&2/3\\0&1\end{pmatrix}.

.. _sec-strain-principal-logarithmic-strains:

Principal logarithmic strains
-----------------------------

For any two nonsingular paired bases, define the metric on each side by :math:`G_i=S_i^{\mathsf T}S_i`, for :math:`i=A,B`. Its entries are dot products in Å². Rotating either crystal rigidly leaves its metric unchanged. Aligning the first vector with the horizontal axis fixes a choice of frame (a rotation gauge). This operation contributes no strain.

For a nonzero Cartesian vector :math:`x`, the squared length ratio is :math:`x^{\mathsf T}F^{\mathsf T}Fx/(x^{\mathsf T}x)`. Its extremes are the eigenvalues of :math:`F^{\mathsf T}F`, the squared singular values of :math:`F`. The same extremes follow from the two metrics. To see this, write :math:`S_A=Q\mathbf G_A^{1/2}` with :math:`Q` orthogonal. Then :math:`F^{\mathsf T}F=Q\mathbf M Q^{\mathsf T}` with

.. math::

   \mathbf M
   =
   \mathbf G_A^{-1/2}\mathbf G_B\mathbf G_A^{-1/2}.

Because :math:`\mathbf M` is symmetric positive definite, it has positive eigenvalues :math:`\mu_1` and :math:`\mu_2`. The corresponding principal stretches and Hencky strains are

.. math::

   \lambda_i=\sqrt{\mu_i},
   \qquad
   \varepsilon_i=\ln\lambda_i
   =\frac12\ln\mu_i.

A shared invertible right factor cancels in :math:`S_BS_A^{-1}`. The principal strains therefore survive a simultaneous relabeling of the paired vectors. CALM reports the largest absolute principal strain

.. math::

   \varepsilon_{\max}
   =
   \max(|\varepsilon_1|,|\varepsilon_2|),

which is the quantity constrained by ``max_principal_strain``. The bound applies to the full mismatch before the two sides :doc:`share the strain <partition>`.

For the sheared rectangle, :math:`F^{\mathsf T}F` has determinant 1 and trace :math:`22/9`, so its eigenvalues are :math:`(11\pm2\sqrt{10})/9`. The sheared pairing has columns :math:`(1,0)` and :math:`(1,1)` in B’s original rectangular basis. Its second edge has length :math:`\sqrt{13}` Å. Its log length change is only :math:`\ln(\sqrt{13}/3)\approx0.184`, yet the principal strains are :math:`\pm0.32745`. The angle change explains why the two separate length tests miss the violation at 0.30. For an actual LiF/Li₂O candidate, :ref:`sweep the direction of a unit vector <sec-oblique-find-the-principal-directions>` to see where the two extreme strains occur.

CALM also reports a dimensionless affine-invariant cell distance

.. math::

   d_{\mathrm{cell}}
   =
   2\sqrt{\varepsilon_1^2+\varepsilon_2^2},

with an area component

.. math::

   d_{\mathrm{area}}
   =
   \sqrt{2}\,|\varepsilon_1+\varepsilon_2|

and a shape component

.. math::

   d_{\mathrm{shape}}
   =
   \sqrt{d_{\mathrm{cell}}^2-d_{\mathrm{area}}^2}.

Expanding the squares gives :math:`d_{\mathrm{shape}}=\sqrt2\,|\varepsilon_1-\varepsilon_2|`. The sum measures area change, the difference measures unequal stretch. For the 2 by 3 Å sheared rectangle, the two strains cancel, so ``d_area = 0``.

.. _sec-strain-two-ways-to-build-88-atoms:

Two ways to build 88 atoms
^^^^^^^^^^^^^^^^^^^^^^^^^^

The following check uses ``a``, ``b`` and ``search`` from the :ref:`slab and search calculations <sec-derivation-cut-the-two-crystals>` to compute the singular values independently for both 5∶4 matches. The surface bases below have column vectors after transposing the ASE cells. Rigid rotations on either side leave the singular values unchanged.

.. code-block:: python

   import numpy as np

   for pair in search.candidates:
       if (pair.k_a, pair.k_b) != (5, 4):
           continue
       sa = a.to_ase().cell.array[:2, :2].T @ pair.supercell_a
       sb = b.to_ase().cell.array[:2, :2].T @ pair.supercell_b
       stretches = np.linalg.svd(sb @ np.linalg.inv(sa), compute_uv=False)
       eps = np.sort(np.log(stretches))
       assert np.allclose(eps, np.sort(pair.principal_strains))
       print(f"{eps[0]:+.5f} {eps[1]:+.5f}", f"{pair.d_cell:.5f}", pair.is_pareto)

.. code-block:: text

   +0.01916 +0.01916 0.05418 True
   -0.09242 +0.13073 0.32019 False

Both rows give ``d_area = 0.05418``. In the square the entire mismatch comes from the area change, so ``d_shape`` vanishes. In the rectangle ``d_shape = 0.31557``. Selecting by indices or by atom count would leave the choice ambiguous.

.. figure:: _static/figures/understand/equal-count-mismatch.svg
   :alt: The square and rectangle have equal area mismatch of 0.05418. Only the rectangle has a shape mismatch, raising its cell distance to 0.32019.
   :target: _static/figures/understand/equal-count-mismatch.svg
   :width: 580px

   Both pairs use five LiF and four Li₂O primitive cells. The longer direction of the rectangle runs horizontally. The strains map LiF onto Li₂O before strain sharing. Each bar uses the same dimensionless range from 0 to 0.35.

The outlines almost coincide for the square. For the rectangle the horizontal contraction partially cancels the vertical extension in the area change. Both contribute to the cell distance. The bars show the relation :math:`d_{\mathrm{cell}}^2=d_{\mathrm{area}}^2+d_{\mathrm{shape}}^2`.
