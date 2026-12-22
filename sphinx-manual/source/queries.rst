Queries and saved selections
============================

Save a query to repeat its criteria or a selection to preserve its rows.
The :download:`queries.py script <../examples/queries.py>` creates both
:doc:`copper projects <projects>` and demonstrates each operation.

.. _sec-queries-query-a-study:

Query a study
-------------

Reopen ``geometry.calm`` from the :ref:`copper example <sec-projects-choose-the-project-scope>`.
Find up to ten :ref:`buildable candidates <sec-methods-project-candidates>`
with the lowest maximum absolute principal Hencky strain within 5%.

.. code-block:: python

   import calm

   with calm.open_project("geometry.calm", read_only=True) as reader:
       choices = reader.candidates(search="cu-search")
       low_strain = (
           choices.where("strain", "<=", 0.05)
           .where("buildable", "==", True)
           .order_by("strain")
           .limit(10)
       )
       print(low_strain.page().to_rows())

Each method returns a new inventory. Strain uses absolute magnitudes
and defaults to a fraction. Equivalently, use ``where("strain", "<=", 5, unit="%")``.

For candidate occurrences, ``max_principal_strain`` is another name for
``strain``. Filter by the exact atom count with ``n_atoms`` or its alias
``n_atoms_estimate``. The indices ``k_a`` and ``k_b`` are integers. Use
``==`` or ``!=`` for signed two-by-two maps ``supercell_a`` and ``supercell_b``.
The scalar fields also include ``d_cell``, ``d_area``, ``d_size``, ``d_shape``,
``d_gamma_deg`` (degrees), ``rel_da``, ``rel_db`` and ``strain_norm``.
Choose ``occurrences=True`` to keep exact occurrences across searches.

.. _sec-queries-save-and-reopen-a-query:

Save and reopen a query
^^^^^^^^^^^^^^^^^^^^^^^

A project-wide query can include searches added later.

.. code-block:: python

   with calm.open_project("geometry.calm") as project:
       query = (
           project.candidates()
           .where("strain", "<=", 5, unit="%")
           .where("buildable", "==", True)
           .order_by("strain")
           .limit(10)
       )
       project.save(query, name="low-strain")

   with calm.open_project("geometry.calm", read_only=True) as reader:
       print(reader.names(), reader.summary()["queries"])
       reopened = reader.load("low-strain")
       print(reopened.count())
       print(reopened.page())

Saving records the versioned scope, filters, units, grouping, order and
limit. The first ``count()`` or ``page()`` after loading reads committed
data. After a write, reload or call ``reopened.refresh()``. Existing pages stay fixed.

A named search limits the scope and appears in ``reader.lineage("low-strain")``.
Matching rows alone create no lineage. Save changed criteria under a new
name. Aliases count once in ``summary()["queries"]``.

.. _sec-queries-save-a-fixed-or-dynamic-selection:

Save a fixed or dynamic selection
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Both selection types preserve the original order. A dynamic selection also
supports explicit refresh. Use ``occurrences=True`` to retain search context.

.. code-block:: python

   with calm.open_project("geometry.calm") as project:
       query = (
           project.candidates(occurrences=True)
           .where("strain", "<=", 5, unit="%")
           .order_by("strain")
       )
       fixed = project.create_selection("shortlist", query)
       dynamic = project.create_selection("watchlist", query, dynamic=True)
       print(fixed.count(), dynamic.count())

Add a Cu/Ni search and refresh under a new name. Both original selections
keep one match. The new watchlist contains two.

.. code-block:: python

   with calm.open_project("geometry.calm", read_only=True) as reader:
       surface = reader.load("cu-interface").candidate.surface_a
   nickel = calm.generate_surfaces(
       calm.tutorial_structure("ni"), miller=(1, 0, 0), layers=2
   ).one()
   more = calm.search_interfaces(surface, nickel, max_supercell_index=1)

   with calm.open_project("geometry.calm") as project:
       project.save(more, name="cu-ni-search")
       dynamic = project.load("watchlist")
       updated = dynamic.refresh(name="watchlist-2")
       print([snapshot["count"] for snapshot in updated.history()])
       print(updated.diff(dynamic))
       rows = updated.page()
       handpicked = project.create_selection("build-order", [rows[1], rows[0]])
       candidate = project.load(handpicked.page()[0])

   cu_ni_interface = candidate.build()

``history()`` lists counts 1 and 2, oldest first. The addition is at
zero-based position 1. Removals use old positions and moves give
``(old, new)`` pairs. Unchanged rows and order add an alias without a history step.

