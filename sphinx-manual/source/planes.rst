Surface lattices and stacking
=============================

The :doc:`Li₂O example <surfaces>` uses :ref:`generate_surfaces <sec-inputs-generate-surfaces>` to select between two terminations.

A Miller index identifies a family of bulk lattice planes. Sliding a cut between successive planes can expose different atoms even though the surface lattice stays the same.

In the cubic :ref:`LiF/Li₂O example <sec-derivation-cut-the-two-crystals>`, the signed (100) normal points along [100], from the bottom face to the top. A stacking step advances from one bulk lattice plane to the next equivalent one. The atomic basis can put several occupied planes in one step. Four steps give four planes in LiF and eight in Li₂O.

.. figure:: _static/figures/understand/surface-construction-workflow.svg
   :alt: The same nine Li₂O(100) planes seen edge-on. Shifting the pair of cuts up one plane removes the lowest Li layer and includes the highest. Shift 0 has a lithium plane below and oxygen above. Shift 1 has oxygen below and lithium above.
   :target: _static/figures/understand/surface-construction-workflow.svg
   :width: 580px

   Pale sites fall outside the cut. Each dashed line bisects a gap between planes in the bulk. Looking along the second in-plane vector, the two lithium sites per surface cell alternate with one oxygen site. The tutorial uses shift 1. Each shaded Li₂O cut contains eight planes in four stacking steps. Li₂ denotes two Li per primitive surface cell in that plane. Shift 1 puts O against A’s top and Li against the next A bottom.

.. _sec-planes-distinct-terminations:

Distinct terminations
---------------------

CALM groups occupied planes into contiguous layers with an inclusive maximum span of 0.3 Å, plus Cartesian roundoff slack. It minimizes the number of groups around the periodic repeat and prefers wider gaps when several partitions have the same count. If a tie remains, CALM requires a proper symmetry that preserves the decorated groups and both ordered faces. An unresolved tie raises a classification error.

CALM places cuts between groups, including between the last group and the first in the next image. A cut lies in the open gap between occupied sites. CALM compares the decorated sequences from each face under the allowed symmetry operations and preserves the order of top and bottom. The returned ``termination_shift`` is a discrete index. Two planes with the same outermost species can have different subsurface arrangements.

CALM uses the full stacking vector to bring sites into a common layer image. For a stacking advance with a lateral component modulo the surface lattice, version 3 identities apply to explicit gap cuts and automatic cuts with layers that span distinct heights. Saved surfaces retain their recorded identities and geometry.

The symmetry classification tracks the lateral shift accumulated over stacking steps. If CALM cannot establish a repeat within its bound, see :doc:`stacking search limits <thickness>`. For molecules, also check :doc:`which bonds survive the cut <molecular>`.

``calm.generate_surfaces()`` returns a collection. Use ``.one(...)`` with enough information to select a single slab. At the interior contact, side A contributes its **top** face and side B contributes its **bottom** face. The other faces meet across the periodic boundary. CALM does not infer the physically correct termination.

An explicit :doc:`cut phase <surfaces>` selects an empty gap between occupied planes and bypasses the thicker automatic layer grouping. Its face labels describe the outermost occupied planes at numerical resolution. Its surface identity records the exact geometry and canonical selected gap.

.. _sec-planes-translations-in-the-miller-plane:

Translations in the Miller plane
--------------------------------

Enter ``miller`` as three integers in the standardized conventional basis. CALM reduces the indices by their positive greatest common divisor and transforms the plane into the primitive bulk basis. Reversing all signs reverses the normal. The zero triple has no normal.

Write the signed conventional indices as a column :math:`h`. In conventional fractional coordinates :math:`y`, planes of constant height satisfy :math:`h^{\mathsf T}y=\mathrm{constant}`. To find the primitive translations, express that condition in primitive coordinates. Let :math:`C` and :math:`P` contain the conventional and primitive cell vectors as columns, with :math:`C=PT`. A point with primitive fractional coordinates :math:`x` has conventional coordinates :math:`T^{-1}x`. Substitution in the plane equation gives

