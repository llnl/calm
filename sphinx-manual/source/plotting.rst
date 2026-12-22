Plotting and linked selection
=============================

A marker may represent several correspondences. Start with the search in
:doc:`matching` or run :download:`plotting.py <../examples/plotting.py>`
to link two candidate plots in a new project.

.. _sec-plotting-plot-scientific-observations:

Plot scientific observations
----------------------------

Use ``calm.plot()`` for individual searches, candidate collections,
inventories, selections and supported calculation results. Use
:ref:`sweep.plot(pairs) <orientation-comparison>` for orientations and
``comparison.plot()`` for detached project comparisons. Plotting preserves order.

.. code-block:: python

   view = search.plot("pareto")
   figure, axes = view
   print(view.population, view.units, view.missing)
   path, = calm.export(figure, "plots/pareto.pdf")
   print(path)

The line connects discrete retained front members in atom-count order.
The vertical axis gives dimensionless :ref:`mismatch <mismatch>` ``d_cell``.
The :ref:`LiF/Li₂O example <sec-compare-why-a-larger-repeat-can-help>` shows why
increasing the repeat size can reduce this distance.

``is_pareto`` refers to the full admitted search. A filter can hide the
entire front. Use ``matches.plot("pareto", scope="collection")`` to compare
the supplied occurrences across searches. Read ``in_front`` for that
comparison. Discarded candidates remain unavailable.

The scatter retains each occurrence at its raw coordinates. At equal
atom count and :ref:`rounded mismatch <sec-ranking-pareto-dominance>`,
the line uses one marker at the smallest raw mismatch. A mouse click
selects the first row of each distinct occurrence at that key, including
ties across orientations. If several aliases refer to the same occurrence,
the first name wins. Use ``select_point(x, y)`` for exact raw coordinates or
a rectangle or lasso for a region. These selections preserve repeated rows.

Pareto axes are fixed. For other quantities use
``matches.plot("tradeoff", x="n_atoms", y="score")`` without a front.
To compare size and maximum principal mismatch on existing axes, use

.. code-block:: python

   import matplotlib.pyplot as plt

   figure, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
   trade = calm.plot(search, "tradeoff", ax=axes[0])
   distribution = search.plot("strain", ax=axes[1])
   print(trade.rows[0], trade.points[0])
   calm.export(figure, "plots/strain.png")

``style`` accepts a Matplotlib name or dictionary local to one plot.
Inspect ``view.rows`` for observations, ``view.groups`` for labels and
``view.missing`` for zero-based missing positions.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Input
     - Choices and interpretation
   * - Search or candidates
     - ``pareto``, ``tradeoff``, ``strain``, ``mismatch``, ``orientations``, ``terminations``, ``systems``. Orientation cells count occurrences by ordered Miller pair.
   * - Material, surface or interface
     - ``structure`` projects atoms onto the Cartesian xz plane. Atoms can overlap in projection. A surface collection compares ``terminations``.
   * - Strain scan
     - ``partition`` shows the recorded objective at each sampled α.
   * - Registry search
     - ``registry`` shows evaluated fractional coordinates without interpolation. ``registry_history`` shows current and best raw energy per area.
   * - Bulk optimization or interface relaxation
     - ``convergence`` shows available maximum atomic force in eV/Å. Choose ``y="energy_eV"`` for total energy. Request ``retention="history"`` or ``"trajectory"`` when calculating. The atomic force alone cannot certify cell convergence.
   * - Ordered energy results
     - Use ``calm.plot(results, "energy", x="area_A2")``. Other axes are ``strain`` for matching strain, ``thickness_A`` for the sum of the two slabs' normal atomic spans and ``system`` for the ordered materials. Use a separate plot for each quantity. Raw totals are in eV and derived values in J/m².
   * - Project lineage
     - ``project.lineage(name).plot()`` traces dependencies. Dashed arrows indicate source context such as membership in a search.

For a file-only session, select a headless backend with ``MPLBACKEND=Agg`` before starting Python. CALM leaves display and figure closing to the caller.

.. _sec-plotting-select-exact-candidates-across-plots:

Select exact candidates across plots
------------------------------------

Keep the views alive and link the same ordered occurrences. The following
selection also works without a display.

.. code-block:: python

   with calm.open_project("visual-study") as project:
       project.save(search, name="matching")
       source = project.candidates(search="matching").order_by("strain")
       figure, (left, right, table) = plt.subplots(1, 3, figsize=(14, 5), layout="constrained")
       size = source.plot("tradeoff", ax=left)
       distance = source.plot("pareto", ax=right)
       size.link(distance).enable_selection("rectangle", table_ax=table)
       distance.enable_selection("point")
       size.select_point(*size.points[0])
       print(size.selected_indices, distance.table)
       saved = size.save_selection(project, "inspect")
       if saved.count() == 1:
           interface = saved.one().build()
       else:
           for match in saved.load_all():
               print(match.occurrence_id, match.supercell_a, match.supercell_b)
       path, = size.export("plots/full-tradeoff.pdf")

For ``project.compare_searches(names)`` or ``study.compare(pairs)``, filter
before plotting to rank only eligible matches. The rectangle below selects
every occurrence with at most 30 atoms and a cell distance up to 0.1.

.. code-block:: python

   comparison = project.compare_searches(names)
   view = comparison.where(k_b=(None, 5)).plot()
   view.select_rectangle(0, 0, 30, 0.1)
   print(view.table)
   saved = view.save_selection(project, "ties")

Inspect both signed maps before saving. Repeated names retain their positions
and search ordinals, even if you close and reopen the original project.

With an interactive backend, call ``plt.show()`` before saving. Hover for
multiplicity and scroll to zoom. Point mode picks the nearest observation
within eight display pixels or the clicked orientation cell. Rectangle and lasso
modes select regions. Use ``disconnect()`` to release the controls.

In scripts, use ``select_point(x, y)``, ``select_rectangle(x0, y0, x1, y1)`` or
``select_lasso(vertices)`` with at least three vertices. Selections include
boundaries and replace previous rows. ``clear_selection()`` clears linked
views. Histograms summarize distributions. Select occurrences in point views.
The preview shows ten rows, ``view.table`` holds all rows and
``view.selected`` supplies buildable candidates for standalone searches.

Scatter plots sample about 4,000 visible points deterministically on zoom
(``view.displayed``). Selection uses the full population. Plot with
``full=True`` for every point. ``view.export(path)`` redraws all points
with default styling. Use ``full=False`` to keep current zoom and annotations.

Function reference
------------------

.. py:calm-function:: calm.plot

   Plot a scientific result without changing its selection or order. See :ref:`parameters and return type <sec-energy-api-plot>`.
