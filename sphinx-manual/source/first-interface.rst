Save and recover an exact lattice match
=======================================

Build a periodic LiF(100)/Li₂O(100) bicrystal, export it as a VASP POSCAR and inspect its two chemically distinct contacts.

The :download:`standalone script <../examples/first-interface.py>` runs with the standard CALM installation. Run ``python first-interface.py`` in an empty directory. It writes to ``my-first-interface/``, with the project under ``first-interface.calm/`` and the POSCAR and its JSON companion under ``outputs/``. The tables shown below come from the checkout recipe. For the geometry-only route, see :doc:`getting-started`.

Each slab has two faces. Inside the cell, the top of LiF meets the bottom of Li₂O. Across the periodic boundary, the top of Li₂O meets the bottom of the next LiF slab. Choosing a cut fixes which atoms each face exposes, so the choice affects both contacts.

In this **unrelaxed 88-atom model**, LiF faces oxygen inside the cell and lithium across the boundary. Both gaps start at 1.5 Å.

.. figure:: _static/figures/tutorials/first-interface-cell.svg
   :alt: A wireframe encloses a 40-atom LiF slab below a 48-atom Li₂O slab. Oxygen faces LiF at the interior contact. Lithium terminates the top of the oxide.
   :target: _static/figures/tutorials/first-interface-cell.svg
   :width: 370px

   ASE view of the unrelaxed model. The wireframe outlines one periodic cell. Sphere sizes distinguish the species. The stacking direction points up.

.. _sec-first-interface-run-the-example:

Run the example
---------------

The script builds and exports the structure without a calculator, then saves the search and the model for later inspection. Follow the :doc:`installation guide <install>` to set up CALM. Check the imports in your active environment.

.. code-block:: bash

   python -c "import calm, ase, spglib, sqlalchemy"

CALM includes the input structures. The following command runs the longer checkout recipe from the repository root. If you ran the download, skip this command.

To repeat the checkout recipe, set ``OUTPUT`` in ``examples/recipes/_support.py`` to a fresh directory.

.. code-block:: bash

   python examples/recipes/ionic_interface.py

CALM starts quiet. At the bottom of the script, ``calm.set_verbosity("summary")`` turns on feedback for the run. Follow the steps from surface generation to the two project saves on standard error. Check both gaps on the ``Build`` line. Elapsed times vary.

.. code-block:: text

   Build        Rank 0 · 88 atoms · 42.49 Å² · initial A/B gap 1.5 Å · periodic B/A gap 1.5 Å · 0.00 s

.. _sec-first-interface-load-the-tutorial-structures:

Load the tutorial structures
----------------------------

Read ``run()`` in ``examples/recipes/ionic_interface.py`` from top to bottom. The script uses ``import calm``. To try the excerpts in a notebook, start with an empty directory for your own files.

.. code-block:: python

   from pathlib import Path
   import calm

   root = Path("my-first-interface")
   (root / "outputs").mkdir(parents=True)

For the same feedback in a notebook, call ``calm.set_verbosity("summary")`` after importing CALM. Switch back with ``calm.set_verbosity("quiet")`` or :ref:`enable progress for a single block <sec-selection-follow-a-calculation>`.

.. code-block:: python

   lif = calm.tutorial_structure("lif")
   li2o = calm.tutorial_structure("li2o")

   for bulk in (lif, li2o):
       print(bulk.get_chemical_formula(), bulk.cell.lengths().round(4), "Å")

Each call to ``calm.tutorial_structure()`` returns a fresh ASE ``Atoms`` object. Check the cubic cells before cutting. The script prints ``F4Li4`` with edge 4.0834 Å and ``Li8O4`` with edge 4.6537 Å. Each contains four formula units. These spacings set the mismatch for this example.

.. _sec-first-interface-choose-which-planes-touch:

Choose which planes touch
-------------------------

The signed Miller indices refer to the standardized conventional cell. Here ``(1, 0, 0)`` points the surface normal along positive [100]. Reversing all signs reverses the normal. The top face is on the positive side.

CALM turns [100] onto Cartesian +z and a :ref:`chosen shortest translation <sec-planes-rotate-the-slab-without-straining-it>` onto +x. After matching, another crystal direction can lie along +x. Check both faces when comparing :ref:`termination shifts <sec-planes-distinct-terminations>`.

Set ``layers=4`` for four stacking steps in each crystal. That gives four atomic planes in LiF and eight in Li₂O.

Choose the oxygen face of Li₂O for the contact inside the cell. For this slab thickness, that leaves a lithium plane on the opposite face.

.. code-block:: python

   # A's top meets B's bottom. B's top meets A's bottom across the periodic boundary.
   surface_a = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4).one(
       termination_top="LiF", termination_shift=0,
   )
   surface_b = calm.generate_surfaces(li2o, miller=(1, 0, 0), layers=4).one(
       termination_bottom="O", termination_shift=1,
   )

   for slab in (surface_a, surface_b):
       print(slab.miller, "bottom", slab.termination_bottom, "top", slab.termination_top)

