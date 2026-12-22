Pareto selection and ranking
============================

The :doc:`lattice-matching guide <matching>` runs the 60-match LiF/Li₂O search. The :doc:`worked derivation <derivation>` recovers its integer maps and strain.

.. _sec-ranking-pareto-dominance:

Pareto dominance
----------------

The two objectives are the :ref:`exact atom count <sec-supercells-counting-atoms>` ``n_atoms`` and the dimensionless distance ``d_cell``. CALM compares distances rounded to twelve decimal places, with ties rounded to even. Candidate :math:`x` dominates candidate :math:`y` when

.. math::

   N_x\le N_y,
   \qquad
   d_x\le d_y,

with a strict improvement in at least one objective. A Pareto candidate is not dominated by any other admitted candidate.

.. raw:: html

   <figure class="calm-figure calm-steps">
   <p><a href="_static/figures/understand/pareto-strain-size.svg"><img alt="All 60 LiF and Li₂O matches. Two share an atom count of 88. The square has a lower cell distance than the rectangle and every larger model." src="_static/figures/understand/pareto-strain-size.svg"/></a>
   </p>
   <figcaption>The dashed line tracks the smallest distance seen so far. Advance to 88 atoms to see how the square dominates the circled rectangle at the same cost. The 20-atom model stays on the front because it is cheaper. Some points coincide.</figcaption>
   </figure>

Print and the linked SVG show the default state.

CALM assigns ``is_pareto`` across the full admitted population before ranking and truncation. Equal points do not dominate one another. Changing bounds can change the front. In the :doc:`comparison tutorial <compare>` the index cap rises to 20 and the atom cap to 1,500. That separate search returns 429 matches, including two distinct 224-atom matches at the same point on its front. Filtering a table preserves the original membership.

.. _sec-ranking-ranking-and-retention:

Ranking and retention
---------------------

For positive strain limit :math:`\eta` and atom cap :math:`N_{\max}>N_0`, where :math:`N_0` is the sum of the two input slab atom counts, the largest possible cell distance is :math:`2\sqrt2\,\eta`, attained when both absolute principal strains reach the limit. Scaling the distance by that bound and the logarithmic size increase by its corresponding maximum gives the score

.. math::

   s=w\frac{d_{\mathrm{cell}}}{2\sqrt{2}\,\eta}
    +(1-w)\frac{\ln(N/N_0)}{\ln(N_{\max}/N_0)}.

Here :math:`w` is ``mismatch_weight``. At :math:`w=0` only size enters the score. At :math:`w=1` only mismatch enters it. Low mismatch alone says little about bonding or stability.

CALM ranks one :ref:`representative <sec-ranking-choosing-a-representative>` per class. Tiny numerical differences can otherwise decide between physically distinct orientations. With :math:`\tau=64\,2^{-52}\approx1.42\times10^{-14}`, the ranking proceeds as follows.

#. Start with the lowest remaining score :math:`s_0`. Take all classes with :math:`s-s_0\leq\tau`.
#. Within that band, take the lowest remaining cell distance :math:`d_0` and group distances satisfying :math:`d-d_0\leq\tau\max(1,d_0)`.
#. Order that group by increasing atom count, then lexicographically by the signed integers of the canonical ordered primitive pair key. Repeat step 2 until the band is empty, then start the next score band.

Every class keeps its original score, geometry and source. The bands affect neither admission nor Pareto membership. Each band has a fixed minimum, so a chain of small differences cannot extend it. Changing the admitted population can move that minimum. Different numerical libraries may still change the order near a boundary.

``search.best`` is the first retained match. ``top(n, by="score")`` uses recorded search ranks even after filtering or reversing a collection. ``where(score=...)`` compares the raw values, which can decrease slightly within a band. The ranking policy is part of the search request identity. Earlier saved searches keep their recorded ranks and occurrences. A fresh search can produce new request and occurrence IDs and a different shortlist at a tie.

