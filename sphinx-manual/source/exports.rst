Export and reproducibility
==========================

**Export coordinates or a table**
   Select a named object or an ordered set of rows and write outside the project. :ref:`export <sec-exceptions-export>`.

**Verify inputs and outputs**
   Save a manifest and check it with the same calculator declaration when needed. :ref:`verify_manifest <sec-exceptions-verify-manifest>`.

Create ``geometry.calm`` and ``cu-emt.calm`` using the first two examples in :doc:`projects`. Exported coordinates can be read by other atomistic simulation tools. Keep the manifest to identify the saved calculation.

The :download:`standalone script <../examples/exports.py>` creates the copper projects, exports structures and verifies the manifests.

.. _sec-exports-export-files:

Export files
------------

Use ``calm.export()`` for a single POSCAR, a batch of structures, a CSV table or a Matplotlib figure. Choose a path outside the project directory. The return value is a tuple of absolute paths, with the requested outputs first and any companions last. Existing files are protected.

.. code-block:: python

   import calm

   with calm.open_project("geometry.calm", read_only=True) as reader:
       interface = reader.load("cu-interface")
   poscar, companion = calm.export(interface, "outputs/POSCAR", metadata="json")
   print(poscar, companion)
   with calm.open_project("geometry.calm") as project:
       view = project.structures().order_by("area_A2").page()
       table, = calm.export(view, "outputs/structures.csv")
       batch = [project.load(entry) for entry in view]
       files = calm.export(batch, "outputs/cells", metadata="yaml", track_in=project)
       print(table, files, project.history("cu-interface")[-1]["files"])

A batch keeps the supplied order, including repeats. Filenames start at ``000000.POSCAR``. Build candidates explicitly before exporting. Within a POSCAR, CALM groups atoms by species. Use the companion's zero-based ``output_to_source`` array to map each file position to its original atom. Check the cell, periodicity and supported constraints when transferring to another code. POSCAR cannot preserve arbitrary ASE arrays or nested metadata.

.. _sec-exports-check-a-poscar-against-its-saved-build:

Check a POSCAR against its saved build
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Using ``root``, ``saved`` and ``chosen`` from :ref:`the reopened lesson <sec-projects-recover-the-match-used-in-a-build>`, verify that the file matches its companion and that the companion refers to the chosen build. Run these checks before transferring the coordinates.

.. code-block:: python

   path = root / "first-interface_0000.vasp"
   calm.verify_export(path, source=saved)
   member, = calm.read_export_metadata(path.with_suffix(".vasp.json"))["members"]
   assert member["occurrence_id"] == chosen.occurrence_id

Verification checks the checksum, scientific and occurrence IDs, site permutation,
species order, cell and Cartesian positions against the original structure.
The absolute coordinate tolerance is 10⁻¹⁰ Å. Use a single JSON or YAML
companion beside the POSCAR. See :ref:`export formats and options <sec-exceptions-export>`.

.. _sec-exports-export-multiple-results:

Export multiple results
^^^^^^^^^^^^^^^^^^^^^^^

Omit ``metadata`` to write only the requested files. With ``"json"`` or ``"yaml"``, a batch has one ``metadata.json`` or ``metadata.yaml`` by default. Pass ``per_member=True`` for one companion per structure. CALM writes JSON companions with two-space indentation and keeps symbols such as Å and Li₂O readable. Companions use relative filenames and include SHA-256 checksums.

CSV exports use the supplied rows in order. Missing columns on a CALM page become empty cells. For a figure, use ``calm.export(figure, "outputs/plot.pdf")`` with the desired file extension.

Tracking is optional. ``track_in=project`` logs paths, checksums and links to already saved inputs, including positions loaded from a selection. CALM publishes the requested data files first, then their companions, and records tracking only after all files are present. Each filename is created without replacing an existing file. A multi-file export can be interrupted between files.

After an interruption, treat the output as incomplete until you have checked every requested path. For example, a POSCAR exported with ``metadata="json"`` needs ``POSCAR.json`` beside it. Check each member's filename and SHA-256 against the companion and confirm the expected member count. Compare the ordered ``scientific_id`` and ``occurrence_id`` values, where available, with your requested structures. For per-member metadata check every companion. Without metadata, compare with the original input list. If tracking was requested, match the export entry in ``project.history()`` by directory, filenames and checksums. A complete set of files can exist before history is committed. If you cannot identify the output confidently, retry.

Keep the original files and any hidden staging directory in place. Once the original process has stopped, retry from the same saved inputs in a fresh, empty directory such as ``outputs/retry-1/POSCAR``. Check the returned paths before using them. Existing paths cause a ``FileExistsError``.

.. _sec-exports-check-reproducibility:

Check reproducibility
---------------------

