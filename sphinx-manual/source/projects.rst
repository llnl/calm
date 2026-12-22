Snapshot projects
=================

A project stores named snapshots of inputs, searches and results.
Run :download:`projects.py <../examples/projects.py>` in an empty directory
to create two copper studies, one for geometry and one for ASE EMT.

.. _sec-projects-choose-the-project-scope:

Choose the project scope
------------------------

Omit the potential to save a search and build in a geometry-only project.

.. code-block:: python

   import calm

   surface = calm.generate_surfaces(
       calm.tutorial_structure("cu"), miller=(1, 0, 0), layers=2
   ).one()
   search = calm.search_interfaces(surface, surface, max_supercell_index=1)
   interface = search[0].build()

   with calm.open_project("geometry.calm") as project:
       project.save(search, name="cu-search")
       project.save(interface, name="cu-interface")
       print(project.names())

The :ref:`scope <sec-project-api-open-project>` is permanent. A geometry-only
project rejects calculator-dependent objects, even slabs cut from optimized
bulks. To store both geometry and energies, supply the potential at creation.

.. code-block:: python

   potential = calm.Potential("ase", "EMT")
   energy = calm.evaluate_energy(interface, potential=potential)
   with calm.open_project("cu-emt.calm", potential=potential) as project:
       project.save(interface, name="cu-interface")
       project.save(energy, name="cu-total")
       print(project.load("cu-total").total_energy_eV)

Reopen by path to recover ``project.potential`` (or ``None``).
Passing ``potential=`` also checks the model, effective settings and
checksums of explicit local files. Keep those files separately. A model
name or a borrowed calculator alone cannot verify the loaded weights.

Use a separate project for a different potential. Conflicting or
unidentified results and their dependencies fail together. Standalone
calculations remain independent.

.. _sec-projects-find-a-saved-result:

Find a saved result
-------------------

.. _sec-projects-recover-the-match-used-in-a-build:

Recover the match used in a build
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The :ref:`LiF/Li₂O recipe <sec-first-interface-save-the-match-and-the-structure>` saves the retained alternatives
and the build’s partition, registry and gaps. From the checkout root,
recover the chosen occurrence even when several matches share a size.

.. code-block:: python

   from pathlib import Path
   import calm

   root = Path("examples/recipes/outputs/first-interface")  # checkout recipe
   # For the downloaded script, use Path("my-first-interface") instead.
   with calm.open_project(root / "first-interface.calm", read_only=True) as reader:
       saved = reader.load("first-interface_0000")
       matches = reader.load("lif-li2o-100")
   chosen, = [c for c in matches if c.occurrence_id == saved.candidate.occurrence_id]
   print(chosen.k_a, chosen.k_b, saved.n_atoms)

Expect ``5 4 88``. To :ref:`rebuild <sec-building-construct-one-candidate>`,
use ``candidate = chosen``. Regenerating floating-point inputs can change IDs.

.. _sec-projects-browse-by-material-and-surface:

Browse by material and surface
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

``project.summary()`` includes unnamed dependencies. It counts aliases
separately and groups attempts by status. A candidate shared by two searches has one identity
and two occurrences. Results without scientific IDs count by snapshot.

Follow the copper search from its automatically retained material and surface.

.. code-block:: python

   with calm.open_project("geometry.calm", read_only=True) as reader:
       print(reader.summary())
       materials = reader.materials().page()
       print(materials)
       copper, = [row for row in materials if row.details["formula"] == "Cu"]
       face, = reader.surfaces(material=copper, miller=(1, 0, 0)).page()
       match, = reader.searches(surface=face).page()
       print(match.names, match.details["n_retained"])
       choices = reader.candidates(search=match)
       page = choices.page(offset=0, limit=10)
       print(page)
       selected = reader.load(page[0])

   rebuilt = selected.build()

The single-item assignments require unique matches. Otherwise inspect the
page for both termination labels, shift and ordered A-top/B-bottom faces.
The selected search retains its order, ordinals and ranks.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Inventory
     - What to inspect
   * - ``materials()``
     - Reduced formulas and bulk optimization states
   * - ``surfaces()``
     - Exact material, Miller indices, top and bottom terminations
   * - ``searches()``
     - Ordered surface pairs, admitted and retained counts
   * - ``candidates()``
     - Unique identities, or individual occurrences with ``occurrences=True``
   * - ``structures()``
     - Interfaces with stage ``"built"`` or ``"relaxed"``
   * - ``results()``
     - Saved calculations, status and convergence where available

.. _sec-projects-compare-geometry-and-composition:

Compare geometry and composition
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Filter or sort by scalar :ref:`descriptors <sec-materials-characterize-a-material-or-slab>`.
Read compositions and ordered contacts from each row.

