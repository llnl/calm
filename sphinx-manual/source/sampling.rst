Strain scans and registry searches
==================================

The :doc:`scan examples <building>` show how to inspect the samples in a :ref:`RegistrySearchResult <sec-results-registrysearchresult>`.

A :doc:`strain scan <building>` varies the common lattice. A registry search varies the in-plane translation at fixed lattice.

Use an unrelaxed interface built from a candidate. Both source bulks must have been optimized with the same identified calculator used for the scan. See :ref:`calculator prerequisites <sec-building-compare-strain-partitions>`.

.. _sec-sampling-strain-scans:

Strain scans
------------

``calm.scan_strain_partition()`` evaluates a sorted grid of distinct ``alphas`` with a calculator. Select the objective according to the reference state.

* ``total_energy_eV`` ranks unrelaxed samples of the same composition by the joined total energy in eV. An additive energy offset common to all samples leaves the ranking unchanged. Exact ties select the lowest α.
* ``gamma_eV_per_A2`` measures the excess over compatible strained-bulk references at **each** sample. A composition-balanced subtraction cancels a common per-element energy offset. The strained-bulk subtraction removes elastic contributions present in the total energy, so the two objectives can select different samples. Use the standalone scan with ``interface_excess_strained_bulk``, the realized area and ``n_interfaces=2``.
* ``potential_energy_density_eV_per_A2`` is a diagnostic and historical objective. Adding a constant :math:`C` to the raw totals shifts each density by :math:`C/A(\alpha)`, which changes with the area and can change the winner. Saved scans retain their original scores and selection. Use a new project result name when switching objectives.

For the square, :math:`A(\alpha)=A_A e^{2\alpha\varepsilon}`. At fixed composition, :math:`[E(\alpha)-E(\alpha_0)]/A_{\rm ref}` with a single positive reference area gives the same ranking as total energy.

Inspect the sample statuses and the selected interface. The minimum is conditional on the sampled path at fixed fractional registry and gap controls. An endpoint minimum may call for finer sampling near that endpoint.

.. _sec-sampling-metropolis-registry-search:

Metropolis registry search
--------------------------

``calm.search_registry()`` holds the cell, strain partition, compositions and both gaps fixed. Each proposal adds a Gaussian displacement in fractional coordinates and wraps the result into the unit square,

.. math::

   q'=(q+\sigma\xi)\bmod 1,\qquad \xi\sim\mathcal N(0,I_2).

The proposal scale :math:`\sigma=0.08` corresponds to a standard deviation of 0.5215 Å per Cartesian component in the midpoint square before wrapping. In a general cell the Cartesian covariance is :math:`\sigma^2XX^{\mathsf T}`. The same fractional setting therefore gives longer moves along the rectangle's long edge.

For a successful evaluation let :math:`\Delta` be the change in unrelaxed total energy per area. With :math:`\tau=0.03` eV/Å² the acceptance probability is

.. math::

   p=\min\{1,\exp(-\Delta/\tau)\}.

Downhill and equal-energy moves are accepted. For an uphill move CALM draws :math:`u` uniformly on :math:`[0,1)` and checks :math:`\ln u<-\Delta/\tau`. Because the area is fixed, the exponent is :math:`-[E(q')-E(q)]/(A\tau)`. For the 88-atom square an increase of :math:`A\tau=1.275` eV would pass with probability :math:`e^{-1}`. This example follows from :math:`\tau` and the area alone. It requires no LiF/Li₂O energy evaluation.

This fixed scale controls uphill moves. It has units of energy per area, so it cannot be interpreted as a material temperature in kelvin. The default is 500 proposals with a fractional step scale of 0.08. ``RegistrySettings`` lets you change ``steps``, ``translation_step`` and ``seed``.

CALM combines the seed with the physical build, starting translation, calculator and settings to seed PCG64. Isolated slab padding plays no role. The search returns the best sampled state, which can differ from the final accepted state. A finite walk may miss other minima, and the best unrelaxed registry may change after atomic relaxation.

For fixed area A, the total-energy form in the manuscript overview has β = 1/(AΘ), where Θ (τ here) is the energy-per-area acceptance scale. The initial structure competes with every successful evaluation. The first occurrence of the lowest unrounded score wins. Failed evaluations have no score. A failed start leaves no best state. Check the result status before using the geometry.

.. _sec-sampling-following-one-walk:

Following one walk
^^^^^^^^^^^^^^^^^^

For an evaluated sequence, the :doc:`Cu/Ni tutorial <adhesion>` uses ASE EMT, seed 20260801 and 16 proposals from :math:`(0.20,0.35)`. The left panel shows fractional coordinates, with :math:`q_1` increasing to the right and :math:`q_2` upward. The right panel follows the energy per area of the current state.

.. raw:: html

   <figure class="calm-figure calm-steps">
   <p><a href="_static/figures/understand/registry-translation-torus.svg"><img alt="Replay of a 16-step Metropolis walk. Steps 6 and 11 are rejected, step 10 crosses the left edge, and step 14 has the lowest energy density." src="_static/figures/understand/registry-translation-torus.svg"/></a>
   </p>
   <figcaption>The line stays at the previous energy when a move fails the acceptance test. The current state is ringed when it is also the best. Lines join observations and do not estimate energies between them. Opposite edges coincide. Crosses mark rejected trials. Step 16 was accepted, but step 14 supplies the returned registry.</figcaption>
   </figure>

Print and the linked SVG show the default state.

* **Step 6.** The proposed energy density rises from 0.16759 to 0.17987 eV/Å². The acceptance probability is 0.664. The uniform draw of 0.878 exceeds it, so the walk stays at step 5.
* **Step 10.** A small negative move takes :math:`q_1` from 0.0011 to 0.9591 through the periodic boundary.
* **Steps 14 and 16.** Their densities are 0.1518050 and 0.1518056 eV/Å². CALM returns the geometry from step 14 for relaxation. This numerical distinction says little about physical stability.

Try :doc:`the Cu/Ni calculation <adhesion>` or see :doc:`build and refine <building>` for the calls and result checks.

.. _sec-sampling-references:

References
----------

* M. Moakher, “A differential geometric approach to the geometric mean of symmetric positive-definite matrices,” *SIAM Journal on Matrix Analysis and Applications* **26**, 735–747 (2005), `doi:10.1137/S0895479803436937 <https://doi.org/10.1137/S0895479803436937>`__.
* P. Neff, B. Eidel, and R. J. Martin, “Geometry of logarithmic strain measures in solid mechanics,” *Archive for Rational Mechanics and Analysis* **222**, 507–572 (2016), `doi:10.1007/s00205-016-1007-x <https://doi.org/10.1007/s00205-016-1007-x>`__.
* N. Metropolis *et al.*, “Equation of state calculations by fast computing machines,” *Journal of Chemical Physics* **21**, 1087–1092 (1953), `doi:10.1063/1.1699114 <https://doi.org/10.1063/1.1699114>`__.
