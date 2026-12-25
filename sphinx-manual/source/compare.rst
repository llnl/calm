Comparing interface candidates
==============================

At index limit 20, four of 429 LiF/Li₂O matches lie on the Pareto front.
Which of those four satisfy a tighter strain limit?

Run the :download:`standalone script <../examples/compare.py>` with ``python compare.py`` in an empty directory. Results go to ``my-candidate-comparison/``. Set ``plot=True`` to include the figure.

Each point gives the atom count and mismatch of one or more correspondences.
For the unstrained LiF and Li₂O cells, the principal stretches
:math:`\lambda_i` determine the :ref:`logarithmic strains <sec-strain-principal-logarithmic-strains>`
and the dimensionless distance

.. math::

   \varepsilon_i = \ln\lambda_i, \qquad
   d_{\mathrm{cell}} = 2\sqrt{\varepsilon_1^2+\varepsilon_2^2}.

Compression and extension both increase ``d_cell``. The
:doc:`Pareto front <ranking>` lies toward the lower left. A limit of 0.08
on :math:`\max_i |\varepsilon_i|` cannot be drawn as a horizontal line here.

.. figure:: _static/figures/tutorials/candidate-selection.svg
   :alt: Four Pareto matches among 429 LiF and lithium oxide candidates. The 20-atom match exceeds the strain cutoff. The 88-atom and both 224-atom matches pass.
   :target: _static/figures/tutorials/candidate-selection.svg
   :width: 580px

   The four Pareto matches occupy three positions. The 20-atom cell fails the strain limit. The diamonds mark the shortlisted matches, including two distinct correspondences at 224 atoms.

.. _sec-compare-why-a-larger-repeat-can-help:

Why a larger repeat can help
----------------------------

The three sizes all pair square supercells. Compare their unstrained edges.

.. figure:: _static/figures/tutorials/candidate-repeats.svg
   :alt: Unstrained LiF and Li₂O squares. Increasing the cell size from 20 to 88 to 224 atoms reduces d_cell from 0.36975 to 0.05418 to 0.00128.
   :target: _static/figures/tutorials/candidate-repeats.svg
   :width: 580px

   Each number inside a square counts primitive surface cells. All six squares use the same scale. The last column shows one of the two 224-atom correspondences. Compare their ordered integer maps to distinguish them.

For the 88-atom match, the unstrained edges are 6.4565 Å and 6.5813 Å.
Their log ratio gives 0.01916 in each direction and ``d_cell = 0.05418``.

.. _sec-compare-run-the-example:

Run the example
---------------

For the additional tables, run the checkout recipe from the repository
root. Choose a fresh ``OUTPUT`` in ``examples/recipes/_support.py`` for reruns.

.. code-block:: bash

   python -c "import calm, ase, spglib, sqlalchemy"

.. code-block:: bash

   python examples/recipes/compare_ionic_matches.py

.. _sec-compare-search-a-larger-candidate-space:

Search a larger candidate space
-------------------------------

In a notebook, start in a fresh directory and set ``plot = True`` for a PNG.

.. code-block:: python

   from pathlib import Path
   import calm

   root = Path("my-candidate-comparison")
   output = root / "outputs"
   output.mkdir(parents=True)
   plot = True

Keep the :doc:`same terminations <first-interface>` and raise the index
limit from 12 to 20 and the atom limit from 1,000 to 1,500.

.. code-block:: python

   # Use the same faces as ionic_interface.py, but allow larger cells.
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
       ).require_complete()

Check the :ref:`progress report <sec-selection-follow-a-calculation>`
for 429 retained matches and four on the front.

.. _sec-compare-query-the-saved-search-and-build-one-match:

Query the saved search and build one match
------------------------------------------

Select by saved rank within the original front. The score measures geometry.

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
       shortlist = front.order_by("rank").limit(5).to_rows()
       if not shortlist:
           raise RuntimeError(f"No Pareto match meets the strain limit of {strain_limit}.")
       selected = search.by_occurrence_id(shortlist[0]["occurrence_id"])

   interface = selected.build(alpha=0.5, gap=1.5)

Of 429 matches, 52 pass the 0.08 strain limit. Three belong to the
**original** front. The query returns up to five rows in rank order with
their :doc:`population metadata <queries>`. To restrict the population
*before* computing its front, use :ref:`orientation-comparison`.

.. _sec-compare-reopen-a-saved-comparison:

Reopen a saved comparison
^^^^^^^^^^^^^^^^^^^^^^^^^

The query uses the unstrained mismatch (0.01916 for the 88-atom cell).
Reopen the project from the checkout root without rematching. For the
download or notebook, replace the path assignment with ``project_dir = "my-candidate-comparison/compare-candidates.calm"``
in the original working directory.

At the original limit, check the built occurrence ID against the first
member of ``selected.vasp.json`` (under ``outputs/`` for the download).

.. code-block:: python

   import calm

   project_dir = "examples/recipes/outputs/compare-candidates/compare-candidates.calm"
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
       with plt.rc_context({"savefig.dpi": 300}):
           view.export(output / "candidate-pareto.png")
       plt.close(view.figure)

The plot includes all retained matches. It highlights the original front,
including the 20-atom match excluded by the strain limit. After reopening,
use only ``calm.export`` with a fresh output path.

.. _sec-compare-inspect-the-result:

Inspect the checkout run
------------------------

.. code-block:: text

   52 saved matches meet the strain limit.
   Shortlisted 3 of 4 Pareto matches.
   Built 88 atoms at maximum strain 0.01916.

Trace the ``occurrence_id`` in ``selected.vasp.json`` through the checkout tables.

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
     - The full search front at 300 dpi.

.. _sec-compare-which-model-would-you-build:

Effect of the strain limit
--------------------------

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Saved rank
     - Atom count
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

At 0.01, both remaining matches have 224 atoms. Compare the ordered maps.
The first Li₂O columns are (3,−1) and (−3,−1). Inspect :ref:`both contacts <sec-selection-compare-search-limits-on-mg-and-zno>`
at fixed partition and translation. Keep both :ref:`occurrences <sec-selection-inspect-exact-candidate-occurrences>`
unless you have an independent preference. At zero the shortlist is empty.
Stop before building to avoid reusing a previous notebook selection.

The :doc:`Cu/Ni example <adhesion>` uses energy to compare strain partitions and registries after geometric matching.