.. math::

   h^{\mathsf T}T^{-1}x=(T^{-\mathsf T}h)^{\mathsf T}x.

This is why the Miller indices transform by the inverse transpose. CALM clears denominators and divides out the common integer factor to obtain the primitive covector :math:`\mathbf m`. The direction of the normal survives this rescaling. The spacing of equivalent lattice planes can change.

.. _sec-planes-the-100-square-in-both-crystals:

The (100) square in both crystals
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Both conventional cells are face centered. For cubic edge :math:`a_0`, the primitive axes in these two inputs are

.. math::

   P=\frac{a_0}{2}
   \begin{pmatrix}0&1&1\\1&0&1\\1&1&0\end{pmatrix}.

Since :math:`C=a_0 I`, the conventional normal :math:`h=(1,0,0)^{\mathsf T}` becomes :math:`(0,1/2,1/2)^{\mathsf T}` and hence :math:`\mathbf m=(0,1,1)^{\mathsf T}`. A primitive integer translation :math:`\mathbf u` lies in the surface when it obeys the Weiss zone law

.. math::

   \mathbf m^{\mathsf T}\mathbf u=0.

Here the last two entries must sum to zero. The columns :math:`u=(1,0,0)^{\mathsf T}` and :math:`v=(0,1,-1)^{\mathsf T}` generate **every** solution :math:`(i,j,-j)^{\mathsf T}=iu+jv`. In Cartesian coordinates,

.. math::

   \begin{aligned}
   Pu&=\tfrac{a_0}{2}(0,1,1)^{\mathsf T},\\
   Pv&=\tfrac{a_0}{2}(0,-1,1)^{\mathsf T}.
   \end{aligned}

These half diagonals are perpendicular. Their cross product points along positive :math:`[100]` and has magnitude :math:`a_0^2/2`. Using the full conventional face would count the primitive surface cell twice.

.. figure:: _static/figures/understand/lif-100-plane.svg
   :alt: An arrow points along [100] out of the highlighted LiF face. In the face view two half-diagonals from F to F enclose a primitive square around a Li site.
   :target: _static/figures/understand/lif-100-plane.svg
   :width: 580px

   The face view looks toward the crystal from the positive [100] side. The two arrows start on the same fluorine site. Translating by either vector reproduces both the Li and F sublattices. Boundary sites include periodic images.

For general indices CALM uses Bézout identities to find :math:`u,v,w` with :math:`u\times v=\mathbf m` and :math:`\mathbf m^{\mathsf T}w=1`. Then :math:`\det[u\ v\ w]=(u\times v)^{\mathsf T}w=1`. Consequently any integer translation can be written as :math:`t=i u+j v+k w` with integer :math:`i,j,k`. Since :math:`\mathbf m^{\mathsf T}t=k`, the translation lies in the surface precisely when :math:`k=0`. This shows that :math:`u,v` span the whole in-plane translation lattice, not just a sublattice.

These two translations exhibit the surface lattice. Several directions can be equally short. Use the :ref:`recorded rotation <sec-derivation-recover-crystal-directions>` to identify the chosen axes.

.. _sec-planes-rotate-the-slab-without-straining-it:

Rotate the slab without straining it
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

:ref:`Gauss reduction <sec-supercells-gauss-reduction-of-the-fourth-pattern>` changes which two lattice vectors represent the same plane. After choosing the vectors, CALM fixes their orientation in Cartesian coordinates. Let :math:`\hat z` be the Cartesian unit normal in the signed Miller direction, and let :math:`\hat x` point along the first reduced in-plane vector. Set :math:`\hat y=\hat z\times\hat x`. Dotting a Cartesian position with these three unit vectors gives its slab coordinates.

This is a proper rotation: the frame is orthonormal and right-handed. It takes the first surface vector to positive :math:`x` and the signed normal to positive :math:`z`. It preserves lengths, angles and handedness. A shape comparison can treat some reflected bases as equivalent; reflecting an atomic motif is not an allowed substitute for rotating it into the slab frame. The later :ref:`common-cell deformation <sec-partition-the-metric-path>` changes the lattice when the surfaces have a mismatch.

