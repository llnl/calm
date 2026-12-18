Shear in an oblique cell
========================

In an oblique match, similar edge lengths do not imply small principal strains. The LiF and Li₂O supercells below have nearly equal second edges but different angles.

The :download:`standalone script <../examples/oblique.py>` includes the square-cell setup and the oxygen-site comparison.

Start with the :ref:`same (100) surfaces and search <sec-derivation-cut-the-two-crystals>` as the 88-atom square. Keep the four stacking steps and the oxygen termination. This time, pair eight LiF cells with six Li₂O cells. The second edge and the two diagonals provide distinct measures of the distortion.

.. raw:: html

   <figure class="calm-figure calm-steps">
   <p><a href="_static/figures/understand/oblique-edges.svg"><img alt="Two oblique cells at the same scale. The angle closes from 82.875° in LiF to 71.565° in Li₂O. The diagonal from the end of the first edge to the end of the second shortens from 11.5497 to 10.4060 Å." src="_static/figures/understand/oblique-edges.svg"/></a>
   </p>
   <figcaption><span class="calm-still">The dark segments join corresponding corners. The shorter diagonal loses 1.1437 Å even though the second edge changes by less than 0.005 Å. The two panels use the same scale.</span><span aria-live="polite" class="calm-narration"></span></figcaption>
   </figure>

Print and the linked SVG show the default state.

The first vectors point to the right. Each dashed line is perpendicular to that direction. In Li₂O the top edge sits farther to the right, so the angle at the bottom left is smaller. The faint grid marks quarters of each cell. It helps track the deformation between corresponding points.

.. _sec-oblique-select-the-oblique-pair:

Select the oblique pair
-----------------------

Start at :ref:`Cut the two crystals <sec-derivation-cut-the-two-crystals>` and run the first two Python blocks in the same session. The second block sets ``search`` and selects the 88-atom square with ``match = search.top(1)[0]``. Keep ``match`` for the oxygen-site comparison below.

Three candidates have indices 8 and 6. They all cost :math:`8(8)+6(12)=136` atoms. Select one by its **two ordered integer matrices** so that the calculation follows the correspondence in the figure. The one-element unpacking checks that the choice is unique.

.. code-block:: python

   import numpy as np

   pairs = [p for p in search.candidates if (p.k_a, p.k_b) == (8, 6)]
   (oblique,) = [
       p for p in pairs
       if p.supercell_a.tolist() == [[1, -3], [2, 2]]
       and p.supercell_b.tolist() == [[-2, -1], [0, -3]]
   ]
   print(len(pairs), oblique.n_atoms_estimate, oblique.is_pareto)

.. code-block:: text

   3 136 False

The :ref:`88-atom square <sec-derivation-why-five-cells-match-four>` has fewer atoms and a smaller cell distance, 0.05418 against 0.29055. It dominates this candidate on the :ref:`Pareto plot <sec-ranking-pareto-dominance>`. Both (100) surfaces have square primitive nets. The integer matrices pick out oblique supercells on these nets. Matching them changes the angle between the edges and produces **anisotropic strain**. A line can lengthen in one direction and shorten in another. In the square example every direction stretches by the same factor.

.. _sec-oblique-what-the-edges-miss:

What the edges miss
-------------------

Write the paired vectors on each side as :math:`u,v`. With the two :ref:`surface spacings <sec-planes-count-the-occupied-planes>` :math:`s_A` and :math:`s_B`, the :ref:`integer maps <sec-supercells-integer-supercells>` above give the Gram matrices

.. math::

   G_A=s_A^2\begin{pmatrix}5&1\\1&13\end{pmatrix},
   \quad
   G_B=s_B^2\begin{pmatrix}4&2\\2&10\end{pmatrix}.

The diagonal entries are squared lengths. The off-diagonal entry :math:`u^{\mathsf T}v=\|u\|\|v\|\cos\gamma` determines the included angle :math:`\gamma`. A rigid rotation preserves all three entries. In this example :math:`\cos\gamma_A=1/\sqrt{65}` and :math:`\cos\gamma_B=2/\sqrt{40}`. The angle closes by **11.310°**.

The two diagonals respond in opposite ways because the cross term enters with opposite signs,

