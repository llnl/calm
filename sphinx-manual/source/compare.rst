Comparing interface candidates
==============================

An index limit of 20 gives 429 LiF/Li₂O matches. Four belong to the Pareto front. This example applies a second strain limit to those four matches and builds one of the three that remain.

The :download:`standalone script <../examples/compare.py>` requires the ``science`` and ``project`` extras. Run ``python compare.py`` in an empty directory. It writes to ``my-candidate-comparison/``. Add the plot extra and set ``plot=True`` to generate the figure.

Each point on the plot represents one or more ways to pair the LiF and Li₂O surface lattices. Moving right adds atoms to the periodic cell. Moving down reduces the mismatch between the two **unstrained** in-plane supercells. The example runs without a calculator.

The vertical axis, ``d_cell``, measures how much one supercell must deform to match the other. Map the two LiF supercell vectors onto their paired Li₂O vectors. Among all in-plane directions, the largest and smallest ratios of final to initial length are the principal stretches :math:`\lambda_1` and :math:`\lambda_2`. CALM combines their :ref:`logarithmic strains <sec-strain-principal-logarithmic-strains>` into one dimensionless distance

.. math::

   \varepsilon_i = \ln\lambda_i, \qquad
   d_{\mathrm{cell}} = 2\sqrt{\varepsilon_1^2+\varepsilon_2^2}.

Compression and extension both increase the distance. Zero means the cells fit after a rigid rotation. The **0.08 strain limit** applies to the larger of :math:`|\varepsilon_1|` and :math:`|\varepsilon_2|`. It therefore cannot be read as a horizontal line on this plot.

Look for matches near the lower left. A candidate belongs to the **size–mismatch Pareto front** if no other match improves either atom count or ``d_cell`` without making the other worse.

.. figure:: _static/figures/tutorials/candidate-selection.svg
   :alt: Four Pareto matches among 429 LiF and lithium oxide candidates. The 20-atom match exceeds the strain cutoff. The 88-atom and both 224-atom matches pass.
   :target: _static/figures/tutorials/candidate-selection.svg
   :width: 580px

   The four Pareto matches occupy three positions. The 20-atom cell fails the strain limit. The diamonds mark the shortlisted matches, including two distinct correspondences at 224 atoms.

.. _sec-compare-why-a-larger-repeat-can-help:

Why a larger repeat can help
----------------------------

The three sizes on this front all pair square supercells. Compare the edge lengths in each column before the two slabs share the strain.

.. figure:: _static/figures/tutorials/candidate-repeats.svg
   :alt: Unstrained LiF and Li₂O squares. Increasing the cell size from 20 to 88 to 224 atoms reduces d_cell from 0.36975 to 0.05418 to 0.00128.
   :target: _static/figures/tutorials/candidate-repeats.svg
   :width: 580px

   Each number inside a square counts primitive surface cells. All six squares use the same scale. The last column shows one of the two 224-atom correspondences. Compare their ordered integer maps to distinguish them.

For the **88-atom match**, five LiF surface cells give an edge of 6.4565 Å and four Li₂O cells give 6.5813 Å. The same stretch applies in both directions. Taking the natural logarithm of the ratio of the unrounded lengths gives **0.01916** for each principal strain. Combining both strains gives ``d_cell = 0.05418``. Each strain is below 0.08, so the match passes the limit.

.. _sec-compare-run-the-example:

Run the example
---------------

Run from the checkout root with the ``science`` and ``project`` extras installed.

.. code-block:: bash

   python -c "import calm, ase, spglib, sqlalchemy"

Choose an unused work directory for the script.

.. code-block:: bash

   python examples/with_project/02_compare_candidates.py \
     --work-dir examples/work/compare-candidates

For a PNG plot, install the plotting extra and use a fresh work directory.

.. code-block:: bash

   python examples/with_project/02_compare_candidates.py \
     --work-dir examples/work/compare-candidates-plot \
     --plot

.. _sec-compare-search-a-larger-candidate-space:

Search a larger candidate space
-------------------------------

