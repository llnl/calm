Molecular groups at a cut
=========================

For a runnable example, see :doc:`the slab examples <thickness>`. The API entry for :ref:`Surface <sec-results-surface>` lists the corresponding inputs or result fields.

Cut diagnostics report which declared periodic bond images survive in a slab. Li₂O provides a simple example of the image bookkeeping; a separate carbonate example applies it to a molecular group.

.. _sec-molecular-which-lithium-neighbor-survives:

Lithium neighbors at a Li₂O(100) termination
--------------------------------------------

Keep ``oxide`` and slab ``b`` from the :ref:`LiF/Li₂O example <sec-derivation-cut-the-two-crystals>`. The :ref:`surface calculation <sec-planes-count-the-occupied-planes>` put oxygen at the bottom of B. To see what changed, follow just two O–Li vectors. We select these pairs as geometric probes. Li₂O is an extended crystal and the pairs do not define discrete molecules.

In the supplied conventional cell, O site 8 sits at the origin. Li site 5 is at :math:`(1/4,1/4,1/4)`. Site 6 is at :math:`(3/4,1/4,1/4)`, so take its image one cell back along the first axis. The two vectors are

.. math::

   d_\pm=\tfrac{a_0}{4}(\pm1,1,1)^{\mathsf T}.

Both lengths are :math:`\sqrt{3}a_0/4=2.0151` Å. Along the positive [100] direction their projections have opposite signs, :math:`+1.1634` and :math:`-1.1634` Å. Distance alone cannot distinguish the two.

.. figure:: _static/figures/understand/oxide-neighbours.svg
   :alt: Both Li neighbors are present in bulk. Shift 0 cuts off the upper Li site at the top face. Shift 1 cuts off the lower image at the bottom face.
   :target: _static/figures/understand/oxide-neighbours.svg
   :width: 580px

   The two probes lie in the plane spanned by [100] and [011]. Li 6′ is the image of site 6 one cell back along [100]. The cross marks the missing neighbor of the retained oxygen. Only the two selected pairs are drawn.

.. code-block:: python

   probes = {"above": [(8, 5, (0, 0, 0))], "below": [(8, 6, (-1, 0, 0))]}
   other = calm.generate_surfaces(oxide, miller=(1, 0, 0), layers=4).one(
       termination_shift=0
   )
   for slab in (other, b):
       cut = slab.diagnose_molecular_cut(source=oxide, groups=probes)
       for loss in cut["breaks"]:
           edge = loss["declarations"][0]
           print(slab.termination_shift, edge["group"], edge["source_face"])

.. code-block:: text

   0 above top
   1 below bottom

At shift 0 the top oxygen lacks the lithium above it. At shift 1 the bottom oxygen lacks the lithium below it. The calculation reports one missing pair per face in either case. To distinguish the terminations we need the identity of the missing neighbor. Keep **shift 1** for the :doc:`supercell search <supercells>`.

.. _sec-molecular-which-images-belong-to-the-slab:

Image membership in the slab
----------------------------

When a material contains a finite group, specify all its internal bonds. For carbonate, follow the three oxygen neighbors of each carbon. A carbonate ion can look split at the edge of a drawing while all three bonds are intact.

A finite slab repeats in the surface plane. A partner across a lateral boundary is present. A partner that would require continuing the bulk above or below the cut is missing, even when simulation software repeats the cell in all three directions.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Position along the normal
     - Bulk image
     - Retained in this slab
   * - Above the top face
     - O in repeat 2
     - No
   * - Top repeat
     - C in repeat 1 → O in repeat 2
     - C end exposed
   * - Bottom repeat
     - C in repeat 0 → O in repeat 1
     - Bond intact
   * - Below the bottom face
     - C in repeat −1 → O in repeat 0
     - O end exposed

One bond type crosses successive repeat boundaries. Keeping repeats 0 and 1 leaves one exposed end per face. The two exposed ends belong to different bulk copies of the same bond.

.. _sec-molecular-bonds-and-image-shifts:

Bonds and image shifts
----------------------

Label each ordered site in a primitive cell. Write a directed bond as :math:`(i,j,\mathbf t)`, where :math:`\mathbf t` is a signed integer triple. With cell vectors as columns of :math:`P`, the intended bond vector is

.. math::

   \mathbf d = \mathbf r_j + P\mathbf t - \mathbf r_i.

Reversing the direction exchanges the sites and negates the shift. Count :math:`(i,j,\mathbf t)` and :math:`(j,i,-\mathbf t)` once, even if several groups list the bond. A different lateral shift can identify a different bond to an image of the same site.

To unwrap a connected group, assign an integer image :math:`\mathbf u_i=0` to one site. Follow every edge using :math:`\mathbf u_j=\mathbf u_i+\mathbf t`. All paths to a site must agree. Equivalently, the signed shifts around every closed path sum to zero. A nonzero sum reaches a translated copy of the starting site. This indicates a periodic network or an error in a proposed finite group. Check the declaration before interpreting the chemistry.

