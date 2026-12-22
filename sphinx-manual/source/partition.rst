Strain partitioning
===================

For a runnable example, see :doc:`construction and partition scans <building>`. The API entry for :ref:`BuildSettings <sec-search-api-buildsettings>` lists the corresponding inputs or result fields.

A lattice correspondence determines the mismatch between two unstrained supercells. Choosing a common in-plane cell fixes the deformation of each crystal. The relative in-plane translation of the slabs, called the registry, remains an independent geometric degree of freedom.

.. _sec-partition-sharing-the-mismatch:

Sharing the mismatch
--------------------

For two aligned square cells, the only mismatch is in edge length. Choosing a common length between the two values stretches the smaller cell and compresses the larger one.

In the :ref:`square correspondence <sec-enumeration-which-vectors-can-be-paired>`, five LiF(100) surface cells form a square of edge :math:`L_A=6.4565\,\mathrm{\text{\AA}}`. Four Li₂O(100) cells form a square of edge :math:`L_B=6.5813\,\mathrm{\text{\AA}}`. The integer maps from the primitive surface bases to these unstrained supercells are

.. math::

   K_A=\begin{pmatrix}2&-1\\1&2\end{pmatrix},
   \qquad K_B=-2I.

CALM rotates the paired bases so that their first vectors point along positive :math:`x`. The rotations are

.. math::

   R_A=\frac{1}{\sqrt5}\begin{pmatrix}2&1\\-1&2\end{pmatrix},
   \qquad R_B=-I.

Both determinants are +1. Since :math:`R_A K_A=\sqrt5 I` and :math:`R_B K_B=2I`, the aligned cells are :math:`S_A=L_A I` and :math:`S_B=L_B I`. The rotations remove the tilt and half-turn without changing a length.

For a film on a thick substrate, a common choice is to keep the substrate at its bulk lattice spacing. With ``strain_partition="both"``, ``alpha=0`` leaves A unstrained in the plane and ``alpha=1`` leaves B unstrained. The one-sided settings name the side that **receives** the mismatch: ``strain_partition="a"`` keeps B unstrained (effective α = 1); ``strain_partition="b"`` keeps A unstrained (effective α = 0). With ``"both"``, the default α is 0.5. At intermediate values in this example, LiF expands and Li₂O contracts.

.. figure:: _static/figures/understand/strain-partition-path.svg
   :alt: Unstrained five-cell LiF and four-cell Li₂O squares with edges 6.4565 and 6.5813 Å. As alpha increases, LiF extends and Li₂O compression decreases. At alpha one half they are plus and minus 0.00958.
   :target: _static/figures/understand/strain-partition-path.svg
   :width: 580px

   The grids show unstrained primitive cells at the same scale. Solid and dashed outlines follow the selected square repeats. The curves use 21 builds, with circles for LiF and diamonds for Li₂O at the endpoints and midpoint.

.. _sec-partition-why-the-midpoint-is-geometric:

Why the midpoint is geometric
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

For the aligned squares, let :math:`\varepsilon` denote the logarithmic mismatch from A to B. A fraction :math:`\alpha` of that change takes the edge of A to the common length :math:`L(\alpha)`. Exponentiating gives

.. math::

   \begin{aligned}
   L(\alpha)&=L_A\exp(\alpha\varepsilon),\\
   \varepsilon&=\ln(L_B/L_A)=0.019156\ldots
   \end{aligned}

The two signed log strains are :math:`\ln(L/L_A)=\alpha\varepsilon` and :math:`\ln(L/L_B)=-(1-\alpha)\varepsilon`. At :math:`\alpha=1/2` the common length is :math:`\sqrt{L_A L_B}=6.5186` Å. The strains are :math:`+0.00958` and :math:`-0.00958`. This is a geometric midpoint in metric space. It is not automatically the elastic-energy minimum because the slabs can differ in thickness and stiffness.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Partition
     - Common edge (Å)
     - LiF log strain
     - Li₂O log strain
   * - α = 0
     - 6.4565
     - 0
     - −0.01916
   * - α = ½
     - 6.5186
     - +0.00958
     - −0.00958
   * - α = 1
     - 6.5813
     - +0.01916
     - 0