Read ``run()`` in ``examples/with_project/02_compare_candidates.py``. To follow the excerpts in a notebook, start in a fresh directory. Set ``plot = True`` if you have the ``plot`` extra and want a PNG.

.. code-block:: python

   from pathlib import Path
   import calm

   root = Path("my-candidate-comparison")
   output = root / "outputs"
   output.mkdir(parents=True)
   plot = False

Keep the same LiF and Li₂O faces as in :doc:`Lesson 1 <first-interface>`. Raising the supercell index limit from 12 to 20 and the atom limit from 1,000 to 1,500 allows larger cells to compete.

.. code-block:: python

   # Use the same faces as Lesson 1, but allow larger cells.
   surface_a = calm.generate_surfaces(calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4).one(
       termination_top="LiF", termination_shift=0,
   )
   surface_b = calm.generate_surfaces(calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4).one(
       termination_bottom="O", termination_shift=1,
   )
   with calm.verbosity("progress"):
       search = calm.search_interfaces(
           surface_a, surface_b, max_supercell_index=20, max_principal_strain=0.15,
           max_atoms=1500, max_candidates=1000, mismatch_weight=0.5,
       )
   if search.best is None:
       raise RuntimeError(search.summary())

The ``with calm.verbosity("progress")`` block reports the chosen faces and index limit when the search starts. At completion, check for **429 of 429 matches retained** and **4 retained on front**. Longer searches also report completed index pairs. Leaving the block restores the previous setting, so the rest of the script runs with CALM's quiet default.

.. _sec-compare-query-the-saved-search-and-build-one-match:

Query the saved search and build one match
------------------------------------------

The search score is not a thermodynamic quantity. Here the aim is to build the highest-ranked member of the original Pareto front that meets the tighter strain limit.

Save once. Use the reopening example below in a later :ref:`project session <sec-queries-query-a-study>`.

.. code-block:: python

   project_dir = root / "compare-candidates.calm"
   name = "lif-li2o-candidate-comparison"
   with calm.open_project(project_dir) as project:
       project.save(search, name=name)

   # Keep the original search's Pareto membership and rank.
   strain_limit = 0.08
   with calm.open_project(project_dir, read_only=True) as project:
       matches = project.candidates(search=name).where("strain", "<=", strain_limit)
       print(f"{matches.count()} saved matches meet the strain limit.", flush=True)
       front = matches.where("is_pareto", "==", True)
       shortlist = front.order_by("rank").limit(5).page()
       if not shortlist:
           raise RuntimeError(f"No Pareto match meets the strain limit of {strain_limit}.")
       selected = project.load(shortlist[0])

   interface = selected.build(alpha=0.5, gap=1.5)

#. ``.where("strain", "<=", strain_limit)`` limits the largest absolute principal Hencky strain to 0.08. Of 429 matches, 52 pass.
#. ``is_pareto`` tests membership in the **original** front. Three of its four members pass the limit.
#. ``.order_by("rank").limit(5).page()`` retrieves up to five entries in saved rank order. ``project.load(shortlist[0])`` turns the first entry into the exact candidate to build. An empty shortlist stops the example. The project remains available to query.

.. _sec-compare-reopen-a-saved-comparison:

Reopen a saved comparison
^^^^^^^^^^^^^^^^^^^^^^^^^

The script reports 0.01916 for the unstrained 88-atom match. At equal partition the applied logarithmic strains are +0.00958 and −0.00958. The query filters the unstrained mismatch.

The project stores the search. Loading a row recovers the match without
repeating the search. The final build constructs a new interface from that
match.

* For lesson 02, run the block below from the checkout root.
* For the download or notebook, set ``project_dir`` to
  ``"my-candidate-comparison/compare-candidates.calm"`` in the original
  working directory.

At the original strain limit, compare ``interface.candidate.occurrence_id``
with the first member's ``occurrence_id`` in ``outputs/selected.vasp.json``
beside that project. To export a revised selection, set ``output`` to a
fresh writable ``Path`` and run only the ``calm.export`` line in the next
section. The table and plot commands require the original search session.