When :ref:`querying a saved search <sec-queries-choose-the-scope-of-a-rank>`, use ``order_by("rank")`` to recover this order. An explicit ``order_by("score")`` sorts the stored numbers and can put a different orientation first.

For the worked search :math:`N_0=20`, :math:`N_{\max}=1000` and :math:`2\sqrt2\,\eta=0.42426`. The two front members therefore have scores

.. math::

   \begin{aligned}
   s_{20}(w)&=0.87152\,w,\\
   s_{88}(w)&=0.12771\,w+0.37873(1-w).
   \end{aligned}

Their order switches near :math:`w=0.3374`. The chosen :math:`w=0.5` puts the square first with 0.2532 against 0.4358. In particular, changing the weight changes this ordering while leaving dominance unchanged.

Increasing the atom cap reduces the size penalty for a given model. With ``max_atoms=None``, CALM uses :math:`10^{12}` for :math:`N_{\max}` internally. For example, repeat the worked search with ``mismatch_weight=0.2``. At ``max_atoms=1000`` the 20-atom match ranks first. At ``max_atoms=None`` the 88-atom square ranks first. Both searches admit the same 60 matches.

``max_candidates`` limits the returned list. CALM reserves space for the front first, taking its best-ranked members if the front alone exceeds the limit. It fills spare slots in rank order and returns the selected set in rank order. Compare ``search.n_admitted`` with ``search.n_retained`` before interpreting a plot as the whole search.

For the square match, :ref:`strain partitioning <sec-partition-the-metric-path>` determines how much of the full mismatch of 0.01916 each slab accommodates.

See :doc:`searches and candidates <selection>` to select a match and :doc:`build and refine <building>` to construct it.

.. _sec-ranking-choosing-a-representative:

Choosing a representative
-------------------------

A primitive pair class can contain several admitted source descriptions. One description supplies the build maps, rotations, provenance and reported metrics. Surface symmetry can relate descriptions whose decorated interfaces require a reflection to superpose.

Let :math:`s` be the geometric score and :math:`d` the cell distance. Both are dimensionless. With :math:`\tau=64\,2^{-52}\approx1.42\times10^{-14}`, CALM applies the following steps within each class.

#. Find the minimum score :math:`s_0` among all admitted descriptions. Keep those with :math:`s-s_0\leq\tau`.
#. Find the minimum distance :math:`d_0` among the survivors. Keep those with :math:`d-d_0\leq\tau\max(1,d_0)`.
#. Prefer the smallest atom count. Break any remaining tie by comparing the ordered source indices :math:`(k_A,k_B)`, repeat index, Hermite forms :math:`H_A,H_B`, oriented integer maps :math:`N_A,N_B`, then the B correspondence :math:`U`. Compare signed integers lexicographically, reading each matrix by rows.

Each comparison uses a single minimum. CALM requires finite, nonnegative ranking metrics. The selected description supplies the unrounded values used in the separate ranking of classes above.

.. _sec-ranking-references:

References
----------

* A. Zur and T. C. McGill, “Lattice match: An application to heteroepitaxy,” *Journal of Applied Physics* **55**, 378–386 (1984), `doi:10.1063/1.333084 <https://doi.org/10.1063/1.333084>`__.
* P. Lazić, “CellMatch: Combining two unit cells into a common supercell with minimal strain,” *Computer Physics Communications* **197**, 324–334 (2015), `doi:10.1016/j.cpc.2015.06.020 <https://doi.org/10.1016/j.cpc.2015.06.020>`__.
* P. Neff, B. Eidel, and R. J. Martin, “Geometry of logarithmic strain measures in solid mechanics,” *Archive for Rational Mechanics and Analysis* **222**, 507–572 (2016), `doi:10.1007/s00205-016-1007-x <https://doi.org/10.1007/s00205-016-1007-x>`__.
* M. Ehrgott, *Multicriteria Optimization*, 2nd ed., Springer (2005), `doi:10.1007/3-540-27659-9 <https://doi.org/10.1007/3-540-27659-9>`__.