``generate_surfaces()`` returns a ``SurfaceCollection``. Each call to ``.one(...)`` selects a whole slab, including both of its faces. The shifts are ``0`` for LiF (A) and ``1`` for Li₂O (B). These numbers label cuts in the stacking sequence. Check both faces in the output. The label Li₂ counts the two Li sites per primitive surface cell in the outermost plane.

.. code-block:: text

   (1, 0, 0) bottom LiF top LiF
   (1, 0, 0) bottom O top Li₂

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Location
     - Faces that meet
   * - Inside the cell
     - The LiF top face of A meets the oxygen layer on the bottom of B.
   * - Across the periodic boundary
     - The lithium layer on top of B meets the LiF bottom face of the next copy of A.

.. figure:: _static/figures/tutorials/first-interface-contacts.svg
   :alt: Side views at equal scale. O above LiF inside the cell, and the next LiF above Li across the boundary. Both gaps measure 1.5 Å.
   :target: _static/figures/tutorials/first-interface-contacts.svg
   :width: 580px

   The stacking normal points up. Each view shows the two nearest planes on each side of a gap, projected along the second in-plane vector. A symbol can represent several atoms in a column.

CALM does not infer which termination is physically correct.

.. _sec-first-interface-search-for-bounded-coherent-matches:

Search for bounded coherent matches
-----------------------------------

At this point the cuts and terminations are fixed, but the two slabs still have different in-plane spacings. The search compares pairs of integer repeats of those slabs. It does not move the atoms or decide which termination is preferred.

Set the mismatch limit on the **unstrained** cells. A principal Hencky strain is the natural logarithm of a principal stretch. CALM tests the largest absolute value in the plane, a dimensionless measure. In this example the limits are broad enough to keep a small, strongly mismatched pair for comparison with the larger model.

.. code-block:: python

   search = calm.search_interfaces(
       surface_a, surface_b, max_supercell_index=12, max_principal_strain=0.15,
       max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
   )
   print(search.n_admitted, "admitted,", search.n_retained, "retained")

A limit on the number of returned candidates does not shorten the enumeration.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Setting
     - Role in this tutorial
   * - ``max_principal_strain=0.15``
     - Rejects candidates whose largest absolute principal Hencky strain exceeds 0.15.
   * - ``max_supercell_index=12``
     - Allows at most 12 primitive surface cells per side.
   * - ``max_atoms=1000``
     - Rejects candidate interfaces with more than 1000 atoms.
   * - ``max_candidates=500``
     - Caps the number of retained candidates.
   * - ``mismatch_weight=0.5``
     - Gives equal weight to the scaled mismatch and size terms.

Look for ``Complete`` and ``60 admitted, 60 retained``. All 60 matches within the bounds remain available. The call to ``require_best()`` stops before building if the search is empty or retention was capped. A search that stops before testing every requested pair raises ``calm.IncompleteSearchError``. :ref:`Diagnose an empty or incomplete search <sec-selection-diagnose-an-empty-or-incomplete-search>` before changing the strain limit.

.. _sec-first-interface-check-the-chosen-candidate:

Check the chosen candidate
^^^^^^^^^^^^^^^^^^^^^^^^^^

The search can reach the same match through different repeats. See :ref:`how 10∶8 reduces to 5∶4 <sec-derivation-how-the-search-works>` and :ref:`how CALM ranks the distinct matches <sec-ranking-ranking-and-retention>`.

The first two lines of the build example inspect the first ranked match, ``search.best``. The line ``5 4 surface cells, mismatch 0.01916`` gives the indices (``k_a``, ``k_b``) and ``max_principal_strain``. Both unstrained cells are square. Their edge ratio is about 1.0193. The :ref:`side-by-side comparison of the two supercells <sec-derivation-why-five-cells-match-four>` shows why five LiF surface cells match four Li₂O cells.

These bounds are deliberately permissive enough for a first run. They are not recommended settings for every material pair.

.. _sec-first-interface-build-and-export-one-candidate:

Build and export one candidate
------------------------------

The selected match tells us which repeats and vectors to pair, not how much each slab will deform. Here ``alpha=0.5`` shares the logarithmic mismatch equally for the two square repeats. Set the normal gap separately: ``gap=1.5`` places the two faces at that initial separation. Neither choice relaxes the atoms.

.. code-block:: python

   match = search.require_best()
   print(match.k_a, match.k_b, "surface cells, mismatch", round(match.max_principal_strain, 5))

   # Build the first ranked match with 1.5 Å at both contacts.
   interface = match.build(alpha=0.5, gap=1.5)
   cell = interface.to_ase().cell
   print(interface.n_atoms, "atoms, cell lengths", cell.lengths().round(4), "Å")
   print("Angles", cell.angles().round(2), "degrees")
   print("Gaps", interface.gap, interface.periodic_gap, "Å")
   name = "first-interface_0000"
   structure = root / "outputs" / f"{name}.vasp"
   calm.export(interface, structure, metadata="json")

