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

Search function
---------------

.. py:calm-function:: calm.search_interfaces

   :param surface_a: Slab contributing its top face.
   :param surface_b: Slab contributing its bottom face.
   :param settings: A ``SearchSettings`` object. Alternatively, pass controls as keywords.
   :param max_supercell_index: Maximum index on each surface (default 12).
   :param max_principal_strain: Upper bound on the largest absolute principal logarithmic mismatch (default 0.10).
   :param max_atoms: Upper bound on estimated atom count (default 1000).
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
