Candidate selection and search limits
=====================================

**Start with ordered slabs**
   Use :doc:`Lattice matching <matching>` for a complete LiF/Li₂O search and build. :ref:`SearchSettings <sec-search-api-searchsettings>`.

**Check what the search retained**
   Distinguish a complete search with zero retained matches from an incomplete search. :ref:`InterfaceSearchResult <sec-results-interfacesearchresult>`.

**Keep the exact occurrence**
   Use the candidate from the original search or load its saved occurrence before building. :ref:`InterfaceCandidate <sec-results-interfacecandidate>`.

For a fixed pair of terminations, the index, strain and atom limits determine which matches enter the comparison. The retention limit controls how many of them you can inspect.

The :download:`saved-study script <../examples/selection.py>` runs the search, writes a shortlist CSV and saves the search in ``study.calm``.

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

``surface_a`` and ``surface_b`` are ordered: A supplies its top contact face, B its bottom face. The operation is calculator-free. ``max_principal_strain`` is the inclusive bound on the largest absolute principal Hencky mismatch between the **unstrained** paired cells. It is not the strain later assigned to one slab. For example, a limit of 0.10 admits principal length ratios between approximately 0.905 and 1.105 (the exponentials of −0.10 and +0.10). Pass a ``SearchSettings`` object **or** individual search keywords, not both.

The supercell index, atom count and strain limit determine which matches are admitted. ``max_candidates`` limits only how many are retained for inspection, after the admitted population has been ranked. Increasing ``max_supercell_index`` allows larger multiples of **each** primitive surface area and more pairs to test. A fixed ``max_atoms`` can still exclude them, especially for thick slabs. Record ``max_atoms`` alongside ``mismatch_weight`` when comparing ranks. The cap also sets the :ref:`scale of the size penalty <sec-ranking-ranking-and-retention>`, so changing it can reorder the same matches. Changing ``alpha`` at construction cannot recover a pair outside the mismatch bound.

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

For the :doc:`first lesson <first-interface>`, limiting each surface to one primitive cell at ``max_principal_strain=0.08`` admits zero matches. With the lesson’s original bounds and ``max_candidates=0`` the counts are 60 admitted and zero retained. Both calls complete. Reducing the retention cap cannot make an incomplete enumeration finish.

See :ref:`search settings <sec-search-api-searchsettings>` for defaults. :ref:`Build a selected match <sec-building-construct-one-candidate>` to choose the strain on each side. For problems with the cuts, :ref:`check the selected faces <sec-thickness-generate-and-select>`.

.. _sec-selection-compare-search-limits-on-mg-and-zno:

Compare search limits on Mg and ZnO
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

For Mg on polar ZnO, two different orientations of the atomic motifs can give the same geometric score. Keep both until you have a physical reason to choose. This calculator-free recipe uses unrelaxed hcp Mg and wurtzite ZnO with illustrative lattice constants. Run it from the checkout root with the science dependencies and an unused output directory.

.. code-block:: bash

   python examples/recipes/diagnose_search_bounds.py

The signed basal cut is ``(0, 0, 1)`` in three-index notation. Two stacking steps give four Mg atoms on A and eight atoms on B, with O on the bottom of B and Zn on top. Each primitive surface cell is a rhombus with a 60° angle. The edges are 3.209 Å for Mg and 3.250 Å for ZnO. The shapes agree, so the principal log mismatches in both directions are :math:`\ln(3.250/3.209)\simeq0.01270`.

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

At index one, the tighter mismatch limit excludes the primitive pair. With the looser limit both 12-atom matches lie on the search Pareto front. The script prints both ZnO supercell bases as integer columns. The decorated surfaces distinguish the two correspondences even though the mismatch and atom count agree. A cap of one retains only one of these choices.

Build both primitive pairs at the same fractional translation to see what the score leaves unresolved. In one orientation, O projects onto a surface Mg site. In the other, O projects into a hollow between three Mg atoms. The figure puts the atop site first, independent of search rank.

.. figure:: _static/figures/use/mg-zno-pairings.svg
   :alt: Plan views at zero translation. Oxygen rings surround Mg sites in the left panel and sit between them in the right panel.
   :target: _static/figures/use/mg-zno-pairings.svg
   :width: 580px

   The outline encloses one common cell. Only the outermost Mg and O planes are shown. Both builds use the same Mg frame, a midpoint strain partition and two 2 Å gaps. Changing the translation can change which sites coincide.

Raising the index bound to eight admits two more pairs, each of index seven on both sides. They cost 84 atoms without reducing the mismatch. An 80-atom budget excludes them before ranking. For this comparison, keeping both small matches is more informative than raising the index.

