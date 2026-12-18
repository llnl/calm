Project inspection and cleanup
==============================

**Inspect first**
   Open the project read-only and review the affected objects before cleanup. :ref:`Project preview_cleanup <sec-methods-project-preview-cleanup>`.

**Retire named snapshots**
   Apply the inspected preview to a disposable project for the example below. :ref:`Project apply_cleanup <sec-methods-project-apply-cleanup>`.

Inspect a project before changing its contents. The following examples use the project created in :doc:`projects`.

.. _sec-maintenance-inspect-a-project-without-writing:

Inspect a project without writing
---------------------------------

Projects containing experimental campaign or learning dataset records require the build that created them. CALM refuses to open these projects in either mode. Existing imported calculation attempts remain available in the history of otherwise supported projects.

Use ``calm.open_project(path, read_only=True)`` on an existing project. A missing database raises ``FileNotFoundError``. Read-only handles reject saves, selection creation and refresh, managed calculations and cleanup. Keep the project open to request pages or selection history. Loaded scientific objects remain usable after closing. Inspection requires no calculator initialization.

Keep each project in its own directory on a local filesystem. Several readers can inspect committed results while one process writes. If the database stays locked for five seconds, wait for the competing writer to finish and retry. After an interrupted write, leave the journal in place and reopen normally with write access so SQLite can recover the last committed state.

.. _sec-maintenance-review-and-reclaim-project-space:

Review and reclaim project space
--------------------------------

Inspect the project with ``project.preview_cleanup()``. Its ``space`` rows show payload bytes and counts by category. The total ``database_bytes`` includes indexes, links, page overhead and ``free_bytes`` already available for reuse. The preview reads and checks the stored evidence, so allow time for a large study.

Try the two steps on a disposable copy of the copper example. This example creates a temporary project and saves a single trial search in it.

.. code-block:: python

   from tempfile import TemporaryDirectory
   import calm

   with calm.open_project("geometry.calm", read_only=True) as reader:
       search = reader.load("cu-search")

   trial = TemporaryDirectory()
   with calm.open_project(trial.name) as project:
       project.save(search, name="trial-search")

   with calm.open_project(trial.name, read_only=True) as reader:
       preview = reader.preview_cleanup(names=["trial-search"])
       print(preview.space, preview.affected)
       print(preview.protected, preview.blocked)
       print(preview.estimated_reclaimable_bytes)

Review the exact names and ``affected`` counts. CALM preserves shared inputs and reports the consumers that need them in ``protected``. If any requested target is in ``blocked``, the whole batch is refused. Check its other names, recorded attempts, saved queries and selection history. A surviving build also protects its originating search.

**Applying a preview permanently retires those names and removes their exclusive dependencies.** Retired names cannot be reused. CALM leaves user files alone. Only confirm a preview whose effects you have reviewed.

.. code-block:: python

   with calm.open_project(trial.name) as project:
       result = project.apply_cleanup(preview)
       print(result.names, result.before_bytes, result.after_bytes)
       print(result.reclaimed_bytes, result.compaction_error)
   trial.cleanup()

A stale preview is rejected. Inspect a fresh one after any intervening write. After a successful commit, SQLite compacts the database. The estimate counts free pages and exclusive payloads. Actual savings depend on page layout and can be zero. If compaction fails, retirement has already committed. Check ``compaction_error`` for details. A missing final measurement gives ``None`` for ``after_bytes`` and ``reclaimed_bytes``. To retry compaction alone, review and apply a new preview with no names.

.. _sec-maintenance-incompatible-projects:

Incompatible projects
---------------------

New projects use ``calm.snapshot_project.v3``. Legacy databases are unsupported, including earlier development projects. CALM rejects incompatible files without migration or modification. Preserve the original project and rerun the workflow from retained scientific inputs in a new directory.

.. _sec-maintenance-exact-api:

Exact API
---------

* :doc:`Opening projects, lineage and history <project-api>`
* :doc:`Returned objects and lineage summaries <results>`
* :doc:`Public exceptions <exceptions>`