.. code-block:: python

   import calm

   project_dir = "examples/work/compare-candidates/compare-candidates.calm"
   name = "lif-li2o-candidate-comparison"
   strain_limit = 0.08
   with calm.open_project(project_dir, read_only=True) as project:
       rows = (project.candidates(search=name)
               .where("strain", "<=", strain_limit)
               .where("is_pareto", "==", True).order_by("rank").page())
       choices = [project.load(row) for row in rows]
       for pair in choices:
           print(pair.occurrence_id, pair.supercell_a, pair.supercell_b)
   if not choices:
       raise RuntimeError("No qualifying match. Reconsider the strain limit.")
   selected = choices[0]
   interface = selected.build(alpha=0.5, gap=1.5)
   assert interface.candidate.occurrence_id == selected.occurrence_id

.. _sec-compare-export-the-model-and-plot-the-tradeoff:

Export the model and plot the tradeoff
--------------------------------------

.. code-block:: python

   calm.export(interface, output / "selected.vasp", metadata="json")
   search.candidates.write_table(output / "candidates-all.csv")
   pareto = search.pareto
   pareto.write_table(output / "candidates-pareto.csv")
   if plot:
       from matplotlib import pyplot as plt

       view = search.plot("pareto")
       view.export(output / "candidate-pareto.png")
       plt.close(view.figure)

``calm.export`` writes the built structure and a JSON record of its identity and atom order. With ``--plot``, ``search.plot("pareto")`` shows all retained matches and highlights the full front, including the 20-atom match that exceeds the strain limit. ``view.export`` saves the plot as a PNG.

.. _sec-compare-inspect-the-result:

Inspect the checkout run
------------------------

Search progress goes to standard error. The script prints the query results and the size of the selected model to standard output.

.. code-block:: text

   52 saved matches meet the strain limit.
   Shortlisted 3 of 4 Pareto matches.
   Built 88 atoms at maximum strain 0.01916.

In ``examples/work/compare-candidates/outputs/``, follow the ``occurrence_id`` from ``selected.vasp.json`` through the tables from the same search.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Output
     - What to check
   * - ``candidates-all.csv``
     - All 429 matches, with atom count, strain and mismatch.
   * - ``candidates-pareto.csv``
     - The four original size–mismatch tradeoffs.
   * - ``candidates-shortlist.csv`` (checkout run)
     - The script copies the qualifying rows in query order.
   * - ``selected.vasp`` and ``selected.vasp.json``
     - The built bicrystal and the mapping from VASP order to CALM sites.
   * - ``run-summary.json``
     - The chosen occurrence under ``selected_candidate``.
   * - ``candidate-pareto.png``
     - The full front when you request ``--plot``.

.. _sec-compare-which-model-would-you-build:

Effect of the strain limit
--------------------------

Compare the plot coordinates with ``max_principal_strain`` in the shortlist.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Saved rank
     - Estimated size
     - ``d_cell``
     - Maximum absolute principal strain
   * - 0
     - 88 atoms
     - 0.05418
     - 0.01916
   * - 1
     - 224 atoms
     - 0.00128
     - 0.00045
   * - 2
     - 224 atoms
     - 0.00128
     - 0.00045

Rerun the reopening example at 0.01. Both remaining rows have 224 atoms. Compare ``supercell_a`` and ``supercell_b`` in order. The first Li₂O columns are (3,−1) and (−3,−1). Inspect both contacts at the same partition and translation. If neither relationship is independently preferred, keep both. Record each ``occurrence_id`` and verify it against ``interface.candidate.occurrence_id`` after building. At zero the shortlist is empty. Stop before building, since a notebook may retain a previous selection. See :ref:`how different pairings affect the contacts <sec-selection-compare-search-limits-on-mg-and-zno>` and :ref:`record the chosen occurrence <sec-selection-inspect-exact-candidate-occurrences>`.

The :doc:`Cu/Ni example <adhesion>` uses energy to compare strain partitions and registries after geometric matching.