Check the **built** cell against the script output. The first two vectors span the common square. The third includes both slabs and both normal gaps. The second gap, ``periodic_gap``, defaults to ``gap``. Neither contact includes vacuum from an isolated slab.

.. code-block:: text

   88 atoms, cell lengths [ 6.5186  6.5186 17.2691] Å
   Angles [90. 90. 90.] degrees
   Gaps 1.5 1.5 Å

The reported 0.01916 compares the unstrained squares. At equal partition the applied principal logarithmic strains are +0.00958 in LiF and −0.00958 in Li₂O. The first POSCAR vector points along +x. Before strain it follows LiF [0 1 3] and Li₂O [0 −1 −1] in their respective conventional crystals. :ref:`Recover both directions from this build <sec-derivation-recover-crystal-directions>`.

The default fractional translation ``(0.0, 0.0)`` leaves the in-plane registry unshifted.

``calm.export()`` writes the unrelaxed structure as a VASP POSCAR. The writer groups atoms by species. The companion JSON records the candidate and maps each exported atom back to its index in the interface.

.. _sec-first-interface-save-the-match-and-the-structure:

Save the match and the structure
--------------------------------

The search, build and export work without a database. Save both objects if you want to revisit the other matches or recover the exact structure.

.. code-block:: python

   project_dir = root / "first-interface.calm"
   search_name = "lif-li2o-100"
   with calm.open_project(project_dir) as project:
       project.save(search, name=search_name)
       project.save(interface, name=name)
       saved = project.load(name)

.. _sec-first-interface-inspect-the-result:

Inspect the checkout run
------------------------

Open ``first-interface_0000.vasp`` in an atom viewer. Repeat the structure twice along the third cell vector so you can see the contact at the boundary. Compare the outermost planes of the two slabs with the side view above. The script also writes ``interfaces.csv`` and ``run-summary.json``. The notebook excerpts produce just the project, POSCAR and companion JSON.

.. code-block:: text

   examples/recipes/outputs/first-interface/
   ├── first-interface.calm/
   ├── first-interface_0000.vasp
   ├── first-interface_0000.vasp.json
   ├── interfaces.csv
   └── run-summary.json

After running ``python ionic_interface.py`` in ``examples/recipes/``, run
``python validate_poscar.py`` there to check the file against the saved
build with ASE. The recipe verifies the checksum and both identifiers,
then uses ``output_to_source`` to compare the species and coordinates of
all 88 atoms in file order. It also compares the cell vectors.

Reopen the saved build in a new Python session. For the ionic interface recipe, start at the
checkout root. For the download, start where you ran ``first-interface.py``
and set ``root = Path("my-first-interface")`` and
``companion = root / "outputs/first-interface_0000.vasp.json"`` below. Use the same directory
for the project and the export. The two assertions check the saved
structure and the particular match used to construct it.

.. code-block:: python

   import json
   from pathlib import Path
   import calm

   root = Path("examples/recipes/outputs/first-interface")
   companion = root / "first-interface_0000.vasp.json"
   record = json.loads(companion.read_text())["members"][0]
   with calm.open_project(root / "first-interface.calm", read_only=True) as project:
       saved = project.load("first-interface_0000")
   assert saved.scientific_id == record["scientific_id"]
   assert saved.candidate.occurrence_id == record["occurrence_id"]
   print(saved.stage, saved.n_atoms, round(saved.area_A2, 2))

For notebook runs, keep the original ``root``. In the checkout recipe,
compare the atom count and area with ``interfaces.csv``.

.. code-block:: text

   built 88 42.49

The area is in Å². One LiF slab cell has 8 atoms and one Li₂O slab cell has 12. Check the total by counting the copies in the selected match, :math:`5 \times 8 + 4 \times 12 = 88`.

.. _sec-first-interface-what-the-match-tells-you:

What the match tells you
------------------------

Geometric feasibility tells you that both slabs fit in the cell under the chosen strain limit. To assess stability, compare terminations and registries with a suitable potential and consistent energy references. In particular, the two contacts here have different outermost planes, so a cell energy alone cannot resolve the contribution from each contact.

**Try one change.** Rebuild ``search.best`` with ``gap=2.0`` in your notebook. Check ``interface.gap`` and ``interface.periodic_gap`` on the new model. Each gap grows by 0.5 Å, so the cell height grows by 1 Å. The atom count and in-plane area stay the same. To investigate a thicker slab instead, :ref:`preview the available thicknesses <sec-thickness-preview-thickness-before-building>`.

:doc:`Compare candidates <compare>` to see how much mismatch a larger cell can avoid, or :ref:`verify the exported files <sec-exports-check-a-poscar-against-its-saved-build>` before using the structure in another calculation.
