Snapshot projects
=================

**Choose geometry or energy scope**
   Declare the potential at project creation when you plan to save calculator-backed results. :ref:`open_project <sec-project-api-open-project>`.

**Recover a build**
   Load the named structure and use its candidate occurrence to recover the selected match. :ref:`Project load <sec-methods-project-load>`.

A local project stores named snapshots of inputs, searches and results. Standalone calculations and ASE export do not require a project.

The :download:`standalone script <../examples/projects.py>` creates both copper projects used in the following sections. Install the ``science`` and ``project`` extras and run it in an empty directory.

.. _sec-projects-choose-the-project-scope:

Choose the project scope
------------------------

Decide at creation whether the study will include calculator results. Opening a project is passive. It does not start recording or change how standalone calculations run.

For a structure-only study, omit the potential. This example builds a copper interface from an exact search member and saves both objects.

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

A geometry-only project stays geometry-only. You can generate, save and export structures without a calculator. You cannot attach a potential later or save an object that depends on a calculation, including a surface made from an optimized bulk.

To keep energy results, supply the study's potential when creating the project. The same project can hold the original geometry.

.. code-block:: python

   potential = calm.Potential("ase", "EMT")
   energy = calm.evaluate_energy(interface, potential=potential)
   with calm.open_project("cu-emt.calm", potential=potential) as project:
       project.save(interface, name="cu-interface")
       project.save(energy, name="cu-total")
       print(project.load("cu-total").total_energy_eV)

Reopen by path to recover the original scope. ``project.potential`` returns the saved declaration or ``None``. Supplying a potential on reopen checks it against that declaration. A different potential requires a separate project. CALM checks the model, effective settings and checksums of explicitly supplied local weight or parameter files. Preserve those files separately. A provider model name identifies the declared model only. For a local file-backed model use ``potential=`` so CALM can check the files used for the calculation. A borrowed calculator without sufficient evidence cannot prove which weights it loaded.

The scope applies to individual calculations, explicit saves and their dependencies. A conflicting or unidentified result is rejected without publishing a partial snapshot. You can still use a standalone calculator outside the project.

.. _sec-projects-find-a-saved-result:

Find a saved result
-------------------

.. _sec-projects-recover-the-match-used-in-a-build:

Recover the match used in a build
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

In the :ref:`first lesson <sec-first-interface-save-the-match-and-the-structure>`, saving the search keeps the other retained choices. Saving the build also keeps its strain sharing, registry and gaps. From the checkout root, reopen the script’s project and locate the selected occurrence in that search. The check works even if several matches have the same size.

.. code-block:: python

   from pathlib import Path
   import calm

   root = Path("examples/work/first-interface")  # numbered checkout example
   # For the downloaded script, use Path("my-first-interface") instead.
   with calm.open_project(root / "first-interface.calm", read_only=True) as reader:
       saved = reader.load("first-interface_0000")
       matches = reader.load("lif-li2o-100")
   chosen, = [c for c in matches if c.occurrence_id == saved.candidate.occurrence_id]
   print(chosen.k_a, chosen.k_b, saved.n_atoms)

Expect ``5 4 88``. To change one parameter, :ref:`rebuild this candidate <sec-building-construct-one-candidate>` with ``candidate = chosen``. Compare identifiers within the saved study. Independently regenerated floating-point inputs can yield different identifiers.

.. _sec-projects-browse-by-material-and-surface:

Browse by material and surface
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Start with ``project.summary()`` to see the scientific inventories and recorded outcomes. Counts include unnamed dependencies. Multiple names for one search increase the name count only. A candidate shared by two searches contributes one candidate identity and two occurrences. Results without a scientific identity count once per distinct saved snapshot. Attempts are counted by status.

Reopen the geometry example above. The material and surface were retained automatically with the search. Follow them to the exact match without knowing a saved name.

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

The single-item assignments above check that the example has just one matching surface and search. For a larger study, inspect the page before choosing. Surface rows show both termination labels and the shift. Search rows show A's top face and B's bottom face in order. A selected search preserves its original order, ordinal and rank.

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

Use the same :ref:`characterization <sec-materials-characterize-a-material-or-slab>` fields on objects and inventory rows. Scalar descriptors support filtering and sorting. Read compositions and ordered contact pairs from each row.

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

The ordered contacts are A top with B bottom, then B top with A bottom across the periodic boundary. Area and height describe the current cell. Both gaps, fractional registry and per-side RMS principal Hencky strains describe construction even after relaxation. The default build uses equal gaps. Set ``periodic_gap`` explicitly for unequal spacing. At ``alpha=0``, A is unstretched. At ``alpha=1``, B is unstretched. Strain filters also accept ``%``.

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

``calm.optimize_bulk()`` and ``calm.relax_interface()`` accept a ``retention`` level. Inspect ``result.retained`` for the actual evidence, including when the optimizer reaches its step limit. ``calm.evaluate_energy()`` keeps final values only. A manually supplied energy can lack a retained measurement.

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

Stress uses ASE Voigt order xx, yy, zz, yz, xz, xy. Raw forces precede constraint adjustments and can differ from the optimizer residual. Missing properties are ``None``. Retention never asks the provider for another property. Choose the detail before running. Saving a result later preserves the evidence it already has.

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

Filter result inventories by ``retention``, ``history_steps`` (including step zero), ``has_forces`` and ``has_stress``. For managed relaxation, set the default for the current handle with ``calm.open_project(path, retention="history")``. Override it with ``project.calculate(interface, operation="relax_interface", retention="final")``. An explicit calculation choice takes precedence. Opening a project leaves standalone calculations unaffected.

Choose a new trajectory path outside the project. Existing files are protected. The project stores an absolute external reference, owner, frame count and SHA-256 checksum. You can move the project and inspect final results without the file. If you moved the file too, pass the same ``remap={old_directory: new_directory}`` to ``verify()`` and ``open()``. The old directory must match exactly. ``verify()`` reports ``"missing"``, ``"changed"``, ``"unverified"`` or ``"match"``. Use ``check=False`` for an existence check only. ``open()`` verifies the checksum, ownership and frame order before use. Keep or remove external files independently of project cleanup.

.. _sec-projects-browse-larger-studies:

Browse larger studies
^^^^^^^^^^^^^^^^^^^^^

* Use ``visibility="all"`` (the default), ``"named"`` or ``"unnamed"`` to control which saved snapshots appear. Naming an input leaves its dependencies intact.
* Request ``inventory.page(offset=0, limit=20)`` while the project is open. Offsets start at zero. Limits range from 1 to 200. If ``page.has_more`` is true, the next offset is ``page.offset + len(page)``. Inspect ``page.to_rows()`` or use ``page.to_dataframe()`` with pandas installed. Pages remain usable after closing. Request a fresh inventory if a concurrent write makes the view stale.
* An entry with ``variants > 1`` groups distinct saved evidence. Use ``inventory.expand(entry).page()`` to see the exact alternatives before calling ``reader.load(choice)``. A saved dependency can have no name. Pass its row directly to ``reader.candidates(search=match)``. Loading a candidate from this page reads the selected occurrence without rebuilding the search.

Function reference
------------------

.. py:calm-function:: calm.open_project

   Open a local study. Use a context manager to close the project after reading or writing. See :ref:`parameters and return type <sec-project-api-open-project>`.
