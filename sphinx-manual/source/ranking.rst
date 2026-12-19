Pareto selection and ranking
============================

The :doc:`lattice-matching guide <matching>` runs the 60-match LiF/Li₂O search. The :doc:`worked derivation <derivation>` recovers its integer maps and strain.

.. _sec-ranking-pareto-dominance:

Pareto dominance
----------------

The two objectives are the estimated interface atom count ``n_atoms_estimate`` and the dimensionless distance ``d_cell``. CALM compares distances rounded to twelve decimal places, with ties rounded to even. Candidate :math:`x` dominates candidate :math:`y` when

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

Here :math:`w` is ``mismatch_weight``. Smaller scores rank first. At :math:`w=0` only size enters the score. At :math:`w=1` only mismatch enters it. For equal scores CALM compares :math:`d_{\mathrm{cell}}`, then atom count, then uses deterministic ordering of the correspondence and its source. The score is a geometric ordering, not an elastic energy. Low mismatch does not imply favorable bonding or stability.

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

.. _sec-ranking-references:

References
----------

* A. Zur and T. C. McGill, “Lattice match: An application to heteroepitaxy,” *Journal of Applied Physics* **55**, 378–386 (1984), `doi:10.1063/1.333084 <https://doi.org/10.1063/1.333084>`__.
* P. Lazić, “CellMatch: Combining two unit cells into a common supercell with minimal strain,” *Computer Physics Communications* **197**, 324–334 (2015), `doi:10.1016/j.cpc.2015.06.020 <https://doi.org/10.1016/j.cpc.2015.06.020>`__.
* P. Neff, B. Eidel, and R. J. Martin, “Geometry of logarithmic strain measures in solid mechanics,” *Archive for Rational Mechanics and Analysis* **222**, 507–572 (2016), `doi:10.1007/s00205-016-1007-x <https://doi.org/10.1007/s00205-016-1007-x>`__.
* M. Ehrgott, *Multicriteria Optimization*, 2nd ed., Springer (2005), `doi:10.1007/3-540-27659-9 <https://doi.org/10.1007/3-540-27659-9>`__.