.. _sec-planes-stacking-and-cleavage:

Stacking and cleavage
---------------------

.. _sec-planes-one-step-along-the-normal:

One step along the normal
^^^^^^^^^^^^^^^^^^^^^^^^^

The unit normal is :math:`\hat n=P^{-\mathsf T}\mathbf m/ \|P^{-\mathsf T}\mathbf m\|`. Every choice of :math:`w` above advances by

.. math::

   d=\hat n^{\mathsf T}Pw
   =\frac{1}{\|P^{-\mathsf T}\mathbf m\|}
   =\frac{|\det P|}{\|Pu\times Pv\|}.

In our two crystals :math:`d=a_0/2`. For example, :math:`w=(0,0,1)^{\mathsf T}` advances by half the cubic edge and shifts laterally by half an edge. After two steps :math:`2Pw-Pu+Pv=(a_0,0,0)^{\mathsf T}` restores the original lateral registry. The four-step bulk block is :math:`2a_0` tall.

.. _sec-planes-from-a-periodic-block-to-a-finite-slab:

From a periodic block to a finite slab
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

**Perpendicular closure** requires a bulk translation exactly parallel to the normal. After a chosen number of steps, the accumulated lateral shift must be an integer combination of the surface translations. In the (100) example a single step misses that condition and two satisfy it. A **finite slab** only requires selecting the sites between two cuts. Its top need not continue into an identical bulk layer above it.

In FCC (111), successive atomic planes occupy different lateral positions in an ABC sequence. A two-layer block needs a sideways translation to continue that sequence in the bulk. CALM uses the full stacking vector when choosing which periodic images belong to the cut. It then sets the slab's third vector along the surface normal, preserving the lateral offsets of the selected atoms without shearing them.

With ``vacuum=0``, the slab retains the normal height of the block. Repeating that standalone cell along the normal can change the stacking across its boundary, so use the original bulk for bulk calculations.

During matching, CALM checks symmetry on a temporary copy with the slab in the middle third of the cell. The gap to the next copy exceeds the slab thickness, which prevents a symmetry operation from exchanging layers through the periodic boundary. This check leaves the generated slab and the final bicrystal dimensions unchanged.

.. _sec-planes-count-the-occupied-planes:

Count the occupied planes
^^^^^^^^^^^^^^^^^^^^^^^^^

Measure heights from the first occupied plane after the cut. Each LiF step contains one mixed Li–F plane. With shift 1, each Li₂O step begins with one O and has two Li halfway to the next O plane. With :math:`L` steps, the last plane sits at :math:`(L-1)d` in LiF and :math:`(L-1)d+d/2` in this oxide. Thus removing the unused part of the last step gives different atom spans.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Quantity
     - LiF
     - Li₂O
   * - Square edge (Å)
     - 2.8874
     - 3.2907
   * - Area (Å²)
     - 8.3372
     - 10.8285
   * - Plane spacing (Å)
     - 2.0417
     - 1.1634
   * - Occupied span (Å)
     - 6.1251
     - 8.1440

Check the planes directly on ``a`` and ``b`` from the :ref:`cutting step <sec-derivation-cut-the-two-crystals>`. Rounding here groups heights that agree to the displayed precision.

.. code-block:: python

   import numpy as np

   for slab in (a, b):
       z = slab.to_ase().positions[:, 2]
       planes, counts = np.unique((z - z.min()).round(4), return_counts=True)
       print(slab.transforms["miller_primitive"], counts.tolist(), planes[-1])

.. code-block:: text

   [0, 1, 1] [2, 2, 2, 2] 6.1251
   [0, 1, 1] [1, 2, 1, 2, 1, 2, 1, 2] 8.144

.. _sec-planes-slab-thickness-and-vacuum:

Slab thickness and vacuum
-------------------------

Instead of specifying ``layers``, suppose we need a minimum atom span :math:`t=8` Å. For a particular cut let :math:`h_1` be the span within one step. Solving :math:`h_1+(L-1)d\ge t` for the smallest positive integer :math:`L` gives, away from the numerical tolerance,