.. math::

   \|u\pm v\|^2=G_{11}+G_{22}\pm2G_{12}.

Recover the aligned bases in Å. ASE stores cell vectors as rows, so transpose the in-plane blocks before multiplying on the right by an integer map and on the left by a rotation.

.. code-block:: python

   SA = oblique.rotation_a @ a.to_ase().cell.array[:2, :2].T @ oblique.supercell_a
   SB = oblique.rotation_b @ b.to_ase().cell.array[:2, :2].T @ oblique.supercell_b
   for line in ([1, 0], [0, 1], [1, 1], [-1, 1]):
       la = np.linalg.norm(SA @ line)
       lb = np.linalg.norm(SB @ line)
       print(f"{la:.4f}  {lb:.4f}  {np.log(lb / la):+.5f}")

.. code-block:: text

   6.4565  6.5813  +0.01916
   10.4107  10.4060  -0.00045
   12.9129  13.9611  +0.07805
   11.5497  10.4060  -0.10427

The columns give the length in LiF, the length in Li₂O and the log length change. At a hypothetical strain limit of 0.03, both edges would pass and **both diagonals would fail**. Testing more lattice vectors can expose a poor pairing. To find the worst direction we can solve a two-dimensional eigenvalue problem.

.. _sec-oblique-find-the-principal-directions:

Find the principal directions
-----------------------------

The map :math:`F=S_B S_A^{-1}` sends every vector in the aligned LiF plane to its partner in Li₂O. For these cells,

.. math::

   F\simeq\begin{pmatrix}
   1.01934&0.19113\\
   0&0.95563
   \end{pmatrix}.

A vertical unit segment acquires a horizontal component of 0.19113. This is the shear visible in the first figure. The value depends on the choice of axes. The angle between two edges can also be oblique in an undeformed lattice. To measure strain we compare the **same directions before and after deformation**.

For a unit vector :math:`n=(\cos\theta,\sin\theta)^{\mathsf T}` in the initial LiF plane, the logarithmic length change is

.. math::

   \ell(\theta)=\ln\|Fn\|
   =\tfrac12\ln(n^{\mathsf T}F^{\mathsf T}Fn).

The extrema occur along the orthogonal eigenvectors of :math:`F^{\mathsf T}F`. They are the right singular vectors of :math:`F`. Sweep the angle from 0° to 180°. The open marker tracks the initial direction on the dashed unit circle. The diamond shows where the stretch sends that point.

.. raw:: html

   <figure class="calm-figure calm-steps">
   <p><a href="_static/figures/understand/oblique-directions.svg"><img alt="A unit circle becomes an ellipse after removing rigid rotation. A linked graph of log length change peaks at +0.08877 along 38.546° and reaches −0.11500 along 128.546°." src="_static/figures/understand/oblique-directions.svg"/></a>
   </p>
   <figcaption>The dashed circle has radius one. The solid ellipse uses the true stretches, with no exaggeration. The horizontal axis on the right measures the initial direction from the first LiF edge. The slider includes the two edges, both diagonals and both extrema. For initial direction n the diamond marks Un. The graph measures ln‖Fn‖ = ln‖Un‖ from the first LiF edge.</figcaption>
   </figure>

Print and the linked SVG show the default state.

Set the slider to **0°**. The first edge has exactly the same pair of lengths as in the 88-atom square. For the square the whole graph would be a horizontal line at +0.01916 and the stretched circle would still be round. Here the curve crosses zero twice.

The figure removes the rigid rotation by using the right stretch :math:`U=(F^{\mathsf T}F)^{1/2}`. Since :math:`\|Un\|=\|Fn\|`, this leaves the curve unchanged. At a principal direction the stretch moves the point along its original radius. Elsewhere it can change both the length and the direction of that radius.

.. code-block:: python

   F = SB @ np.linalg.inv(SA)
   left, stretches, vt = np.linalg.svd(F)
   angles = np.degrees(np.arctan2(vt[:, 1], vt[:, 0])) % 180
   for angle, stretch in zip(angles, stretches):
       print(f"{angle:.3f}  {stretch:.5f}  {np.log(stretch):+.5f}")
   assert np.allclose(np.sort(np.log(stretches)), np.sort(oblique.principal_strains))
   E = vt.T @ np.diag(np.log(stretches)) @ vt
   print(f"E11 = {E[0, 0]:.5f}, E12 = {E[0, 1]:.5f}")