Use the copper energy project and its ASE EMT calculator. Export one saved result by name or inventory entry. Omit ``result`` for the entire project. Use a ``.gz`` suffix for compressed JSON Lines.

.. code-block:: python

   potential = calm.Potential("ase", "EMT")
   with calm.open_project("cu-emt.calm", read_only=True) as reader:
       single = reader.export_manifest("outputs/energy.jsonl.gz", result="cu-total")
       full = reader.export_manifest("outputs/full.jsonl.gz")
   for path in (single, full):
       report = calm.verify_manifest(path, potential=potential)
       print(report["status"], report["counts"])
       print([item for item in report["checks"] if item["status"] != "match"])

The selected manifest includes the exact inputs, retained calculation evidence and relevant attempts. It identifies positions in originating searches and selections. Export the full study to retain other members, prior versions and separate exports.

Verify trusted files only. CALM checks internal fingerprints and file checksums, compares software and effective calculator settings and reads referenced files without running calculations. Pass ``remap={"/old/models": "/new/models"}`` to relocate a specific directory. Omit the potential for a geometry project. Missing evidence, including unidentified model weights, yields ``unverifiable``. A known difference takes precedence and yields ``mismatch``. Corrupt documents raise an exception. A ``match`` describes recorded evidence and cannot guarantee identical numerical results or establish authorship.

Review metadata, paths and diagnostics before sharing. CALM refuses common credential patterns, but arbitrary user text can still contain sensitive data.

.. _sec-exports-reuse-a-verified-calculation:

Reuse a verified calculation
----------------------------

Use ``project.calculate()`` to run one calculation with the project's fixed potential and record the outcome. It evaluates a raw total energy in eV by default. Ask for reuse on a later call and inspect the decision in history.

.. code-block:: python

   with calm.open_project("cu-emt.calm") as project:
       target = project.load("cu-interface")
       first = project.calculate(target)
       second = project.calculate(target, reuse=True)
       print(first.total_energy_eV, second.total_energy_eV)
       print(project.history(second)[-1]["reuse"]["reason"])

Use ``operation="relax_interface"`` with ``settings=calm.RelaxSettings(...)`` for relaxation. The default ``reuse=False`` runs a fresh calculation. A verified match requires the exact input, settings, implementation, calculator and requested retention. A missing or changed trajectory prevents reuse at that retention level. Failed and unconverged calculations remain in history. A saved standalone result lacks a managed execution record.

CALM can verify the built-in ASE provider in the current interpreter.
An isolated worker or a provider such as GRACE can have a known calculator
specification while the implementation remains unverifiable.

.. code-block:: python

   request = dict(name="terminal", operation="evaluate_energy")
   check = project.check_reuse(target, **request)
   print(check["decision"], check["reason"], check["attempt_id"])

For an unverifiable named result, independently review the software and
model evidence before proceeding. To record the decision, pass a nonempty
review reason as ``accept_unverified`` with ``reuse=True`` and the same name,
input and settings to ``project.calculate()``. History records the reason
in ``reuse["accepted_reason"]``. This leaves the original evidence
unverifiable. An incompatible input, setting, implementation or retention
requirement still blocks reuse. Reusing a trajectory preserves its file and owner.

.. _sec-exports-naming-and-lineage:

Naming and lineage
------------------

Use exact names that describe each structure or result. Saving identical content under the same name is safe. Choose a new name for changed content, such as ``Cu-100-8L`` after ``Cu-100-6L``. Existing consumers keep their inputs. ``load()`` returns the stored object without rerunning the calculation.

.. code-block:: python

   with calm.open_project("cu-emt.calm", read_only=True) as reader:
       print(reader.potential)
       restored = reader.load("cu-interface")
       inputs = reader.lineage(restored, direction="upstream")
       uses = reader.lineage("cu-interface", direction="downstream")
       print(inputs.to_rows())
       print(uses.to_rows())
       print(reader.history("cu-interface"))

   atoms = restored.to_ase()

``project.lineage()`` follows scientific dependencies upstream and consumers downstream. The default ``direction="both"`` includes both views. Nodes carry names and content IDs. Edge roles and zero-based ordinals distinguish ordered inputs. Check the actual termination, cell, convergence and energy convention before interpreting a result.

``project.history()`` shows recorded attempts. Use an exact name or object to find producers with ``direction="upstream"`` and consumers with ``direction="downstream"``. Omit the object to see the project's recorded activity. Repeated calculations can share an output and still have distinct attempts. A failed calculation can have no output. Saving a standalone result creates no execution record, so the example above prints an empty history even though the energy appears in downstream lineage.

Function reference
------------------

.. py:calm-function:: calm.export

   Write structures, tables or plots and return the paths of the files created. See :ref:`parameters and return type <sec-exceptions-export>`.