.. code-block:: python

   current = interface.characterize()
   print(current["contacts"], current["gap_A"], current["periodic_gap_A"])
   with calm.open_project("geometry.calm", read_only=True) as reader:
       view = reader.structures().where("area_A2", ">", 0, unit="Å²")
       row, = view.order_by("cell_height_A").page().to_rows()
       assert row["contacts"] == current["contacts"]
       print(row["units"], row["provenance"])
       print(reader.surfaces().where("bulk_formula_units", "is_missing").count())

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Inventory
     - Examples of scalar filters and units
   * - All three
     - ``reduced_formula``, ``n_atoms``, ``n_formula_units`` for the actual cell
   * - Materials
     - ``lattice_a_A`` (Å), ``alpha_deg`` (°), ``cell_volume_A3``, ``volume_per_atom_A3``, ``volume_per_formula_unit_A3`` (Å³), ``total_mass_amu`` (u), ``mass_density_g_cm3`` (g/cm³), ``spacegroup_number``, ``spacegroup_symbol``, ``crystal_system``
   * - Surfaces
     - ``area_A2`` (Å²), ``cell_height_A``, ``slab_thickness_A``, ``vacuum_A`` (Å), ``symmetric_termination``, ``max_complete_bulk_formula_units``, ``bulk_composition_compatible``, ``reservoir_status``
   * - Structures
     - ``area_A2`` (Å²), ``cell_height_A``, ``gap_A``, ``periodic_gap_A`` (Å), ``alpha``, ``registry_u``, ``registry_v``, ``strain_a_rms``, ``strain_b_rms`` (dimensionless)

Area and height describe the current cell. Gaps, fractional registry and
RMS principal Hencky strains per side describe the :doc:`initial build <building>`
even after relaxation. Contacts run A-top/B-bottom, then B-top/A-bottom.

To find a named energy result in the EMT project, use its inventory.

.. code-block:: python

   with calm.open_project("cu-emt.calm", read_only=True) as reader:
       results = reader.results(visibility="named")
       print(results.count())
       result, = results.page()
       energy = reader.load(result)
       print(result.names, energy.total_energy_eV)

.. _sec-projects-choose-how-much-optimization-detail-to-keep:

Choose how much optimization detail to keep
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Choose retention before bulk optimization or interface relaxation.
Inspect ``result.retained`` even after a step limit. Energy evaluation
keeps final values only. Manual energies may lack a measurement.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Level
     - Evidence
   * - ``"final"`` (default)
     - Terminal energy in eV, available raw Cartesian calculator forces in eV/Å and available stress in eV/Å³
   * - ``"history"``
     - Final evidence and per-step energy and maximum raw atomic force, starting at step zero
   * - ``"trajectory"``
     - History and an external ASE trajectory including initial and terminal frames

Stress follows ASE Voigt order xx, yy, zz, yz, xz, xy. Raw forces precede
constraints and can differ from the optimizer residual. Missing properties
remain ``None``. Retention and saving request no additional properties.

.. code-block:: python

   trial = calm.relax_interface(
       interface, potential=potential, steps=3,
       retention="trajectory", trajectory="scratch/cu.traj",
   )
   with calm.open_project("trial.calm", potential=potential) as project:
       project.save(trial, name="relaxation")

   with calm.open_project("trial.calm", read_only=True) as reader:
       runs = reader.results().where("has_forces", "==", True)
       print(runs.page().to_rows())
       detail = reader.load("relaxation").retained
       print(detail.level, detail.history[-1])

   reference = detail.trajectory
   if reference.verify() == "match":
       with reference.open() as frames:
           print(len(frames), frames[-1].cell)

Filter on ``retention``, ``history_steps`` (including step zero), ``has_forces``
and ``has_stress``. A calculation’s ``retention="final"`` overrides the
current handle’s ``retention="history"``.

Write trajectories to new external files. Final results remain available
without them. For moved files, pass ``remap={old_directory: new_directory}``
to ``verify()`` and ``open()`` with an exact directory match. Verification
reports ``missing``, ``changed``, ``unverified`` or ``match``. Use ``check=False``
for existence alone. Opening checks SHA-256, ownership and frame order.
Project cleanup leaves external files in place.

.. _sec-projects-browse-larger-studies:

Browse larger studies
^^^^^^^^^^^^^^^^^^^^^

Choose ``visibility="all"`` (default), ``"named"`` or ``"unnamed"``.
While open, request ``inventory.page(offset=0, limit=20)`` with a limit
of 1–200. If ``page.has_more``, advance by ``len(page)``. Pages support
``to_rows()`` and ``to_dataframe()`` after closing. Refresh stale inventories.

For ``variants > 1``, choose an exact row from ``inventory.expand(entry).page()``
before loading. Pass even an unnamed search row to ``reader.candidates(search=match)``
to :doc:`query its occurrences <queries>` without rematching.

Function reference
------------------

.. py:calm-function:: calm.open_project

   Open a local study. Use a context manager to close the project after reading or writing. See :ref:`parameters and return type <sec-project-api-open-project>`.