.. _sec-molecular-detecting-exposed-bond-ends:

Detecting exposed bond ends
---------------------------

``calm.generate_surfaces`` makes geometric cuts. After selecting a surface, call ``surface.diagnose_molecular_cut(...)`` to check bonds you specify. CALM leaves the structure and termination unchanged. It does not infer bonds, choose another cut or move molecules.

For a known group, the geometric check uses the actual site images in a selected slab. The ``miller`` argument to ``calm.generate_surfaces`` uses the standardized conventional basis. Enter image shifts in the **original bulk** basis. CALM maps sites and shifts to the standardized primitive cell. For the equation below use the corresponding reduced integer column :math:`\mathbf h` from ``surface.transforms["miller_primitive"]``. These two triples can differ in a centered lattice. A source in image :math:`\mathbf n` needs a target in normal repeat

.. math::

   q = \mathbf h^{\mathsf T}(\mathbf n+\mathbf t).

Compare :math:`q` with the orders retained for **that target site**. Lateral translations leave this integer unchanged. If the target lies above the retained interval, the source end is exposed at the top and the complementary target end at the bottom. The roles reverse for a missing target below. A half-open interval includes its lower boundary and excludes its upper boundary so a site on the seam is counted once. At a boundary, assign images within :math:`10^{-12}` of an integer in fractional normal coordinates to the lower boundary. With vacuum, limit this tolerance to half the fractional padding on one side. Compare integer orders exactly after assigning the images.

.. _sec-molecular-count-the-missing-images:

Count the missing images
^^^^^^^^^^^^^^^^^^^^^^^^

Let :math:`s_i` and :math:`s_j` be the first retained primitive repeat orders for two sites in a slab of :math:`L` steps. Site :math:`i` occurs at :math:`s_i,\ldots,s_i+L-1`. Its copy :math:`k` steps above the first needs a partner at offset :math:`k+\delta` from the first retained :math:`j`, where

.. math::

   \delta=s_i+\mathbf h^{\mathsf T}\mathbf t-s_j.

The partner exists exactly when :math:`0\le k+\delta<L`. The two integer intervals overlap in :math:`\max(0,L-|\delta|)` positions. For this one family of bonds the number lost **per face** is therefore

.. math::

   L-\max(0,L-|\delta|)=\min(L,|\delta|).

For the downward Li₂O probe at shift 1, the four oxygen planes require lithium planes at offsets :math:`-1,0,1,2`. Only the first lies outside. The complementary lithium end is at offset 3 on top. Reducing modulo four at the start would hide this cleavage. CALM uses periodic wrapping along the normal only to locate the complementary end after detecting the loss. A bond with both endpoints outside the slab contributes nothing.

.. _sec-molecular-a-carbonate-cut-in-python:

A carbonate cut in Python
-------------------------

For a finite group, ask whether **every** declared bond survives. This independent example uses ``bulk`` and ``surface``, leaving the LiF and Li₂O inputs ``lif``, ``oxide``, ``a`` and ``b`` unchanged.

Choose the plane, thickness and termination explicitly. This synthetic motif has one carbon and three specified oxygen partners at 1.28 Å. The input positions already place all three oxygens next to their carbon, so their image shifts are zero. Two oxygens lie below the cell origin.

.. code-block:: python

   import numpy as np
   from ase import Atoms
   import calm

   cell = np.array([[5., 0., 0.], [-1.17, 6.2, 0.], [0., 0., 8.]])
   c = np.array([.031, .044, .025]) @ cell
   up = np.array([0., 0., 1.28])
   side = np.array([.6, .8, 0.]) * np.sqrt(3) * .64
   bulk = Atoms("CO3Li2", cell=cell, pbc=True, positions=[
       c, c + up, c + side - up / 2, c - side - up / 2,
       [2.3, 2.1, 3.16], [2.8, 4.5, 5.9],
   ])
   surfaces = calm.generate_surfaces(bulk, miller=(0, 0, 1), layers=1, vacuum=5)
   groups = {"carbonate": [(0, j, (0, 0, 0)) for j in (1, 2, 3)]}
   for shift in (0, 2, 4):
       surface = surfaces.one(termination_shift=shift)
       report = surface.diagnose_molecular_cut(
           source=bulk, groups=groups, include_poscar_indices=True
       )
       print(shift, report["counts"], report["declared_bonds_intact"])
       for loss in report["breaks"]:
           print("ASE top/bottom", loss["top_index"], loss["bottom_index"])
           print("POSCAR top/bottom", loss["top_poscar_index"], loss["bottom_poscar_index"])
           print(loss["declarations"])

Shifts 0, 2 and 4 give **one, zero and two** severed bonds per face. At shift 0 carbon is exposed on top and the first oxygen on the bottom. At shift 4 the other two oxygens are exposed on top and carbon on the bottom. Only shift 2 preserves all three declared bonds in this comparison.

