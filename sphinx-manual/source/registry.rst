Periodic contacts and registry
==============================

For a runnable example, see :doc:`construction and registry refinement <building>`. The API entry for :ref:`RegistrySettings <sec-search-api-registrysettings>` lists the corresponding inputs or result fields.

The :doc:`common cell <partition>` fixes the in-plane strain. Two normal spacings and a lateral translation specify the positions of the slabs.

The :download:`standalone script <../examples/registry.py>` builds the square match and checks periodic translation.

.. _sec-registry-two-gaps-per-repeat:

Two gaps per repeat
-------------------

Take A below B. The interior contact joins A’s top to B’s bottom. The other joins B’s top to the next A bottom across the periodic boundary. In the square example these expose O and Li, respectively, to LiF. The two normal separations can be equal even though the contact planes differ.

Let :math:`h_A,h_B` be the spans between outermost occupied planes and :math:`g,g_{\rm periodic}` the interior and boundary separations, all in Å.

The builder applies the in-plane maps to every site, leaving normal coordinates unchanged. It removes the isolated slabs' vacuum and translates the two blocks. For original normal coordinates :math:`z_i`, the new positions are

.. math::

   \begin{aligned}
   z'_{A,i}&=z_{A,i}-\min z_A,\\
   z'_{B,i}&=z_{B,i}-\min z_B+h_A+g.
   \end{aligned}

The repeat height is the sum of the two occupied spans and both gaps,

.. math::

   c=h_A+g+h_B+g_{\rm periodic}.

``gap`` separates A's top plane from B's bottom plane. ``periodic_gap`` separates B's top plane from A's bottom plane in the next image. It defaults to ``gap``. For the :doc:`first interface <first-interface>`, :math:`6.125+1.5+8.144+1.5=17.269` Å. Either gap can be set independently. These spacings are projections onto the normal. A lateral offset changes the nearest interatomic distance even at fixed spacing.

.. _sec-registry-registry-coordinates:

Registry coordinates
--------------------

Slide B parallel to the interface while holding A fixed. This changes the lateral alignment of the facing planes without changing either normal spacing or the strain. Let the common basis in Å be :math:`\mathbf X=[\mathbf x_1\ \mathbf x_2]`. A fractional registry coordinate

.. math::

   \mathbf q=(q_1,q_2)^{\mathsf T},
   \qquad
   \mathbf q\in[0,1)^2,

defines the rigid translation

.. math::

   \mathbf t=\mathbf X\mathbf q.

Both contacts change together. Measured from the lower to the upper block, the change in interior shift is :math:`+Xq` and the change across the periodic boundary is :math:`-Xq`. A single translation cannot tune them independently.

For a build, CALM reduces each fractional component modulo one, rounds to eight decimal places, and wraps again. A value such as ``0.999999999`` therefore canonicalizes to ``0.0``. This is a numerical convention for recording the built state, not a physical threshold. Fractional coordinates are periodic,

.. math::

   \mathbf q
   \sim
   \mathbf q+
   \begin{pmatrix}m\\n\end{pmatrix},
   \qquad
   m,n\in\mathbb Z.

Therefore opposite edges of the unit square represent the same registry state.

.. _sec-registry-follow-an-oxygen-across-the-boundary:

Follow an oxygen across the boundary
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Take a site at fractional position :math:`f` in the primitive surface cell and one of its integer copies :math:`n`. In a supercell with integer map :math:`K` its fractional coordinate is :math:`K^{-1}(f+n)`. Multiplying by the supercell basis :math:`SK` recovers the position :math:`S(f+n)` in the primitive basis :math:`S`. Applying the same linear map to the cell and its sites preserves those fractions. For side B, add :math:`q` and reduce each component modulo one.

The bottom oxygen in the Li₂O slab has :math:`f=(1/2,1/2)^{\mathsf T}`. With :math:`K_B=-2I` its four images have each coordinate equal to :math:`1/4` or :math:`3/4`. Translating Li₂O by a quarter of the first cell vector moves these sites by :math:`6.5186/4=1.6297` Å. Their first coordinates become :math:`1/2` and 0 as the sites at :math:`3/4` cross the periodic boundary. The slider varies this shift while holding LiF and the cell fixed.

.. raw:: html

   <figure class="calm-figure calm-registry">
   <p><a href="_static/figures/site/lif-li2o-registry.svg"><img alt="LiF(100) and Li₂O(100) viewed down the surface normal. Small Li dots and larger F dots form a tilted net. Oxygen rings form a square net. The outline marks one common cell." src="_static/figures/site/lif-li2o-registry.svg"/></a></p>
   <div class="registry-controls" hidden="hidden">
   <label for="registry-x">Shift Li₂O</label>
   <input id="registry-x" max="1" min="0" step="0.01" type="range" value="0"/>
   <output for="registry-x">0.00</output>
   </div>
   <figcaption>The square outlines one repeat of the 88-atom cell viewed along the surface normal. Rings mark oxygen in the bottom plane of Li₂O above lithium and fluorine in the top plane of LiF. The solid segments connect unlike neighbours. Translating LiF by one such segment exchanges species. A shift of one cell width restores the original registry.</figcaption>
   </figure>

Print and the linked SVG show the default state.

**Build the square match in Python**

This setup runs without a calculator or project. If you already have ``match`` and ``interface`` from the :ref:`worked derivation <sec-derivation-how-the-search-works>`, continue with the oxygen coordinates below.

.. code-block:: python

   import calm

   a = calm.generate_surfaces(
       calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4
   ).one(termination_top="LiF", termination_shift=0)
   b = calm.generate_surfaces(
       calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
   ).one(termination_bottom="O", termination_shift=1)

   search = calm.search_interfaces(
       a, b, max_principal_strain=0.15, max_candidates=500
   )
   match = search.top(1)[0]
   interface = match.build(alpha=0.5, gap=1.5)
   print(interface.n_atoms, round(interface.area_A2, 2))

The output ``88 42.49`` gives the atom count and the area of one contact in Å². The two initial gaps are both 1.5 Å.

Compare a quarter-cell shift with the same shift plus one full period.

.. code-block:: python

   import numpy as np

   for q1 in (0.0, 0.25, 1.25):
       shifted = match.build(alpha=0.5, gap=1.5, translation=(q1, 0.0))
       cell = shifted.to_ase()
       oxygen = cell.numbers == 8
       z = cell.positions[:, 2]
       bottom = oxygen & np.isclose(z, z[oxygen].min())
       x = cell.get_scaled_positions()[bottom, 0]
       print(shifted.translation, np.unique(x.round(6) % 1).tolist())

.. code-block:: text

   (0.0, 0.0) [0.25, 0.75]
   (0.25, 0.0) [0.0, 0.5]
   (0.25, 0.0) [0.0, 0.5]

:ref:`Move Li₂O across the square and oblique cells together <sec-oblique-move-the-oxide-across-both-cells>`. Try half of each cell vector in turn. The oxygen pattern repeats after a half-step along either vector in the square, and only along the first vector in the oblique cell. The :ref:`energy maps <sec-landscapes-registry-energy-landscapes>` show why the two energies can still repeat together.