.. _sec-partition-the-metric-path:

The metric path
^^^^^^^^^^^^^^^

In an :ref:`oblique pair <sec-oblique-what-the-edges-miss>` the angle changes as well. Use both vectors as columns in an orthonormal in-plane frame. Let :math:`\mathbf S_A` and :math:`\mathbf S_B` be the matched candidate bases, with metrics

.. math::

   \mathbf G_A=\mathbf S_A^{\mathsf T}\mathbf S_A,
   \qquad
   \mathbf G_B=\mathbf S_B^{\mathsf T}\mathbf S_B.

In coordinates where A has unit metric, the metric of B is :math:`M=G_A^{-1/2}G_BG_A^{-1/2}`. Its eigenvalues are the squared :ref:`principal stretches <sec-strain-principal-logarithmic-strains>`. If :math:`M=V\operatorname{diag}(\mu_i)V^{\mathsf T}`, advancing a fraction :math:`\alpha` of each log strain means replacing each :math:`\mu_i` by :math:`\exp(\alpha\ln\mu_i)=\mu_i^\alpha`. Transforming back gives the affine-invariant geodesic on positive-definite metrics for :math:`0\le\alpha\le1`,

.. math::

   \mathbf G(\alpha)=\mathbf G_A^{1/2} M^\alpha \mathbf G_A^{1/2}.

The metric fixes the edge lengths and angle but allows an overall rotation. CALM fixes the first edge along :math:`+x` using the upper Cholesky factor :math:`\mathbf X` with positive diagonal, so that

.. math::

   \mathbf X(\alpha)^{\mathsf T}\mathbf X(\alpha)=\mathbf G(\alpha).

The two in-plane deformation maps are then

.. math::

   \begin{aligned}
   \mathbf F_A(\alpha)&=\mathbf X(\alpha)\mathbf S_A^{-1},\\
   \mathbf F_B(\alpha)&=\mathbf X(\alpha)\mathbf S_B^{-1}.
   \end{aligned}

Both maps satisfy :math:`F_A S_A=F_B S_B=X`. At ``alpha=0``, the target metric is :math:`G_A`, so A has unit in-plane stretches and zero strain. At ``alpha=1``, B has unit stretches and zero strain.

The partition rule also applies when the cells are oblique. In the A-normalized coordinates used to define :math:`M`, the three metrics :math:`G_A`, :math:`G(\alpha)` and :math:`G_B` become :math:`I`, :math:`M^\alpha` and :math:`M`. Along a principal direction with eigenvalue :math:`\mu_i`, the squared stretch from A to the target is :math:`\mu_i^\alpha/1`; from B to the target it is :math:`\mu_i^\alpha/\mu_i`. Taking half the logarithm gives the two slab strains associated with this mode,

.. math::

   \varepsilon_i^{(A)}=\alpha\varepsilon_i,\qquad
   \varepsilon_i^{(B)}=-(1-\alpha)\varepsilon_i,\qquad
   \varepsilon_i=\tfrac12\ln\mu_i .

These are paired by mode. For intermediate α, ascending order by signed strain on A corresponds to descending order on B. The statement concerns principal strains, not individual changes in edge length or angle.

.. _sec-partition-area-along-the-path:

Area along the path
^^^^^^^^^^^^^^^^^^^

Taking determinants gives a result valid even for skew cells. Since area is the square root of the metric determinant,

.. math::

   A(\alpha)=A_A^{1-\alpha}A_B^\alpha.

.. _sec-partition-two-drawings-of-the-same-target:

Two drawings of the same target
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

For any proper rotation :math:`O`, :math:`(OX)^{\mathsf T}(OX)=X^{\mathsf T}X`. Writing :math:`G_\alpha=L_\alpha L_\alpha^{\mathsf T}` with lower triangular :math:`L_\alpha` and positive diagonal gives the paper’s :math:`S_\alpha=X=L_\alpha^{\mathsf T}`. For :math:`G_\alpha=\begin{pmatrix}a&b\\b&c\end{pmatrix}`,

