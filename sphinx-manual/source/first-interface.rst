Save and recover an exact lattice match
=======================================

Recover the exact LiF(100)/Li₂O(100) match from :doc:`getting-started`.
In this unrelaxed 88-atom cell, LiF faces oxygen inside the cell and lithium
across the periodic boundary. Both gaps start at 1.5 Å.
See :doc:`read-results` to interpret the frames, contacts and saved selection.

.. figure:: _static/figures/tutorials/first-interface-cell.svg
   :alt: A wireframe encloses a 40-atom LiF slab below a 48-atom Li₂O slab. Oxygen faces LiF at the interior contact. Lithium terminates the top of the oxide.
   :target: _static/figures/tutorials/first-interface-cell.svg
   :width: 370px

   ASE view of the unrelaxed model. The wireframe outlines one periodic cell. Sphere sizes distinguish the species. The stacking direction points up.

.. _sec-first-interface-run-the-example:

Run the example
---------------

Download :download:`first-interface.py <../examples/first-interface.py>`
and run ``python first-interface.py`` in an empty directory. It saves
``my-first-interface/first-interface.calm`` and writes the POSCAR and JSON
to ``my-first-interface/outputs/``. To check the :doc:`installation <install>`, run

.. code-block:: bash

   python -c "import calm, ase, spglib, sqlalchemy"

The checkout recipe is an alternative that also generates the tables below.
Run it from the repository root. For repeat runs, set ``OUTPUT`` in
``examples/recipes/_support.py`` to a fresh directory.

.. code-block:: bash

   python examples/recipes/ionic_interface.py

The recipe enables :ref:`summary output <sec-selection-follow-a-calculation>`.
Check both gaps in the build report.

.. code-block:: text

   Build        Rank 0 · 88 atoms · 42.49 Å² · initial A/B gap 1.5 Å · periodic B/A gap 1.5 Å · 0.00 s

.. _sec-first-interface-load-the-tutorial-structures:

Load the tutorial structures
----------------------------

For a notebook, start in an empty directory.

.. code-block:: python

   from pathlib import Path
   import calm

   root = Path("my-first-interface")
   (root / "outputs").mkdir(parents=True)

.. code-block:: python

   lif = calm.tutorial_structure("lif")
   li2o = calm.tutorial_structure("li2o")

   for bulk in (lif, li2o):
       print(bulk.get_chemical_formula(), bulk.cell.lengths().round(4), "Å")

Each call returns a fresh ASE ``Atoms`` object with four formula units.
The cubic edges are 4.0834 Å for F₄Li₄ and 4.6537 Å for Li₈O₄.

.. _sec-first-interface-choose-which-planes-touch:

Choose which planes touch
-------------------------

CALM aligns the signed [100] normal of the standardized conventional cell
with +z and a :ref:`shortest translation <sec-planes-rotate-the-slab-without-straining-it>`
with +x. Reversing the indices reverses the normal. Recheck the terminations.

Four stacking steps give four LiF planes and eight Li₂O planes. Inspect
:ref:`both faces <sec-planes-distinct-terminations>` before selecting the oxygen termination.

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

Use ``.one()`` to select shifts 0 (LiF) and 1 (Li₂O). Li₂ denotes two
outermost Li sites per primitive surface cell.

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

.. _sec-first-interface-search-for-bounded-coherent-matches:

Search for bounded coherent matches
-----------------------------------

The :doc:`search <matching>` compares unstrained surface cells at fixed
terminations. The broad principal Hencky strain limit keeps a strongly
mismatched pair for comparison.

.. code-block:: python

   search = calm.search_interfaces(
       surface_a, surface_b, max_supercell_index=12, max_principal_strain=0.15,
       max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
   )
   print(search.n_admitted, "admitted,", search.n_retained, "retained")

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

All 60 admitted matches were retained. Before building, ``require_best()``
checks for an :ref:`empty or truncated search <sec-selection-diagnose-an-empty-or-incomplete-search>`.

.. _sec-first-interface-check-the-chosen-candidate:

Check the chosen candidate
^^^^^^^^^^^^^^^^^^^^^^^^^^

The :ref:`highest-ranked match <sec-ranking-ranking-and-retention>`
pairs :ref:`five LiF cells with four Li₂O cells <sec-derivation-why-five-cells-match-four>`.
The unstrained edge ratio is 1.0193. A :ref:`10∶8 repeat <sec-derivation-how-the-search-works>`
gives the same match.

.. _sec-first-interface-build-and-export-one-candidate:

Build and export one candidate
------------------------------

Share the logarithmic mismatch equally and leave the fractional registry at (0, 0).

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

The third vector spans both slabs and both gaps. By default, ``periodic_gap`` equals ``gap``.

.. code-block:: text

   88 atoms, cell lengths [ 6.5186  6.5186 17.2691] Å
   Angles [90. 90. 90.] degrees
   Gaps 1.5 1.5 Å

The unstrained mismatch of 0.01916 gives applied strains of +0.00958 in
LiF and −0.00958 in Li₂O. The first POSCAR vector now follows +x.
Its :ref:`original directions <sec-derivation-recover-crystal-directions>`
were LiF [0 1 3] and Li₂O [0 −1 −1]. The JSON companion maps the
species-grouped POSCAR atoms back to their interface indices.

.. _sec-first-interface-save-the-match-and-the-structure:

Save the match and the structure
--------------------------------

Save the search to revisit alternatives and the build to recover this geometry.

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

Repeat ``first-interface_0000.vasp`` twice along the third vector to see the
boundary contact. The checkout recipe also writes CSV and summary files.

.. code-block:: text

   examples/recipes/outputs/first-interface/
   ├── first-interface.calm/
   ├── first-interface_0000.vasp
   ├── first-interface_0000.vasp.json
   ├── interfaces.csv
   └── run-summary.json

In ``examples/recipes/``, run ``python validate_poscar.py`` after the recipe
to :doc:`verify the POSCAR <exports>` against the saved build.

The block below checks both IDs for the checkout recipe from the repository
root. **For the download or notebook**, stay in the original working directory
and replace both path assignments with ``root = Path("my-first-interface")``
and ``companion = root / "outputs/first-interface_0000.vasp.json"``.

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

Both routes should give the same stage, atom count and area.

.. code-block:: text

   built 88 42.49

The slab cells contain 8 and 12 atoms, giving :math:`5 \times 8 + 4 \times 12 = 88` atoms over a contact area of 42.49 Å².

.. _sec-first-interface-what-the-match-tells-you:

What the match tells you
------------------------

Geometric agreement alone cannot establish stability or separate the two
contact energies. Compare terminations and registries with consistent references.

Rebuild with ``gap=2.0``. Both gaps grow by 0.5 Å, increasing the height by
1 Å at fixed area and atom count. To change slab thickness instead,
:ref:`preview the available thicknesses <sec-thickness-preview-thickness-before-building>`.

:doc:`Compare candidates <compare>` to see how much mismatch a larger cell can avoid, or :ref:`verify the exported files <sec-exports-check-a-poscar-against-its-saved-build>` before using the structure in another calculation.
