Registry energy landscapes
==========================

For a runnable example, see :doc:`registry refinement <building>`. The API entry for :ref:`search_registry <sec-search-api-search-registry>` lists the corresponding inputs or result fields.

These maps compare two :doc:`LiF/Li₂O correspondences <oblique>` at fixed strain partition and gaps. Each energy difference includes both periodic contacts.

.. _sec-landscapes-registry-energy-landscapes:

Registry energy landscapes
--------------------------

At fixed cell, composition and internal slab coordinates, let :math:`q_1,q_2` be the two fractions of the common vectors by which B moves. The registry search ranks the raw total divided by the single contact area. To compare changes per contact, the maps instead subtract each grid’s minimum and divide by the combined area.

Use the :math:`q_1` and :math:`q_2` controls or select a point on either map. The oxygen rings and both markers follow the same :ref:`fractional translation <sec-oblique-move-the-oxide-across-both-cells>`. Each map reports the energy above its own lowest grid value, averaged over the two contacts.

.. raw:: html

   <figure class="calm-figure calm-registry-pair calm-landscapes">
   <p><a href="_static/figures/understand/registry-energy-landscapes.svg"><img alt="The square and oblique LiF and Li₂O contact planes above two periodic energy maps. At a quarter step along both vectors the square reaches its grid maximum, 9.518 meV/Å² above its minimum. The oblique cell reads 2.874 meV/Å² above its own minimum." src="_static/figures/understand/registry-energy-landscapes.svg"/></a>
   </p>
   <figcaption>GRACE-1L-OMAT single-point energies at α = 0.5 and two fixed 1.5 Å gaps. The projection shows the LiF–oxygen contact. The energy includes the full periodic bicrystal. Each map has its own colour scale, from purple at the minimum to yellow at the maximum. Compare the numbers across panels. Each scale starts at its own grid minimum.</figcaption>
   </figure>

Print and the linked SVG show the default state.

At fixed :math:`q_2=0.25`, both energies first decrease as :math:`q_1` moves from 0 to 0.25. The square profile has a low point near :math:`q_1=0.10`; the oblique profile continues decreasing to about :math:`q_1=0.14`. At :math:`q_1=0.25`, the square is above its starting energy and the oblique cell is below it.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - :math:`q_1`
     - :math:`q_2`
     - Square (meV/Å²)
     - Oblique (meV/Å²)
   * - 0.00
     - 0.00
     - 0.000
     - 2.874
   * - 0.00
     - 0.25
     - 6.841
     - 3.539
   * - 0.10
     - 0.25
     - 2.694
     - 1.100
   * - 0.14
     - 0.25
     - 4.058
     - 0.499
   * - 0.25
     - 0.25
     - 9.518
     - 2.874
   * - 0.40
     - 0.02
     - 6.899
     - 0.000
   * - 0.00
     - 0.50
     - 0.000
     - 2.874

.. _sec-landscapes-which-energy-changes:

Energy normalization in a registry scan
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

For each match, keep the strained cell and all internal coordinates within each slab fixed. Let :math:`X` contain the common cell vectors as columns and :math:`Q` be the sampled grid of fractional shifts. Translate the whole oxide slab by :math:`Xq` for :math:`q=(q_1,q_2)^{\mathsf T}\in Q`. Write :math:`E(q)` for the raw GRACE energy of the 88- or 136-atom repeat in eV and :math:`A` for its in-plane area in Å². In meV/Å², the maps show

.. math::

   \Delta\bar\gamma(q)
   = 1000\,\frac{E(q)-\min_{p\in Q} E(p)}{2A}.

At fixed strain and composition, the bulk references cancel in this difference. The factor of two counts :ref:`both contacts <sec-energies-area-and-multiplicity>`. The :ref:`Metropolis search <sec-sampling-metropolis-registry-search>` uses :math:`E/A` in eV/Å², so a change of 1 meV/Å² on the map corresponds to a change of 0.002 eV/Å² in that objective.

The square spans 9.518 meV/Å² and the oblique cell spans 3.539 meV/Å². That tells us how sensitive each rigid structure is to sliding. The separate zeros prevent a stability ranking between the two cells.

