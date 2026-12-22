Project API
===========

* :doc:`Snapshot projects <projects>` for choosing scope and saving results.
* :doc:`Queries and saved selections <queries>` for filtering and preserving rows.

.. _sec-project-api-open-project:

open_project
------------

Import: ``calm.open_project``. Create a local study or reopen its saved calculations.

.. calm-signature:: calm.open_project

``calm.open_project(path)`` returns a ``calm.Project`` for optional snapshot persistence. A new project is permanently geometry-only unless created with ``calm.open_project(path, potential=potential)``. Reopening by path preserves the original ``project.potential``. Save changed content under a new name. Use ``calm.open_project(path, read_only=True)`` to inspect an existing project without creating files or allowing writes. Opening a project is passive. Standalone scientific operations do not require a project. CALM rejects incompatible project files without migrating or modifying them.

Use ``create=False`` for writable access to an existing project without initializing a new database.
A missing project with ``create=False`` or ``read_only=True`` raises ``FileNotFoundError``. A conflicting potential or a write through a read-only project raises ``calm.ProjectPersistenceError``. For :ref:`an exact round trip <sec-projects-recover-the-match-used-in-a-build>`, compare the loaded build’s candidate with its saved search by ``occurrence_id``.

Searches share identical recipes and surface evidence. Each returned candidate retains its original search, position, rank and buildability. The name and all required data are saved together. This example uses the :ref:`two selected slabs <sec-first-interface-choose-which-planes-touch>` from the first lesson.

.. code-block:: python

   import calm

   search = calm.search_interfaces(surface_a, surface_b)
   with calm.open_project("study.calm") as project:
       project.save(search, name="surface-pair-search")
   with calm.open_project("study.calm", read_only=True) as reader:
       reopened = reader.load("surface-pair-search")

Use :doc:`Projects <projects>` to organize saved results and selections.

.. _sec-project-api-exploring-a-saved-project:

Exploring a saved project
-------------------------

Use ``query.to_rows()`` or ``selection.to_rows()`` to collect all pages in
order, including repeated positions. Pass ``columns=["occurrence_id", "rank"]``
to request particular fields. Candidate rows require an exact search origin.
They include both signed supercell maps, dimensionless principal strains
and the original search population, policy and version. Filtering leaves
the source front unchanged.

Start with ``project.summary()``. The domain inventories return a live ``Inventory``. Use ``count()`` for its size or ``page(offset=0, limit=20)`` for a detached page of 1 to 200 requested rows. A page supports indexing, ``has_more``, ``to_rows()`` and optional ``to_dataframe()``. Each ``InventoryEntry`` has a descriptive label, names, a variant count and scientific details. Use ``project.load(entry)`` on an exact row. For several variants, first use ``inventory.expand(entry).page()`` to choose one.

Use ``inventory.iter_pages(limit=200)`` to visit the ordered rows in one read transaction.
Exhaust or close the iterator before writing. Use ``inventory.one()`` to require
one exact entry. Load it with ``project.load(entry)`` or pass it in a list to
``create_selection()``.

Visibility is ``all``, ``named`` or ``unnamed``. Use the open project to request pages. A stale inventory raises ``ProjectPersistenceError``. Request a fresh inventory after a write.

.. _sec-project-api-scientific-queries:

Scientific queries
^^^^^^^^^^^^^^^^^^

Chain these methods on a live inventory. Each returns a new inventory. See :ref:`Query a study <sec-queries-query-a-study>` for fields, units, Boolean conditions and provenance examples.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Method
     - Meaning
   * - ``where(field, operator, value=None, *, unit=None)``
     - Require a condition or pass one nested Boolean tuple. Ranges include both endpoints.
   * - ``aggregate(field, function)``
     - Use one candidate minimum or maximum across matching occurrences. Choose ``min`` or ``max`` before filtering or sorting contextual fields.
   * - ``order_by(field, *, descending=False, across_groups=False)``
     - Append a stable sort key. Energy values stay in compatible groups by default.
   * - ``group_by(*fields)``
     - Keep individual rows together with group keys and sizes.
   * - ``limit(count)``
     - Apply one positive cap across the ordered population.
   * - ``refresh()``
     - Start a fresh view with the same criteria.

Use ``project.save(inventory, name=...)`` in its originating project to retain the versioned criteria and explicit scope. Saving does not copy matches. ``project.load(name)`` returns a new inventory, evaluated on its first count or page. See :ref:`Save and reopen a query <sec-queries-save-and-reopen-a-query>`.

.. _sec-project-api-saved-membership:

Saved membership
^^^^^^^^^^^^^^^^

Use ``project.create_selection(name, source)`` to save a fixed selection. Pass an inventory or a nonempty ordered iterable of exact entries from one inventory family in this project. An inventory includes every row up to its query limit. Pass ``dynamic=True`` with an inventory to allow explicit refresh. See :ref:`Save a fixed or dynamic selection <sec-queries-save-a-fixed-or-dynamic-selection>`.