.. math::

   X=\begin{pmatrix}\sqrt a&b/\sqrt a\\0&\sqrt{c-b^2/a}\end{pmatrix}.

The second vector has positive y and either sign of x is possible. Here :math:`S_A,S_B` already include the :ref:`build correspondence <sec-enumeration-from-pairing-to-build>`. Apply each map to cell and sites together.

Start from a square of edge :math:`\ell`. The symmetric drawing uses :math:`\ell\exp(\alpha E)`. Take :math:`E=0.25I` for uniform expansion. For pure shape change put 0.25 in both off-diagonal entries and zero on the diagonal. The principal axes then lie at ±45°. The dot and diamond mark fixed fractional positions on the two sides.

.. figure:: _static/figures/understand/target-frames.svg
   :alt: At equal sharing the deviatoric cell turns 7.09° clockwise to put the first column along +x. Both marks turn together.
   :target: _static/figures/understand/target-frames.svg
   :width: 580px

   At each α the two lower drawings show the same cell. Both crystals turn together, preserving their relative orientation, lengths, angle and signed strains. The symmetric drawing illustrates the stretch. CALM returns the upper-triangular basis in the bottom row.

The clockwise angle is :math:`\arctan(\tanh(0.25\alpha))` in the second example. Both drawings give the same signed strains in corresponding modes. This differs from :ref:`turning B relative to A <sec-enumeration-equal-metrics-and-distinct-crystal-directions>`.

Zero stretch can include rotation. At fixed correspondence take :math:`C=\begin{pmatrix}2&1\\0&3\end{pmatrix}` and a 90° turn :math:`Q`. Passing :math:`QC,C` directly to the partition calculation gives :math:`X=C`, :math:`F_A=Q^{\mathsf T}` and :math:`F_B=I` at every partition. If the build alignment already applied that turn, both remaining maps are identity.

.. _sec-partition-same-area-different-atomic-arrangements:

Same area, different atomic arrangements
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The :ref:`two 88-atom matches <sec-strain-two-ways-to-build-88-atoms>` have the same :math:`A_A,A_B`. Their areas must therefore agree at **every** partition. The midpoint check below uses ``search`` from the :ref:`worked derivation <sec-derivation-how-the-search-works>`.

.. code-block:: python

   for pair in search.candidates:
       if (pair.k_a, pair.k_b) == (5, 4):
           model = pair.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
           assert model.candidate.occurrence_id == pair.occurrence_id
           lengths = model.to_ase().cell.lengths()
           print(lengths[:2].round(4).tolist(), f"{model.area_A2:.4f}")

.. code-block:: text

   [6.5186, 6.5186] 42.4922
   [3.0825, 13.7852] 42.4922

.. raw:: html

   <figure class="calm-figure calm-steps">
   <p><a href="_static/figures/understand/lif-li2o-pairings.svg"><img alt="Contact planes in the square and rectangular LiF and Li₂O cells at equal strain partition. Each contains five Li sites, five F sites and four O sites per repeat." src="_static/figures/understand/lif-li2o-pairings.svg"/></a>
   </p>
   <figcaption><span class="calm-still">Both cells enclose 42.4922 Å² at the midpoint. Points on opposite edges are periodic copies. Rings show the oxide plane 1.5 Å above LiF.</span><span aria-live="polite" class="calm-narration"></span> The long horizontal edge of the displayed rectangle is the second cell vector. Both 88-atom cells have the same area at each α.</figcaption>
   </figure>

Print and the linked SVG show the default state.

In the rectangle the LiF short edge stretches and its long edge contracts. In the square both stretch.

The :ref:`oblique example <sec-oblique-share-the-shear-between-the-slabs>` uses a third shape from this search. Neither principal direction follows a cell edge. :ref:`Move the square and oblique cells through the same values of α <sec-oblique-compare-the-square-and-oblique-cells>` to see how the angle and the two principal strains change together.