.. code-block:: text

   38.546  1.09283  +0.08877
   128.546  0.89137  -0.11500
   E11 = 0.00965, E12 = 0.09931

The largest absolute principal log strain is **0.11500**. The actual length reduction is :math:`1-0.89137=0.10863`, or 10.86%. CALM admits the candidate at the original limit of 0.15 and would reject this correspondence at 0.03. The area decreases by only 2.59% because extension along one axis offsets compression along the other.

.. _sec-oblique-how-much-of-the-strain-is-shear:

Shear and the principal strains
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The rows of ``vt`` give the principal axes. Write them as the columns of :math:`V`. In those axes the Hencky strain is diagonal. Rotating back to the frame of the first LiF edge gives

.. math::

   \begin{aligned}
   E &= \ln U = V\operatorname{diag}(\ln\lambda_i)V^{\mathsf T}\\
   &\simeq\begin{pmatrix}
   0.00965&0.09931\\
   0.09931&-0.03587
   \end{pmatrix},
   \end{aligned}

where :math:`\lambda_i` are the two stretches. The tensor shear component :math:`E_{12}=0.09931` vanishes when we turn the axes by 38.546°. The earlier :math:`F_{12}=0.19113` measures the horizontal displacement per unit vertical length in the aligned cells.

Here :math:`E` in the Python calculation is the Cartesian tensor :math:`E_{\mathrm{cart}}`. The manuscript expresses the same strain in the orthonormal frame :math:`C_A=S_A G_A^{-1/2}`. If :math:`E_{\mathrm{paper}}` denotes that matrix, then :math:`E_{\mathrm{cart}}=C_A E_{\mathrm{paper}} C_A^{\mathsf T}`. The shear component is 0.10162 in the paper’s frame and 0.09931 in the first-edge frame. Both frames give the same principal strains.

The first edge shows why the curve plots :math:`\ln\|Fn\|`. Its log length change is :math:`+0.01916`, whereas :math:`E_{11}=+0.00965`. Projecting :math:`E` onto a direction averages the principal **logarithms**, with weights equal to the squared direction cosines. Measuring the line first averages the **squared stretches** with the same weights, then takes half the logarithm. Along a principal axis only one weight is nonzero, so the two measurements agree.

.. _sec-oblique-share-the-shear-between-the-slabs:

Share the shear between the slabs
---------------------------------

The full mismatch describes the map from A to B. In a coherent build each side deforms to a third cell :math:`X`. In the singular value decomposition :math:`F=W\operatorname{diag}(\lambda_i)V^{\mathsf T}`, the direction :math:`v_i` on A corresponds to :math:`w_i` on B. Their angles in the two Cartesian frames can differ.

The :ref:`metric path <sec-partition-the-metric-path>` raises the squared stretches to the power :math:`\alpha`. For this pair of directions, A therefore stretches by :math:`\lambda_i^\alpha`. B starts with a segment :math:`\lambda_i` times as long and must end at the same length. Its stretch is :math:`\lambda_i^{\alpha-1}`. Taking logarithms gives

.. math::

   \begin{aligned}
   \varepsilon_{A,i}&=\alpha\ln\lambda_i,\\
   \varepsilon_{B,i}&=(\alpha-1)\ln\lambda_i.
   \end{aligned}

.. raw:: html

   <figure class="calm-figure calm-steps">
   <p><a href="_static/figures/understand/oblique-partition.svg"><img alt="The common contact plane changes from an 82.875° parallelogram to a 71.565° parallelogram. Paired bars give the signed strains on the two slabs in each principal direction." src="_static/figures/understand/oblique-partition.svg"/></a>
   </p>
   <figcaption>Each frame is a separate CALM build. The top LiF plane lies 1.5 Å below the oxygen rings. Edge sites repeat. A bar to the left of zero means compression. Follow either pair of bars from unstrained LiF at α = 0 to unstrained Li₂O at α = 1.</figcaption>
   </figure>

Print and the linked SVG show the default state.

