Candidate selection and search limits
=====================================

Use :doc:`matching` to set the search bounds. Run
:download:`selection.py <../examples/selection.py>` to save the ordered
search in ``study.calm`` and export a shortlist CSV.

.. _sec-selection-search-an-ordered-surface-pair:

Search an ordered surface pair
------------------------------

.. code-block:: python

   import calm

   surface_a = calm.generate_surfaces(
       calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4
   ).one(termination_top="LiF", termination_shift=0)
   surface_b = calm.generate_surfaces(
       calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
   ).one(termination_bottom="O", termination_shift=1)

   search = calm.search_interfaces(
       surface_a,
       surface_b,
       settings=calm.SearchSettings(
           max_principal_strain=0.10,
           max_supercell_index=16,
           max_atoms=1200,
           max_candidates=750,
           mismatch_weight=0.5,
       ),
   )
   print(search.summary())
   print(f"{search.n_retained} retained of {search.n_admitted} admitted")
   if search.best is None:
       print("No candidate is available to build.")

Slab A supplies its top face and B its bottom face. A principal Hencky limit
of 0.10 admits unstrained length ratios from exp(−0.10) to exp(0.10),
about 0.905–1.105. Changing ``alpha`` later cannot rescue an excluded pair.

The index limit applies to each side. Thick slabs can exceed ``max_atoms``
even at low indices. Record this bound with ``mismatch_weight`` because
it also :ref:`scales the size penalty <sec-ranking-ranking-and-retention>`.
``max_candidates`` limits retention after ranking. Supply either
:ref:`SearchSettings <sec-search-api-searchsettings>` or individual keywords.

.. _sec-selection-diagnose-an-empty-or-incomplete-search:

Diagnose an empty or incomplete search
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Observation
     - What it establishes
     - Next calculation
   * - ``search.complete`` and ``search.n_admitted == 0``
     - No match met all the bounds for these ordered slabs. The count alone cannot identify the limiting bound.
     - Check the cuts and slab atom counts. If affordable, raise the index bound alone and compare.
   * - ``search.n_admitted > 0`` and ``search.n_retained == 0``
     - The search found matches but kept none.
     - Repeat with positive ``max_candidates`` and the same scientific limits.
   * - :ref:`calm.IncompleteSearchError <sec-exceptions-incompletesearcherror>`
     - CALM stopped before covering the requested pairs. There is no result to rank.
     - Inspect the exception’s ``settings`` and ``diagnostic``. Compare ``required_entry_bound`` with ``entry_limit`` when reported. Check units, then try a smaller index or tighter mismatch limit and record the reduced scope.

In :doc:`first-interface`, index one and strain limit 0.08 admit no matches.
The original bounds with ``max_candidates=0`` admit 60 and retain none.
Both searches finish. Lowering retention does not reduce enumeration.

See :ref:`search settings <sec-search-api-searchsettings>` for defaults. :ref:`Build a selected match <sec-building-construct-one-candidate>` to choose the strain on each side. For problems with the cuts, :ref:`check the selected faces <sec-thickness-generate-and-select>`.

.. _sec-selection-compare-search-limits-on-mg-and-zno:

Compare search limits on Mg and ZnO
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Two orientations of unrelaxed hcp Mg on polar wurtzite ZnO tie geometrically.
Run the checkout recipe from the repository root with a fresh output directory.
The lattice constants are illustrative.
See :doc:`read-results` for the relation between these search limits and
the strain in each slab after partition.

.. code-block:: bash

   python examples/recipes/diagnose_search_bounds.py

Two (0, 0, 1) stacking steps give four atoms in Mg and eight in ZnO,
with O below and Zn above. The 60° rhombi have edges 3.209 and 3.250 Å.
Both principal mismatches equal :math:`\ln(3.250/3.209)\simeq0.01270`.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Maximum index
     - Mismatch limit
     - Atom limit
     - Retention cap
     - Admitted
     - Retained
   * - 1
     - 0.010
     - 1000
     - 5
     - 0
     - 0
   * - 1
     - 0.035
     - 1000
     - 0
     - 2
     - 0
   * - 1
     - 0.035
     - 1000
     - 1
     - 2
     - 1
   * - 1
     - 0.035
     - 1000
     - 5
     - 2
     - 2
   * - 8
     - 0.035
     - 1000
     - 5
     - 4
     - 4
   * - 8
     - 0.035
     - 80
     - 5
     - 2
     - 2

At index one the tighter limit excludes both matches. The looser limit
puts both 12-atom cells on the front. Retain both and compare the printed
ZnO basis columns at fixed registry. Oxygen lies over Mg in one orientation
and a threefold hollow in the other. The figure shows the atop site first.

.. figure:: _static/figures/use/mg-zno-pairings.svg
   :alt: Plan views at zero translation. Oxygen rings surround Mg sites in the left panel and sit between them in the right panel.
   :target: _static/figures/use/mg-zno-pairings.svg
   :width: 580px

   The outline encloses one common cell. Only the outermost Mg and O planes are shown. Both builds use the same Mg frame, a midpoint strain partition and a gap of 2 Å at each contact. Changing the translation can change which sites coincide.