Dynamic selections require the inventory, including its limit. For a :ref:`fixed selection <sec-methods-project-create-selection>`,
supply the inventory, a nonempty page or exact rows from one
family in order, including repeats. Expand ambiguous rows and review
``query.refresh()`` if the inventory is stale.

.. _sec-queries-choose-the-scope-of-a-rank:

Choose the scope of a rank
^^^^^^^^^^^^^^^^^^^^^^^^^^

Rank starts at zero. A candidate ranked 3, 17 and 8 qualifies for the
top five in only one search. Project-wide filters on rank, score or
Pareto annotations need an explicit scope even for occurrences.

.. code-block:: python

   with calm.open_project("geometry.calm", read_only=True) as reader:
       local = reader.candidates(search="cu-search").where("rank", "<", 5)
       best = (
           reader.candidates()
           .aggregate("rank", "min")
           .where("rank", "<", 5)
           .order_by("rank")
       )
       print(local.page())
       for entry in best.page():
           print(entry.details["min_rank"], entry.details["contributors"])
           print(best.expand(entry).page())

Use ``"min"`` for best rank or ``"max"`` for worst. One aggregate returns
one row per identity. Expand it in the originating view to choose the
exact occurrence. Ranks and fronts remain unchanged.

Occurrence predicates apply first. If ``best.where("score", ">", 0.52)``
leaves only rank 17, the candidate fails the top-five test. Use separate
``where()`` calls for occurrence and aggregate predicates.

.. _sec-queries-combine-filters:

Combine filters
^^^^^^^^^^^^^^^

Chained ``where()`` calls require every condition. Use ``"=="``, ``"!="``, ``"<"``, ``"<="``, ``">"``, ``">="`` or inclusive ``"between"``. Use ``"is_missing"`` and ``"is_present"`` without a value. Missing numeric values are never treated as zero. Group alternatives with nested ``"or"``, ``"and"`` and ``"not"`` tuples.

.. code-block:: python

   with calm.open_project("geometry.calm", read_only=True) as reader:
       choices = reader.candidates(search="cu-search")
       subset = choices.where((
           "or",
           ("is_pareto", "==", True),
           ("and", ("rank", "<", 5), ("strain", "between", (0, 3), "%")),
       ))
       print(subset.group_by("buildable").order_by("rank").page())
       print(reader.surfaces().where("upstream_of", "==", "cu-interface").page())

Use ``kind``, ``scientific_id`` or ``content_id`` throughout. A ``name`` condition tests aliases. Inventory-specific fields include the following.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Inventory
     - Fields
   * - Materials
     - ``formula``, ``state``
   * - Surfaces
     - ``formula``, ``miller`` as three integers, ``layers``, ``termination_top``, ``termination_bottom``, ``termination_shift``
   * - Searches, candidates and structures
     - ``formula_a``, ``formula_b``, ``miller_a``, ``miller_b``, ``termination_a`` (top), ``termination_b`` (bottom)
   * - Searches
     - ``n_admitted``, ``n_retained``
   * - Candidates
     - ``strain``, ``buildable``, ``occurrence_id``, ``rank``, ``score``, ``is_pareto``, ``pareto_rank``
   * - Structures
     - ``stage``
   * - Results
     - ``status``, ``converged``, ``quantity``, ``unit``, ``total_energy_eV``, ``value_J_per_m2``

``upstream_of`` and ``downstream_of`` exclude the named starting object.
Group conditions on one operation under ``producer`` (output) or
``consumer`` (input). For example, in the copper energy project, find the
outputs of completed energy evaluations.

.. code-block:: python

   with calm.open_project("cu-emt.calm", read_only=True) as reader:
       completed = ("and", ("operation", "==", "evaluate_energy"),
                           ("status", "==", "completed"))
       print(reader.results().where(("producer", completed)).page())

Saving a standalone result creates no calculation attempt.

.. _sec-queries-compare-results:

Compare results
^^^^^^^^^^^^^^^

.. code-block:: python

   with calm.open_project("cu-emt.calm", read_only=True) as reader:
       totals = reader.results().where("total_energy_eV", "is_present")
       for row in totals.order_by("total_energy_eV").page():
           print(row.label, row.details["comparison_group"])

Use ``total_energy_eV`` for raw totals and ``value_J_per_m2`` for derived
quantities, with matching units. Inspect ``comparison_group`` for the
quantity, model, composition, references, normalization and relaxation.
Exact reference IDs or areas can split groups. To order one field across
groups explicitly, use ``order_by(..., across_groups=True)``.

``group_by(*fields)`` keeps rows contiguous. Further ``order_by()`` calls
break ties. Use ``descending=True`` for high values first. Missing values
sort last. Group labels persist across pages and sizes precede the
global ``limit(n)``, which can exclude whole groups.
