Queries and saved selections
============================

**Filter a saved search**
   Query the copper project to restrict the population before inspecting its rank. :ref:`Project candidates <sec-methods-project-candidates>`.

**Preserve exact rows**
   Save a selection when order and membership matter. Save a query to rerun its criteria. :ref:`Project create_selection <sec-methods-project-create-selection>`.

A saved query records the selection criteria. A saved selection records the rows that met them. The examples use the two copper projects from :doc:`projects`.

The :download:`standalone script <../examples/queries.py>` creates both projects before running the queries and saving the selections.

.. _sec-queries-query-a-study:

Query a study
-------------

Reopen ``geometry.calm`` from :ref:`the copper example <sec-projects-choose-the-project-scope>`. Select buildable candidates with at most 5% absolute principal Hencky mismatch and inspect the ten least strained.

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

Each method returns a new inventory. The original ``choices`` still contains the entire saved search. Use ``where("strain", "<=", 5, unit="%")`` for the same cutoff. Strain defaults to a dimensionless fraction. A negative principal strain contributes its absolute magnitude.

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

Give the inventory a name in its own project. For example, use a project-wide query to check for low-strain candidates as searches arrive.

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

CALM saves the versioned definition, including the scope, filter values, units, grouping, order and limit. Saving does not evaluate the query or copy the matches. ``load()`` returns a fresh inventory. Its first ``count()`` or ``page()`` uses the data committed at that time. A later write can make the view stale. Use ``reopened.refresh()`` or load the name again for a new view. Existing pages keep their original values.

A query scoped to ``search="cu-search"`` stays within that search. A project-wide query can find new matches when you reopen it. Use ``reader.lineage("low-strain")`` to inspect explicit inputs, such as a named search. A matching row alone does not create a link.

Queries share the same names as other saved objects. Save changed criteria under a new name. Multiple names for the same definition contribute one query to ``summary()["queries"]``. A read-only project can reopen saved queries.

.. _sec-queries-save-a-fixed-or-dynamic-selection:

Save a fixed or dynamic selection
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Use a selection to keep the exact rows you chose. A **fixed** selection always keeps those rows. A **dynamic** selection also lets you run the same query again and save the result separately. Loading either kind returns the original rows in their saved order.

Start with the copper search above. Use ``occurrences=True`` to keep each match tied to its search, even when several searches find the same candidate.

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

Add a copper–nickel search. Reopen the watchlist and explicitly refresh it under a new name. The original shortlist and watchlist each keep one match. The updated watchlist has two.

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

Here ``history()`` gives counts of 1 and 2, oldest first. The difference reports position 1 as added. Positions start at zero. Removed positions refer to the earlier selection and moves are ``(old, new)`` pairs. If a refresh leaves membership and order unchanged, the new name refers to the same snapshot and history gains no extra step.

An inventory captures all matches up to the query limit. For a handpicked fixed selection, pass a nonempty page or an ordered list of exact rows from one inventory family. CALM preserves repeats. Expand ambiguous rows before choosing. If the inventory became stale after a write, inspect ``query.refresh()`` before saving from the new view. A dynamic selection requires the inventory itself so CALM can repeat the query.

.. _sec-queries-choose-the-scope-of-a-rank:

Choose the scope of a rank
^^^^^^^^^^^^^^^^^^^^^^^^^^

CALM preserves the saved **zero-based** rank. The top five have ``rank < 5``. Rank, score, Pareto membership and Pareto rank depend on the search. A candidate with ranks 3, 17 and 8 qualifies in the first search only. A project-wide filter needs an explicit rule even when browsing occurrences.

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

Use ``"min"`` to qualify on the best rank or ``"max"`` to require even the worst rank to qualify. Choose one aggregate on a project inventory. The result has one row per identity. Expand that row in the originating view to inspect **all contributing occurrences**. Choose the exact occurrence for loading or building. An aggregate never recomputes a rank or a Pareto front.

Other predicates constrain each occurrence **before** aggregation. For example, ``best.where("score", ">", 0.52)`` first keeps occurrences with scores above 0.52. If only the occurrence ranked 17 survives, its identity fails the top-five test. A high score from another search cannot qualify the occurrence ranked 3. Use separate ``where()`` calls for aggregate and occurrence predicates.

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

Use ``upstream_of`` to follow inputs of a named object or ``downstream_of`` to follow its uses. The named starting point is excluded. To require a single recorded operation to match several conditions, put them inside one ``producer`` (output) or ``consumer`` (input) condition. For example, ``reader.results().where(("producer", ("and", ("operation", "==", "evaluate_energy"), ("status", "==", "completed"))))`` finds outputs of completed energy calculations. Explicitly saving a standalone result does not create a recorded calculation attempt.

.. _sec-queries-compare-results:

Compare results
^^^^^^^^^^^^^^^

.. code-block:: python

   with calm.open_project("cu-emt.calm", read_only=True) as reader:
       totals = reader.results().where("total_energy_eV", "is_present")
       for row in totals.order_by("total_energy_eV").page():
           print(row.label, row.details["comparison_group"])

Raw cell totals use ``total_energy_eV`` in eV. Derived interfacial quantities use ``value_J_per_m2`` in J/m². Supply the matching unit if specifying one. The two fields stay separate. Energy sorting keeps compatible rows together. The group label follows the row across pages. Inspect ``comparison_group`` for the quantity, model, composition, reference states, normalization and relaxation protocol. Exact reference identities and areas can separate otherwise similar results. To deliberately order one energy field across its labeled groups, pass ``across_groups=True`` to ``order_by()``.

Use ``group_by(*fields)`` for contiguous rows with their key and group size. Additional ``order_by()`` calls break ties, with ``descending=True`` for high values first. Missing values sort last. ``limit(n)`` caps the whole ordered population across pages, including when a group spans a page boundary. It can omit later groups. Group sizes refer to the population before the cap. Call ``view.refresh()`` to evaluate the same criteria in a new committed view. Previously returned pages retain their original values.