.. math::

   L=1+\max\left(0,\left\lceil\frac{t-h_1}{d}\right\rceil\right).

For LiF, :math:`h_1=0`. For Li₂O, :math:`h_1=d/2`. The two crystals now need different step counts. CALM checks the realized span and uses a common count sufficient for the cuts generated together for each bulk.

.. code-block:: python

   for crystal, shift in ((lif, 0), (oxide, 1)):
       thick = calm.generate_surfaces(crystal, miller=(1, 0, 0), thickness=8.0)
       slab = thick.one(termination_shift=shift)
       print(slab.layers, f"{slab.thickness:.4f}", slab.n_atoms)

.. code-block:: text

   5 8.1669 10
   4 8.1440 12

An 8 Å target would increase the five-to-four model to :math:`5(10)+4(12)=98` atoms. Keep ``a`` and ``b`` at four steps for the 88-atom example. Adding vacuum never increases the occupied span.

The ASE slab remains periodic along all three axes. With ``vacuum=5``, CALM adds 5 Å on each side, leaving 10 Å between the outermost atom planes across the periodic boundary. Exporting a POSCAR preserves this cell. ASE reads it back as periodic in all three directions.

When checking whether a molecule survived cleavage, allow images in the surface plane and exclude images across the normal boundary. For a periodic simulation, check convergence with increasing vacuum. Interactions between images depend on the calculator, electrostatics and property of interest.

The :ref:`bicrystal builder <sec-registry-two-gaps-per-repeat>` sets both gaps independently of that vacuum. Check thickness convergence separately. These ideal bulk-derived slabs omit reconstructions, vacancies, adsorbates and charge compensation. An allowed cut is not necessarily thermodynamically stable.

The :ref:`image test <sec-molecular-which-lithium-neighbor-survives>` follows one oxygen across the two possible cuts. For matching, carry the two square bases and their 8- and 12-atom motifs into :ref:`supercell enumeration <sec-supercells-enumerating-sublattices>`.

.. _sec-planes-limits-of-the-lattice-searches:

Limits of the lattice searches
------------------------------

.. _sec-planes-bounded-stacking-search:

Bounded stacking search
^^^^^^^^^^^^^^^^^^^^^^^

Let :math:`D=[Pu\ Pv]` and :math:`c=Pw`. Within the family :math:`c+Dz` with :math:`z\in\mathbb Z^2`, all normal advances are equal. Minimizing the squared length over **real** coefficients gives the normal equations

.. math::

   (D^{\mathsf T}D)z_*=-D^{\mathsf T}c.

CALM checks integer pairs within two steps in each direction from the rounded minimum and chooses a shortest vector in this window. A winner on the search boundary raises an error. Even an interior winner can have a shorter equivalent outside the square for a skew basis. This choice represents the lattice and introduces no physical shear.

.. _sec-planes-bounded-c-tilt-search:

Bounded c-tilt search
^^^^^^^^^^^^^^^^^^^^^

In the periodic bulk block used to identify terminations, CALM minimizes the lateral projection of the third cell vector. This search extends six integer steps on each side of the rounded continuous solution. Adding in-plane vectors leaves the normal component unchanged. CALM can therefore compare full squared lengths exactly in the primitive lattice before rotation. For an exact tie, CALM keeps the historical choice of slab origin by comparing the normalized in-plane projections in the rotated frame, then favoring smaller integer coefficients. A minimum on the boundary is rejected. A larger search can yield a smaller tilt even when the six-step minimum is interior.

.. _sec-planes-references:

References
----------

* W. Sun and G. Ceder, “Efficient creation and convergence of surface slabs,” *Surface Science* **617**, 53–59 (2013), `doi:10.1016/j.susc.2013.05.016 <https://doi.org/10.1016/j.susc.2013.05.016>`__.
* A. H. Larsen *et al.*, “The Atomic Simulation Environment—A Python library for working with atoms,” *Journal of Physics: Condensed Matter* **29**, 273002 (2017), `doi:10.1088/1361-648X/aa680e <https://doi.org/10.1088/1361-648X/aa680e>`__.