As a numerical check, the full principal mismatches are +0.08877 and −0.11500. At α = 0, LiF has zero strain in both directions and Li₂O has −0.08877 and +0.11500 in the paired directions. At α = 1, Li₂O is unstrained and LiF takes the full mismatch.

At the midpoint LiF stretches along one axis while contracting along the perpendicular axis. Li₂O does the reverse. Check both maps against the common cell, using the columns of ``left`` for the B directions.

.. code-block:: python

   joined = oblique.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
   assert joined.candidate.occurrence_id == oblique.occurrence_id
   X = joined.to_ase().cell.array[:2, :2].T
   for side, basis, axes in (("A", SA, vt.T), ("B", SB, left)):
       deform = joined.strain_state[f"F_{side}"][:2, :2]
       assert np.allclose(deform @ basis, X)
       strains = np.log(np.linalg.norm(deform @ axes, axis=0))
       print(side, f"{strains[0]:+.5f}", f"{strains[1]:+.5f}")
   print(joined.n_atoms, f"{joined.area_A2:.4f}", joined.gap, joined.periodic_gap)

.. code-block:: text

   A +0.04439 -0.05750
   B -0.04439 +0.05750
   136 65.8286 1.5 1.5

The common cell has columns in Å

.. math::

   X\simeq\begin{pmatrix}
   6.5034&2.3077\\0&10.1221
   \end{pmatrix}.

The shape now matters for :ref:`registry <sec-registry-registry-coordinates>`. A quarter step along the second cell vector, :math:`q=(0,1/4)^{\mathsf T}`, moves B by :math:`Xq=(0.5769,2.5305)^{\mathsf T}` Å. Shifting only the Cartesian :math:`y` coordinate would put the oxygen sites in a different registry.

The 64 LiF-side atoms and 72 Li₂O-side atoms retain the original terminations and both gaps. The construction changes the in-plane geometry. No atomic relaxation or :doc:`energy comparison <energies>` has been performed.

.. _sec-oblique-compare-the-square-and-oblique-cells:

Compare the square and oblique cells
------------------------------------

Set :math:`\alpha` to zero and follow the **LiF** row as you move towards one. Both cells start with unstrained LiF. In the :ref:`88-atom square <sec-partition-why-the-midpoint-is-geometric>` the two principal strains rise together. In the oblique cell one rises while the other falls. Now follow **Li₂O**. Both principal strains reach zero at the opposite end of the slider.

.. raw:: html

   <figure class="calm-figure calm-steps calm-comparison">
   <p><a href="_static/figures/understand/square-oblique-strains.svg"><img alt="Two LiF and Li₂O contacts at the same scale with four plots of principal log strain against alpha. Halfway, LiF has two equal strains of +0.00958 in the square and strains of +0.04439 and −0.05750 in the oblique cell. Li₂O has the opposite signs." src="_static/figures/understand/square-oblique-strains.svg"/></a>
   </p>
   <figcaption>Each step shows two CALM builds at the same α, drawn to the same scale. The square’s two strains coincide on each slab. In the oblique cell the filled dot follows the 38.546° direction in LiF and its partner in Li₂O. The open dot follows the perpendicular pair.</figcaption>
   </figure>

Print and the linked SVG show the default state.

**Why does one cell grow while the other shrinks?** The two principal stretches multiply to give the area ratio. Their logarithms therefore add,

.. math::

   \ln\frac{A(\alpha)}{A(0)}
   = \varepsilon_{A,1}(\alpha)+\varepsilon_{A,2}(\alpha).

At the midpoint the square gains area because both LiF strains are positive. In the oblique cell the compression outweighs the extension. Its area falls from 66.70 to 65.83 Å² even as its first edge lengthens. Both constructions keep the same terminations, zero fractional shift and two 1.5 Å gaps throughout the 21 steps.

.. _sec-oblique-move-the-oxide-across-both-cells:

Move the oxide across both cells
--------------------------------

Keep both interfaces at :math:`\alpha=0.5`. Set :math:`q_1=0` and move :math:`q_2` from zero to one. The Li and F sites stay fixed. Each oxygen follows the second cell vector, straight up in the square and up and to the right in the oblique cell. At a quarter step the two displacements in Å are

