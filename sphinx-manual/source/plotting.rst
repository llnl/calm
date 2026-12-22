Plotting and linked selection
=============================

**Compare size and mismatch**
   Use the complete search in :doc:`Lattice matching <matching>` to interpret the Pareto plot. :ref:`Cell distance and strain bound <mismatch>`.

**Build a selected point**
   Inspect all occurrences at that point before choosing one. :ref:`plot <sec-energy-api-plot>`.

Use ``search`` and ``calm`` from the search block in :doc:`matching`. A single plotted point may represent several crystallographic correspondences.

The :download:`standalone script <../examples/plotting.py>` creates a search and links two candidate plots in a new project.

.. _sec-plotting-plot-scientific-observations:

Plot scientific observations
----------------------------

Matplotlib is included in the standard CALM installation. Use an object's ``plot()`` method or pass the same object to ``calm.plot()``. Both return a view of the existing data. A plot leaves the order of the population intact.

.. code-block:: python

   view = search.plot("pareto")
   figure, axes = view
   print(view.population, view.units, view.missing)
   path, = calm.export(figure, "plots/pareto.pdf")
   print(path)

For one Miller pair, a subset or all pairs in an orientation sweep,
use :ref:`sweep.plot() <orientation-comparison>` to recompute the pooled front.

The line connects the retained members of the search Pareto front in
order of increasing atom count. The vertical axis shows the dimensionless
cell mismatch ``d_cell``. The segments guide the eye between discrete
matches. They do not represent intermediate structures.

By default, ``is_pareto`` records membership in the full admitted search.
A filtered view can therefore contain no front points. Use
``matches.plot("pareto", scope="collection")`` to compare just the
supplied occurrences, including matches from different searches.
The plot row field ``in_front`` describes that comparison. Neither a
filter nor a new comparison recovers discarded candidates.

The scatter retains each occurrence at its raw coordinates. At equal
atom count and :ref:`rounded mismatch <sec-ranking-pareto-dominance>`,
the line uses one marker at the smallest raw mismatch. A mouse click
selects each distinct occurrence at that comparison key once, including
ties across orientations. In contrast, ``select_point(x, y)`` compares
raw coordinates and preserves repeated rows.

Use ``matches.plot("tradeoff", x="n_atoms", y="score")`` for other
axes. Such plots omit the geometric front. A Pareto plot has fixed
objectives and rejects custom axes.

The :ref:`LiF/Li₂O comparison <sec-compare-why-a-larger-repeat-can-help>` shows how increasing the repeat size can reduce this distance. To compare size and maximum absolute principal Hencky strain on existing axes, use the following.

.. code-block:: python

   import matplotlib.pyplot as plt

   figure, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
   trade = calm.plot(search, "tradeoff", ax=axes[0])
   distribution = search.plot("strain", ax=axes[1])
   print(trade.rows[0], trade.points[0])
   calm.export(figure, "plots/strain.png")

Use ``style`` for a Matplotlib style name or a dictionary of drawing defaults. The style is scoped to that plot. Inspect ``view.rows`` for the original observations, ``view.groups`` for comparison labels and ``view.missing`` for zero-based positions with unavailable observations.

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

Keep the returned views while exploring. Link views of the same ordered occurrences. Use a candidate inventory to save a fixed selection in a project. The example makes a reproducible choice even in a headless script.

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
       interface = project.load(saved.page()[0]).build()
       path, = size.export("plots/full-tradeoff.pdf")

For mouse input, use an interactive Matplotlib backend and call ``plt.show()`` before saving. Hover to inspect the nearest observation and its multiplicity. Scroll to zoom. Choose ``"point"``, ``"rectangle"`` or ``"lasso"`` when enabling a view. The first mode picks the nearest point within eight display pixels, or the clicked orientation cell, and applies the tie rule above for Pareto plots. ``disconnect()`` releases the controls. The on-screen table previews ten rows. ``view.table`` contains the entire selection. A standalone search returns candidates in ``view.selected`` that can be built directly.

In a script, call ``select_point(x, y)`` with exact data coordinates, ``select_rectangle(x0, y0, x1, y1)`` with opposite corners, or ``select_lasso([(x0, y0), (x1, y1), (x2, y2)])`` with three or more vertices. These include boundaries and replace the current selection. Use ``clear_selection()`` to clear all linked views. Histograms summarize distributions. Use candidate point views to select occurrences.

Large candidate scatter plots show a deterministic sample of about 4,000 visible points, updated on zoom. The displayed count is available as ``view.displayed``. Selection always uses the original population. Use ``full=True`` when plotting to show every point. By default ``view.export(path)`` redraws the whole population on a fresh figure with default styling. Pass ``full=False`` to save the current figure including its zoom and annotations.

Function reference
------------------

.. py:calm-function:: calm.plot

   Plot a scientific result without changing its selection or order. See :ref:`parameters and return type <sec-energy-api-plot>`.