For a dynamic selection, ``selection.refresh(name=...)`` evaluates the query in the open, writable project and returns a saved selection. Changed membership requires a new name. Unchanged membership reuses the same snapshot. A fixed selection raises ``ValueError`` on refresh.

While the project is open, ``selection.one()`` loads its single saved object.
An empty selection raises ``LookupError`` and multiple positions raise
``calm.AmbiguousSelectionError``. Use ``selection.load_all()`` for an ordered tuple
including repeated positions. For a large selection, inspect pages first.

Loading a named selection returns the saved positions, including repeats. Use ``selection.count()`` and ``selection.page(offset=0, limit=20)`` to inspect them. Load an exact row with ``project.load(row)``. The zero-based ``selection_position`` in its details is independent of the search ordinal. Use ``selection.history()`` for the snapshots leading to this membership. ``selection.diff(earlier)`` reports added positions in the new snapshot, removed positions in the earlier one and moves as pairs of old and new positions. Repeated entries are matched in their original order.

.. _sec-project-api-project-cleanup:

Project cleanup
^^^^^^^^^^^^^^^

Use :ref:`a read-only preview <sec-maintenance-review-and-reclaim-project-space>` to inspect ``space``, ``affected``, ``protected`` and ``blocked`` before confirming. An empty name list requests compaction only. Retirement is permanent. Check the result's ``reclaimed_bytes`` and ``compaction_error`` after confirmation.

.. _sec-project-api-project-operations:

Project operations
------------------

.. _sec-project-api-snapshot-persistence-and-lineage:

Snapshot persistence and lineage
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Workflow guidance: :doc:`Projects <projects>`.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Operation
     - Purpose
   * - :ref:`save <sec-methods-project-save>`
     - Bind an immutable name to a scientific snapshot or a query definition.
   * - :ref:`load <sec-methods-project-load>`
     - Reopen a query or selection by name, or load a scientific snapshot by name or exact entry.
   * - :ref:`names <sec-methods-project-names>`
     - List saved names in sorted order.
   * - :ref:`require <sec-methods-project-require>`
     - Check that prerequisite names exist.
   * - :ref:`orientations <sec-methods-project-orientations>`
     - Add missing ordered Miller pairs to a study.
   * - :ref:`compare_searches <sec-methods-project-compare-searches>`
     - Pool a declared set of complete searches.
   * - :ref:`plan_refinement <sec-methods-project-plan-refinement>`
     - Preview ordered occurrences, settings and registry seeds.
   * - :ref:`revise_refinement <sec-methods-project-revise-refinement>`
     - Preview a successor with changed relaxation settings for selected positions.
   * - :ref:`progress <sec-methods-project-progress>`
     - Check saved stages against the approved positions.
   * - :ref:`record <sec-methods-project-record>`
     - Record standalone operations and their software evidence.
   * - :ref:`preview_cleanup <sec-methods-project-preview-cleanup>`
     - Inspect storage, protected references and potential savings before cleanup.
   * - :ref:`apply_cleanup <sec-methods-project-apply-cleanup>`
     - Confirm a cleanup preview, retire its names and compact the database.
   * - :ref:`export_manifest <sec-methods-project-export-manifest>`
     - Write reproducibility evidence for a selected result or a full project.
   * - :ref:`check_reuse <sec-methods-project-check-reuse>`
     - Check a named calculation and its source attempt without running or recording work.
   * - :ref:`calculate <sec-methods-project-calculate>`
     - Run an energy evaluation or relaxation with optional verified reuse.
   * - :ref:`lineage <sec-methods-project-lineage>`
     - Trace scientific dependencies and downstream consumers.
   * - :ref:`history <sec-methods-project-history>`
     - Inspect recorded attempts, settings and outcomes.
   * - :ref:`close <sec-methods-project-close>`
     - Close project storage.

.. _sec-project-api-project-discovery:

Project discovery
^^^^^^^^^^^^^^^^^

Workflow guidance: :doc:`Projects <projects>`.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Operation
     - Purpose
   * - :ref:`summary <sec-methods-project-summary>`
     - Count scientific identities, occurrences, queries, selection snapshots and recorded outcomes.
   * - :ref:`materials <sec-methods-project-materials>`
     - Browse source and optimized materials by formula and state.
   * - :ref:`surfaces <sec-methods-project-surfaces>`
     - Find surfaces by material, Miller indices and termination labels.
   * - :ref:`searches <sec-methods-project-searches>`
     - Inspect ordered surface pairs and search population sizes.
   * - :ref:`candidates <sec-methods-project-candidates>`
     - Inspect unique candidates or exact occurrences in search order.
   * - :ref:`structures <sec-methods-project-structures>`
     - Find built and relaxed interfaces by surface and stage.
   * - :ref:`results <sec-methods-project-results>`
     - Browse saved calculation results and available status.
   * - :ref:`create_selection <sec-methods-project-create-selection>`
     - Save ordered inventory rows as a fixed or dynamic selection.