An index limit of eight adds two index-seven pairs with unchanged
mismatch. Each needs 84 atoms, exceeding an 80-atom budget.

At zero shift and equal partition, inspect Mg/O
inside and Zn/Mg across the boundary. Nearest-image lateral offsets at
both contacts are nearly zero (atop) or 1.865 Å (hollow). These offsets
describe one registry and do not establish stability.

In ``examples/recipes/outputs/diagnose-search-bounds/`` compare
``selected-atop.vasp`` and ``alternative-hollow.vasp``. Match each
companion’s ``occurrence_id`` to ``retained-matches.csv`` and recover
atom order with ``output_to_source``.

.. _sec-selection-follow-a-calculation:

Follow a calculation
--------------------

CALM starts quiet. Use ``calm.set_verbosity("summary")`` for outcomes
or ``"progress"`` for longer runs. A context manager restores the previous
setting even after an exception.

.. code-block:: python

   with calm.verbosity("progress"):
       search = calm.search_interfaces(
           surface_a, surface_b, max_supercell_index=12,
           max_principal_strain=0.15, max_atoms=1000, max_candidates=500,
           mismatch_weight=0.5,
       )
   print(search.summary())

With the two four-layer surfaces from :doc:`the first lesson <first-interface>`, the progress lines look like this. Elapsed time varies.

.. code-block:: text

   Search       LiF (100) top LiF shift 0 / Li2O (100) bottom O shift 1 · index ≤ 12
   Search       Complete · 60 of 60 matches retained · 2 retained on front · 0.43 s

Progress reports stages and completed index pairs at most every 30 seconds.
Pair costs vary and a calculator call may stay silent until it returns.
Use the :ref:`diagnostic table <sec-selection-diagnose-an-empty-or-incomplete-search>`
to distinguish no admissions, limited retention and interruption.

Inspect failed scan ``points`` or registry ``samples`` individually.
For an unconverged run, check the final geometry, residual and step
budget. A saved relaxation alone does not establish energy evaluation.
Quiet mode leaves warnings and exceptions active.

.. _sec-selection-scripts-batch-jobs-and-diagnostics:

Scripts, batch jobs and diagnostics
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Redirect progress separately from results. Standard error uses one line
per message when redirected.

.. code-block:: bash

   python -u search.py > matches.txt 2> progress.log

Use one output directory per job. Enable progress only on the reporting
process. Temporary settings apply to the current thread and async task.
New processes start quiet. The CLI preserves JSON output.

In all modes ``calm.diagnostics`` logs at ``DEBUG`` without installing
handlers. To capture diagnostics temporarily, attach a handler.

.. code-block:: python

   import logging

   log = logging.getLogger("calm.diagnostics")
   previous = log.level, log.propagate
   file = logging.FileHandler("diagnostics.log", encoding="utf-8")
   try:
       log.setLevel(logging.DEBUG)
       log.propagate = False
       log.addHandler(file)
       search = calm.search_interfaces(surface_a, surface_b, max_supercell_index=12)
   finally:
       log.removeHandler(file)
       file.close()
       log.setLevel(previous[0])
       log.propagate = previous[1]

The caller handles the traceback. Preserve results and provenance in
:doc:`projects` or explicit exports.

.. _sec-selection-inspect-exact-candidate-occurrences:

Inspect exact candidate occurrences
-----------------------------------

.. code-block:: python

   candidates = search.candidates
   front = search.pareto
   print(len(candidates), len(front))
   rows = candidates.to_rows()

``search.pareto`` contains retained members of the front over all admitted
matches. Neither rank nor score measures energy.

Join candidate CSV rows by ``occurrence_id``. The ``scientific_id`` identifies
the recipe across occurrences. For replay, :doc:`save the search and build <projects>`.
A fresh search can change the :ref:`representative <sec-ranking-choosing-a-representative>`,
order and IDs even when the integer maps agree.

Here ``front.where(...)`` filters the **original front**. To find the front
of all eligible matches instead, :ref:`filter the candidates first <orientation-comparison>`.

.. code-block:: python

   shortlist = front.where(max_principal_strain=(None, 0.08)).top(5, by="score")
   shortlist.write_table("candidates-shortlist.csv")

Use ASE directly for further inspection:

.. code-block:: python

   if not shortlist:
       raise RuntimeError("No retained Pareto match meets the shortlist limit.")
   candidate = shortlist[0]
   interface = candidate.build()
   atoms = interface.to_ase()

.. _sec-selection-optional-persistence:

Optional persistence
--------------------

Searches and their retained candidate populations can be named snapshots:

.. code-block:: python

   with calm.open_project("study.calm") as project:
       project.save(search, name="lif-li2o-100")
       restored = project.load("lif-li2o-100")
       assert restored.verify_identity()

Saved names are immutable bindings. Use a fresh name when identity-bearing search settings or surfaces change. Legacy project databases are unsupported and rejected without modification.
