Export and reproducibility
==========================

Run :download:`exports.py <../examples/exports.py>` to create the
:doc:`copper projects <projects>`, export their structures and verify the manifests.

.. _sec-exports-export-files:

Export files
------------

Export a POSCAR, batch, CSV or figure outside the project. ``calm.export()``
returns absolute paths, outputs first and companions last. Existing paths
raise ``FileExistsError``. Candidate, search and registry ``write_table()``
calls also publish complete CSV files outside projects. Pass ``overwrite=True``
only to replace an existing file.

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
       calm.verify_export("outputs/cells", source=batch)
       print(table, files, project.history("cu-interface")[-1]["files"])

Use a fresh directory outside the project for each batch. Build candidates
first. Verify the original sequence including repeats,
starting at ``000000.POSCAR``. CALM checks the numbered files and their
:ref:`companions <sec-exports-export-multiple-results>`, ignoring unrelated files.

POSCAR groups atoms by species. The zero-based ``output_to_source``
permutation recovers the original order. Check periodicity and constraints
before transfer. Arbitrary ASE arrays and nested metadata do not survive.

.. _sec-exports-check-a-poscar-against-its-saved-build:

Check a POSCAR against its saved build
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Use ``root``, ``saved`` and ``chosen`` from :ref:`the reopened lesson <sec-projects-recover-the-match-used-in-a-build>`.

.. code-block:: python

   path = root / "first-interface_0000.vasp"
   calm.verify_export(path, source=saved)
   member, = calm.read_export_metadata(path.with_suffix(".vasp.json"))["members"]
   assert member["occurrence_id"] == chosen.occurrence_id

Verification checks the checksum, scientific and occurrence IDs, species order,
cell and Cartesian positions against the original structure. Each entry in
``output_to_source`` must be the exact zero-based integer index of the source
site. The absolute coordinate tolerance is 10⁻¹⁰ Å. Verification leaves
Selective Dynamics constraints unchecked. Use a single JSON or YAML
companion beside the POSCAR. See :ref:`export formats and options <sec-exceptions-export>`.

.. _sec-exports-export-multiple-results:

Export multiple results
^^^^^^^^^^^^^^^^^^^^^^^

With ``metadata="json"`` or ``"yaml"``, a batch has one ``metadata.json``
or ``metadata.yaml`` containing relative filenames and SHA-256 checksums.
Use ``per_member=True`` for adjacent companions. Omit ``metadata`` for data alone.

CSV preserves row order and leaves missing page fields blank. A figure’s
extension sets its format, e.g. ``calm.export(figure, "outputs/plot.pdf")``.

With ``track_in=project``, CALM writes data, then companions, then history.
After interruption, verify the export above or compare files with the
original inputs if metadata is absent. Separately check ``project.history()``
for paths, checksums and source links, including selection positions.
Preserve uncertain files and hidden staging directories. Once writing stops,
retry with the same inputs in a fresh directory.

.. _sec-exports-check-reproducibility:

Check reproducibility
---------------------

Select a result by name or inventory entry. Omit ``result`` for the full
EMT project. A ``.gz`` suffix compresses the JSON Lines file.

.. code-block:: python

   potential = calm.Potential("ase", "EMT")
   with calm.open_project("cu-emt.calm", read_only=True) as reader:
       single = reader.export_manifest("outputs/energy.jsonl.gz", result="cu-total")
       full = reader.export_manifest("outputs/full.jsonl.gz")
   for path in (single, full):
       report = calm.verify_manifest(path, potential=potential)
       print(report["status"], report["counts"])
       print([item for item in report["checks"] if item["status"] != "match"])

A selected manifest includes inputs, evidence, relevant attempts and
positions in searches and selections. Export the full study for other
members, earlier versions and separate exports.

Use :ref:`verify_manifest() <sec-exceptions-verify-manifest>` on trusted manifests only. CALM reads referenced files and compares
fingerprints, checksums, software and calculator settings without recalculating.
For moved files pass ``remap={"/old/models": "/new/models"}``. Omit the
potential for geometry projects.

A known ``mismatch`` takes precedence over ``unverifiable`` evidence such
as missing weights. Corruption raises an exception. A ``match`` establishes
agreement of recorded evidence alone. Check paths and user text for
sensitive information before sharing.

.. _sec-exports-reuse-a-verified-calculation:

Reuse a verified calculation
----------------------------

``project.calculate()`` records an attempt with the project potential.
The default operation evaluates the raw total energy in eV.

.. code-block:: python

   with calm.open_project("cu-emt.calm") as project:
       target = project.load("cu-interface")
       first = project.calculate(target)
       second = project.calculate(target, reuse=True)
       print(first.total_energy_eV, second.total_energy_eV)
       print(project.history(second)[-1]["reuse"]["reason"])

For relaxation use ``operation="relax_interface"`` and ``settings=calm.RelaxSettings(...)``.
Reuse defaults to false. Verification requires the same input, settings,
implementation, calculator and retention, including any trajectory.
CALM can verify built-in ASE locally. An isolated worker or GRACE
installation may have a known specification but unverifiable implementation.

.. code-block:: python

   request = dict(name="terminal", operation="evaluate_energy")
   check = project.check_reuse(target, **request)
   print(check["decision"], check["reason"], check["attempt_id"])

After independent review of a named result, supply a nonempty reason in
``accept_unverified`` with ``reuse=True``. History stores ``reuse["accepted_reason"]``.
The evidence remains unverifiable. Known incompatibilities still block
reuse. A reused trajectory keeps its file and owner.

.. _sec-exports-naming-and-lineage:

Naming and lineage
------------------

Resaving identical content under the same name is safe. Give changed
content a fresh name. Existing consumers retain their original inputs.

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

``project.lineage()`` follows inputs upstream and consumers downstream
(default ``direction="both"``). Names and content IDs identify nodes.
Edge roles and zero-based ordinals distinguish ordered inputs.

``project.history()`` lists attempts, including failures without outputs
and repeated runs with identical results. Filter by object or exact name
and direction. Here the standalone energy has lineage but no managed attempt.

Function reference
------------------

.. py:calm-function:: calm.export

   Write structures, tables or plots and return the paths of the files created. See :ref:`parameters and return type <sec-exceptions-export>`.