.. figure:: _static/figures/understand/carbonate-cleavage.svg
   :alt: Three projections of the same carbonate motif. The upward C–O bond breaks at shift 0, all three survive at shift 2, and the two downward bonds break at shift 4.
   :target: _static/figures/understand/carbonate-cleavage.svg
   :width: 580px

   Crosses point toward missing partners. The top and bottom fragments come from adjacent bulk copies. Each view centers the retained C and O sites vertically, with the surface normal pointing up. Lithium sites are omitted. The cut removes one, zero or two partners per face. Inclined bonds can cross it.

.. _sec-molecular-reading-the-report:

Reading the report
------------------

Give each connected group a name and a nonempty list of ``(source_index, target_index, (a, b, c))`` bonds. All indices start at zero. Supply the original ordered ASE bulk with the same cell, positions, images, species order and periodicity used for the surface. If you wrap an oxygen by adding one bulk c vector before generation, subtract one from the third shift component of its incoming bond. The intended vector stays the same.

* ``surface_id``, ``miller``, ``layers``, ``termination_shift``, ``termination_top`` and ``termination_bottom`` identify the selected slab. ``groups`` records every checked declaration, including intact bonds.
* ``source_mapping`` gives the bulk standardization tolerance ``symprec_A`` and largest site displacement ``max_site_residual_A`` in Å. Each source site must match exactly one standardized primitive site of its species within that tolerance. Reconstructing the slab from those standardized sites uses a separate 2 × 10⁻⁸ Å tolerance.
* ``counts["top"]`` and ``counts["bottom"]`` count exposed bonds per surface cell. Each row in ``breaks`` pairs the two complementary ends. Its ``top_index`` and ``bottom_index`` refer to ``surface.to_ase()``.
* Each entry in a row's ``declarations`` gives the group, bond index, entered bulk source and target indices, signed shift and face for each end. Reversing a declaration swaps those faces without increasing the count.
* With ``include_poscar_indices=True``, the row also contains ``top_poscar_index`` and ``bottom_poscar_index`` in ``calm.export`` order. The check writes no files. These indices exclude the POSCAR header.

.. _sec-molecular-what-can-the-bond-count-establish:

Interpretation and limits of the bond count
-------------------------------------------

* Use an explicitly ordered model for mixed or partial occupancies.
* Each bond applies to all primitive translations. An assignment with a larger repeat than the primitive motif needs a different model. CALM rejects a group that folds distinct sites onto one primitive site. Unverifiable image mappings, disconnected groups and nonzero winding raise errors. A failed check never returns an intact result.
* With several equivalent atoms, distances alone can assign the wrong partner. Track site identity, signed images and the atom permutation on export. Transport the signed normal when changing basis.
* Classification can exhaust the stacking search. An unresolved cut says nothing about whether intact alternatives exist. If none of the registered cuts you checked is intact, report that result and the cuts examined.
* An isolated site or a missing bond list gives no evidence about cleavage. Report zero severed bonds only after checking a nonempty set of declared bonds. For example, an intact C–O bond says nothing about the other two C–O bonds in a carbonate group. Counts cannot establish stability or give a surface energy.

.. _sec-molecular-when-atomic-symmetry-hides-a-cut:

When atomic symmetry hides a cut
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

CALM groups geometrically equivalent terminations. A bond assignment can have a longer repeat than the atomic sites. Consider identical layers at 1, 3, 5 and 7 Å in an 8 Å repeat, with dimers connecting only 1 to 3 Å and 5 to 7 Å. Translating by 2 Å reproduces the layers but changes which neighbors are paired. The dimer pattern repeats every 4 Å.

Take a slab spanning :math:`[c,c+8\,\text{\AA})`, where :math:`c` is a physical height in Å. CALM's ``termination_shift`` is an index. Cuts at 2 or 6 Å sever one dimer per face. Cuts at 0 or 4 Å leave every dimer intact. A single geometric representative can therefore miss both intact positions. Finding no intact cut among the registered shifts cannot rule out an intact physical shift that was never assessed.

.. _sec-molecular-choosing-a-slab:

Choosing a slab
---------------

* :doc:`Surfaces and terminations <thickness>` covers explicit selection.
* :doc:`Surface models <planes>` explains the simulation cell and vacuum.
* :doc:`Surface cells and supercells <supercells>` covers basis changes.

.. _sec-molecular-references:

References
----------

* J. G. Eon, `Topological features in crystal structures <https://doi.org/10.1107/S2053273315022950>`__, *Acta Crystallographica A* **72**, 268–293 (2016), gives background on quotient graphs for periodic structures.
* `pymatgen SlabGenerator <https://pymatgen.org/pymatgen.core.html#pymatgen.core.surface.SlabGenerator>`__ describes its own optional distance-based bond filtering and repair. These options belong to pymatgen.