.. math::

   \begin{aligned}
   X_{\rm square}q&=(0,\ 1.6297)^{\mathsf T},\\
   X_{\rm oblique}q&=(0.5769,\ 2.5305)^{\mathsf T}.
   \end{aligned}

.. raw:: html

   <figure class="calm-figure calm-registry-pair">
   <p><a href="_static/figures/understand/square-oblique-registry.svg"><img alt="A quarter step along the second vector shifts oxygen rings vertically in the square and diagonally in the oblique cell. The two smaller cells show the displacement from the lower left corner." src="_static/figures/understand/square-oblique-registry.svg"/></a>
   </p>
   <figcaption>Each control moves both Li₂O slabs by the same fraction of the selected cell vector. Pale sites belong to adjacent periodic images. The small diagrams track the full displacement from the lower left corner, even when an oxygen crosses an edge. Both gaps remain 1.5 Å.</figcaption>
   </figure>

Print and the linked SVG show the default state.

Set :math:`q=(0,1/2)`. In the square the four oxygen rings occupy their starting positions as a set. Each ring has exchanged places with another. In the oblique cell the oxygen at the centre reaches the top edge and reappears at the middle of the bottom edge. The oxygen halfway up the left edge moves over a corner Li. These sites coincide only in projection.

The :ref:`registry coordinates <sec-registry-registry-coordinates>` refer to the whole cell. The oxygen plane can repeat sooner. There is one oxygen site per primitive oxide surface cell, so the shift restores the same set of oxygen sites precisely when :math:`K_B q` is an integer vector. For this half-step the two integer maps give

.. math::

   \begin{aligned}
   K_{B,\rm square}q&=(0,-1)^{\mathsf T},\\
   K_{B,\rm oblique}q&=(-1/2,-3/2)^{\mathsf T}.
   \end{aligned}

A half-step along the first vector gives a different comparison. Both maps have first column :math:`(-2,0)^{\mathsf T}`, so both oxygen patterns repeat. Count how many initial oxygen positions are occupied again in each build.

.. code-block:: python

   def oxygen_sites(pair, q):
       model = pair.build(alpha=0.5, gap=1.5, translation=q)
       atoms = model.to_ase()
       upper = model.side_b_indices
       z = atoms.positions[upper, 2]
       bottom = upper[np.isclose(z, z.min())]
       assert set(atoms.numbers[bottom]) == {8}
       xy = atoms.get_scaled_positions()[bottom, :2]
       return {tuple(site) for site in xy.round(8) % 1}

   for pair in (match, oblique):
       initial = oxygen_sites(pair, (0, 0))
       shifts = [(0, 0.5), (0.5, 0), (0, 1)]
       counts = [len(initial & oxygen_sites(pair, q)) for q in shifts]
       print(pair.n_atoms_estimate, counts)

.. code-block:: text

   88 [4, 4, 4]
   136 [0, 6, 6]

The last column checks a full step. The slider shows the distance travelled, while CALM stores :math:`(0,1)` as :math:`(0,0)`. The same rigid translation moves the entire oxide slab, so the other contact changes with it. :ref:`Follow the same two contacts across their energy maps <sec-landscapes-registry-energy-landscapes>`. At a half-step along the second vector the oblique oxygen pattern changes, yet the energy repeats.

Hold the 136-atom match and q = (0,¼) fixed. At α = 0, ½ and 1 the displacement X(α)q in Å is (0.3228, 2.5826), (0.5769, 2.5305) and (0.8227, 2.4680). Even the direction of a fixed fractional shift can change. Moving B adds this shift at A-top/B-bottom and reverses its sign for the other contact.

.. _sec-oblique-references:

References
----------

* P. Neff, B. Eidel, and R. J. Martin, “Geometry of logarithmic strain measures in solid mechanics,” *Archive for Rational Mechanics and Analysis* **222**, 507–572 (2016), `doi:10.1007/s00205-016-1007-x <https://doi.org/10.1007/s00205-016-1007-x>`__.
* M. Moakher, “A differential geometric approach to the geometric mean of symmetric positive-definite matrices,” *SIAM Journal on Matrix Analysis and Applications* **26**, 735–747 (2005), `doi:10.1137/S0895479803436937 <https://doi.org/10.1137/S0895479803436937>`__.