.. _sec-landscapes-why-do-the-energies-repeat:

Periodicity of registry energies
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Compare :math:`q=(0,0)` with :math:`(0,1/2)`. The :ref:`oxygen sites <sec-oblique-move-the-oxide-across-both-cells>` change in the oblique cell, yet its energy returns to the starting value. Translate the whole structure to see why. A primitive translation of **either** slab leaves the energy unchanged. For the oblique pair,

.. math::

   \begin{aligned}
   (0,1/2)&=(1/2,1/2)+(-1/2,0),\\
   K_A(1/2,1/2)^{\mathsf T}&=(-1,2)^{\mathsf T},\\
   K_B(-1/2,0)^{\mathsf T}&=(1,0)^{\mathsf T}.
   \end{aligned}

The second term just permutes oxide sites. Undo the first term by shifting the entire bicrystal. This permutes equivalent LiF sites and restores the original arrangement relative to them.

.. _sec-landscapes-sampling-and-precision:

Sampling and precision
^^^^^^^^^^^^^^^^^^^^^^

The grid :math:`Q` contains :math:`100\times100` distinct coordinate pairs :math:`(i/100,j/100)` for :math:`0\le i,j<100`. The far edges repeat zero. Primitive translations and the common half-turn :math:`q\mapsto -q` reduce the calculation to 252 square and 626 oblique single points. Every slider position uses a calculated value or a symmetry copy. There is no interpolation between grid points.

On a narrow screen, scroll the table horizontally to compare both energy columns.

A grid minimum depends on the spacing. In the oblique cell, a half-step check at :math:`(0.395,0.020)` lies **0.011 meV/Å² below** the grid value at :math:`(0.40,0.02)`. The displayed zero stays on the original grid.

.. _sec-landscapes-reproduce-one-point:

Reproduce one point
^^^^^^^^^^^^^^^^^^^

With :ref:`GRACE installed <sec-calculators-registered-provider-families>`, use the :ref:`square and oblique candidates <sec-oblique-select-the-oblique-pair>` from the worked example. Reuse one calculator for both evaluations. The first call can download the model. The maps used TensorPotential 0.6.2.2 on CPU in double precision. The six decimals below record that calculation. To compare totals at this precision, check the model files and software versions as well as the geometry.

**GRACE checkpoint and calculation environment**

The map calculation used TensorFlow 2.21.0, ASE 3.30.0, NumPy 2.5.5 and spglib 2.8.0. TensorFlow placed both calculator construction and energy evaluations on the CPU. The GRACE provider leaves device placement to TensorFlow. Passing ``device="cpu"`` to CALM alone does not select the CPU for this model.

Compare the SHA-256 digest of each file in the model directory.

.. code-block:: text

   0212580880f58d6bc32e2493c65e9efe4ab5439818d157d1e7559940a0843f1d  saved_model.pb
   f7b6bd23d6f17270f9edec9f335985b41253182930ad97c507aee872c711c94d  variables/variables.data-00000-of-00001
   f4304c304df3879ffd06c98632e7fa7ea1507c8e61bd3ab385fa04ea6a1545ac  variables/variables.index

.. code-block:: python

   import tensorflow as tf

   with tf.device("/CPU:0"):
       calculator = calm.Potential.grace("GRACE-1L-OMAT").calculator()
       for pair in (match, oblique):
           cell = pair.build(alpha=0.5, gap=1.5, periodic_gap=1.5,
                             translation=(0.25, 0.25))
           result = calm.evaluate_energy(cell, calculator=calculator)
           print(cell.n_atoms, round(result.total_energy_eV, 6))

For this shift the raw totals are −388.044477 eV and −599.239771 eV. For the square, subtract its grid minimum of −388.853329 eV and divide by 84.9844 Å². The resulting 9.518 meV/Å² is the value above the left map.

These are predictions from the `GRACE-1L-OMAT model <https://gracemaker.readthedocs.io/en/latest/gracemaker/foundation/>`__ on the original tutorial structures. The atoms, gaps and bulk lattice parameters have not been relaxed with this potential. The short fixed separations can impose strong repulsion. The map alone cannot establish a relaxed sliding barrier or the accuracy of the model for this contact.
