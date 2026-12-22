Lattice matching
================

:func:`calm.search_interfaces` pairs integer supercells of two surface
lattices. A candidate specifies which two translations on A correspond
to which two on B. Increasing the cell area can reduce the strain
required for coherence. The example below finds two Pareto matches and
builds the 88-atom candidate from its exact correspondence.

Search bounds
-------------

For LiF(100) and Li₂O(100), select the contacting planes and set the
maximum index, principal mismatch and atom count.

The strain limit applies to the largest absolute principal Hencky strain
between the two unstrained cells. The cell distance shown in the plot
combines both principal strains. See :ref:`Principal mismatch <mismatch>`
for the two definitions and units.

.. literalinclude:: ../examples/matching.py
   :end-before: # Select rank 0

.. literalinclude:: ../examples/matching.txt
   :lines: 1-3
   :language: text

After grouping equivalent pairings, CALM retained all 60 distinct matches.
Each subsequent row gives the atom count, :ref:`cell distance <mismatch>`
and rank of a Pareto candidate. Rank 0 comes first after numerical ties
are resolved across all admitted matches.

Mismatch and size
-----------------

The 20-atom match and the 88-atom match are both on the Pareto front.
The smaller cell costs fewer atoms. The larger cell requires less stretch.
The search admits both at 0.15. A limit of 0.08 on the largest absolute
principal strain admits the 88-atom match and excludes the 20-atom match.

.. figure:: _static/matches.svg
   :width: 570px
   :alt: The 20-atom and 88-atom cells form the Pareto front among the 60 admitted matches.

   The 88-atom cell reduces the distance from 0.370 to 0.054 compared
   with the 20-atom cell. No admitted pair improves on either diamond
   in one quantity without increasing the other.

At the search bounds above, the 88-atom match has a geometric score
of 0.2532 and the 20-atom match scores 0.4358. The reduction in
mismatch outweighs the size penalty at ``mismatch_weight=0.5``.
See :ref:`the ranking formula <sec-ranking-ranking-and-retention>`
for the normalization and tie-breaking rules.

.. _matching-build:

Build the selected match
------------------------

The first ranked match pairs five LiF surface cells with four Li₂O
surface cells. Keep the :ref:`candidate object <sec-results-interfacecandidate>`
from this search so the build uses the same ordered integer maps.
``alpha=0.5`` shares the logarithmic strain equally. The two contact
gaps are initially 1.5 Å.

.. literalinclude:: ../examples/matching.py
   :start-at: # Select rank 0

.. literalinclude:: ../examples/matching.txt
   :lines: 4-5
   :language: text

The first line gives the two repeat counts and the maximum principal
mismatch. The second gives the built atom count and cell lengths in Å.
For file export, continue with :doc:`getting-started`. To reopen an
exact candidate from a saved search, see :doc:`compare`.

.. _orientation-comparison:

Compare ordered orientations
----------------------------

For Cu and Ni, compare the atom count and lattice distance
across nine ordered pairs. Use the same search bounds and three stacking
repeats on both sides. Each of these orientations has one termination.

.. code-block:: python

   import calm

   cu, ni = calm.tutorial_structure("cu"), calm.tutorial_structure("ni")
   hkl = [(1, 0, 0), (1, 1, 0), (1, 1, 1)]
   bounds = calm.SearchSettings(max_supercell_index=8, max_candidates=250,
                                max_principal_strain=0.15)

.. code-block:: python

   sweep = calm.search_orientations(cu, ni, millers_a=hkl, millers_b=hkl,
                                    layers=3, settings=bounds)
   view = sweep.plot()

The title counts the requested pairs. The legend identifies pairs with
retained matches. The line connects distinct points on the pooled Pareto front. The nine searches
retain 189 matches. Of the 24 occurrences on individual fronts, six
remain nondominated across all nine pairs. Several occupy the same point.
These measures describe geometry. They do not determine interface stability.

To keep every correspondence at the lowest lattice distance within 30 atoms,
apply the budget to the pooled front. Four occurrences share the six-atom point.

.. code-block:: python

   affordable = sweep.pareto().where(n_atoms=(None, 30))
   choices = affordable.top(1, by="d_cell", include_ties=True)

A limit on the Ni repeat index can remove a dominating match. Apply it
before computing the front. The 65 eligible occurrences yield six front
members. Filtering the original front leaves only five.

.. code-block:: python

   eligible = sweep.candidates().where(k_b=(None, 5))
   eligible_front = eligible.pareto(scope="collection")

Pass an ordered pair or list of pairs to ``sweep.candidates(pairs)`` to
limit the population. Completed empty searches contribute zero rows.
Every selected search must have finished with full retention.

To compare Cu(100)/Ni(110) with Cu(110)/Ni(100), keep the material order
fixed and change the Miller indices. Each call recomputes membership
within the selected population.

.. code-block:: python

   first, second = (hkl[0], hkl[1]), (hkl[1], hkl[0])
   single = sweep.plot(first)
   subset = sweep.plot([first, second])
   subset.export("two-pairs.svg")

Inspect ``sweep.to_rows()`` for coverage. To build a particular occurrence
at a plotted point, use the same position in ``view.table`` and
``view.selected``. The example chooses the last occurrence at the first
point in source order. A click with :doc:`interactive selection <plotting>`
can replace the first line.

.. code-block:: python

   view.select_point(*view.points[0])
   print(view.table[-1]["pair"], view.table[-1]["occurrence_id"])
   interface = view.selected[-1].build(gap=1.6, periodic_gap=2.0)
   calm.export(interface, "chosen.vasp", metadata="json")

See :ref:`search_orientations <sec-search-api-search-orientations>` for
termination choices and :ref:`OrientationSweep <sec-results-orientationsweep>`
for incomplete searches and retention limits.

Search function
---------------

.. py:calm-function:: calm.search_interfaces

   :param surface_a: Slab contributing its top face.
   :param surface_b: Slab contributing its bottom face.
   :param settings: A ``SearchSettings`` object. Alternatively, pass controls as keywords.
   :param max_supercell_index: Maximum index on each surface (default 12).
   :param max_principal_strain: Upper bound on the largest absolute principal logarithmic mismatch (default 0.10).
   :param max_atoms: Inclusive upper bound on atom count (default 1000).
   :param max_candidates: Maximum number retained after classification (default 25).
   :param mismatch_weight: Weight of the mismatch term, from 0 to 1 (default 0.5).
   :returns: An :ref:`InterfaceSearchResult <sec-results-interfacesearchresult>` with ranked candidates and Pareto membership.

See the :ref:`full search signature <sec-search-api-search-interfaces>`
and :ref:`all search settings <sec-search-api-searchsettings>`.

:download:`Download the matching example <../examples/matching.py>`

See also
--------

* :doc:`Search limits and exact selection <selection>`
* :doc:`Linked plots and tables <plotting>`
* :doc:`Ranking formula and atom cap <ranking>`
* :doc:`Search and build settings <search-api>`