The recipe builds both index-one occurrences with two 2 Å gaps, midpoint
strain partition and zero fractional translation. Its lateral offsets use
the nearest in-plane periodic image. Check Mg top to O bottom inside the
cell, then Zn top to Mg bottom across the boundary. At these settings
the offsets are near zero for both contacts in the atop pairing and about
1.865 Å for both in the hollow pairing.

If your geometric target is O over Mg inside the cell, inspect
``examples/recipes/outputs/diagnose-search-bounds/selected-atop.vasp``. Keep ``examples/recipes/outputs/diagnose-search-bounds/alternative-hollow.vasp``
for comparison. Match each JSON companion's ``occurrence_id`` to its row
in ``examples/recipes/outputs/diagnose-search-bounds/retained-matches.csv`` and use ``output_to_source`` to map atom
order. The table records both choices. To recover a build directly from
its saved occurrence, use :doc:`projects`. These coordinates describe a
geometric preference at one registry and cannot establish relative stability.

.. _sec-selection-follow-a-calculation:

Follow a calculation
--------------------

CALM starts quietly. Use ``calm.set_verbosity("summary")`` once at the top of a script for one outcome per operation. Switch to ``"progress"`` for a long calculation. In a notebook, use a block to restore the previous setting when the cell finishes, even if an exception interrupts the call.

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

For longer runs, CALM reports major stages and counts completed index pairs at most once every 30 seconds. The pairs vary in cost. The count measures work completed, not time remaining. A calculator call can stay silent until it returns. Read the outcome before changing a bound:

* A completed search with no matches found none within the stated index, strain, and atom bounds.
* A completed search with capped retention found matches but returned only those permitted by ``max_candidates``. A cap of zero can return none even if matches were admitted.
* An incomplete search stopped before covering its requested domain. This is not evidence of no matches. Inspect ``IncompleteSearchError.settings`` and ``IncompleteSearchError.diagnostic`` before deciding whether to narrow the bounds.

In an unconverged optimization, compare the terminal optimizer residual with the target and check whether the step budget was exhausted. Inspect the terminal geometry before changing settings.

Progress also covers surface generation, construction, refinement, relaxation, energy evaluation, saves and exports. Inspect a partial scan's ``points`` or a registry search's ``samples`` for individual failures. A saved relaxation and a successful energy evaluation are separate outcomes. For many short calls, use ``with calm.verbosity("quiet"):`` inside your loop and print your own totals. Warnings and exceptions remain active.

.. _sec-selection-scripts-batch-jobs-and-diagnostics:

Scripts, batch jobs and diagnostics
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Progress goes to the current standard error stream. On a terminal, long messages wrap under their label; redirected feedback retains one line per message. Redirect it separately from any results you print to standard output.

.. code-block:: bash

   python -u search.py > matches.txt 2> progress.log

Use a separate output directory per job and enable progress on just the reporting process. Temporary settings belong to the current thread and async task. New processes start quiet. The ``calm`` command keeps its JSON output in every mode.

Technical details use Python's ``calm.diagnostics`` logger at ``DEBUG`` in all modes. CALM installs no handlers. If your application already routes debug records, use that configuration. To capture a diagnostic file in a standalone script, add a handler for the duration of the calculation.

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

Diagnostic records can explain exclusions, reuse decisions and exception locations. The caller handles the original traceback. Keep scientific results and their provenance in :doc:`the project <projects>` or explicit exports.

.. _sec-selection-inspect-exact-candidate-occurrences:

Inspect exact candidate occurrences
-----------------------------------

.. code-block:: python

   candidates = search.candidates
   front = search.pareto
   print(len(candidates), len(front))
   rows = candidates.to_rows()

CALM determines the Pareto front across all admitted matches, but ``search.pareto`` contains only retained members of that front. A front recomputed on a filtered collection answers a different question: what is nondominated within that subset? The front is a size–mismatch tradeoff. ``score`` is a geometric ranking, not an energy.

Candidate CSV files preserve ``occurrence_id``, which identifies the candidate in this particular search. Use that field when recording an exact shortlist or joining selection output back to the saved search. ``scientific_id`` identifies the intrinsic candidate recipe and does not replace occurrence identity.

For exact replay, :doc:`save the search and built interface <projects>` and reopen those records. A saved search preserves its ordered occurrences and IDs. A saved interface preserves the cell, coordinates and side membership. A fresh search can select a different :ref:`representative <sec-ranking-choosing-a-representative>` or reorder close matches. Even when the integer maps agree, numerical differences can change the search evidence, occurrence IDs and built interface IDs. Use rank only within the recorded search.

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
