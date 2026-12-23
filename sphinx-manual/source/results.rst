Structures and calculation results
==================================

* :doc:`Lattice matching <matching>` for selecting a candidate.
* :doc:`Read an interface result <read-results>` for interpreting bounds, contacts and exact occurrences.
* :doc:`Interface construction and refinement <building>` for building and inspecting the result.
* :doc:`Work of adhesion <adhesion>` for a converged energy workflow.

Scientific results come from their owning operations; their constructors are not part of the normal workflow. Use ``to_rows()`` for detached values and ``write_table()`` where supported.

The following methods raise ``calm.UnsupportedOperationError`` if the
requested result is unavailable. They inspect existing evidence without
rerunning a calculation. The same checks work on reopened results.

* ``require_converged()`` returns the optimized material or relaxed interface.
  On nonconvergence, inspect ``terminal_atoms`` or ``terminal_interface``.
* ``require_complete()`` returns the search or sweep after checking that all
  requested pairs finished and retained every admitted match. Zero matches
  within the bounds is a complete outcome.
* ``require_best()`` returns the first ranked occurrence from a complete,
  nonempty search. Use ``best`` to inspect the first retained match, if any.
* ``require_best_interface()`` returns the selected interface when all
  evaluations in a strain scan or registry search succeeded. A partial
  result can still have a ``best_interface`` among successful samples.
  Inspect ``samples`` and their ``failure`` fields before using it.

.. _sec-results-bulkoptimizationresult:

BulkOptimizationResult
----------------------

Import: ``calm.BulkOptimizationResult``. Report bulk optimization outcome, terminal geometry, and stopping evidence.

**Key attributes:** ``input_material``, ``material``, ``terminal_atoms``, ``converged``, ``settings``, ``calculator``, ``final_energy_eV``, ``n_steps``, ``max_atomic_force_eV_per_A``, ``max_optimizer_residual``, ``termination_reason``, ``geometry_transition``, ``terminal_stress_eV_per_A3``, ``optimizer_reported_converged``, ``status``, ``retained``

**Public operations**

* :calm-signature:`BulkOptimizationResult.require_converged`
* :calm-signature:`BulkOptimizationResult.plot`

.. _sec-results-surface:

Surface
-------

Import: ``calm.Surface``. A realized, detached finite slab derived from one bulk ``Material``.

**Key attributes:** ``scientific_id``, ``material``, ``miller``, ``generation``

**Public operations**

* :calm-signature:`Surface.to_ase`
* :calm-signature:`Surface.characterize`
* :calm-signature:`Surface.diagnose_molecular_cut`
* :calm-signature:`Surface.plot`

.. _sec-results-surfacecollection:

SurfaceCollection
-----------------

Import: ``calm.SurfaceCollection``. Small immutable ordered result sequence from surface generation.

**Public operations**

* :calm-signature:`SurfaceCollection.one`
* :calm-signature:`SurfaceCollection.where`
* :calm-signature:`SurfaceCollection.characterize`
* :calm-signature:`SurfaceCollection.plot`

``one`` returns the unique matching slab. No match raises ``LookupError``. Multiple matches raise ``calm.AmbiguousSelectionError``. Check both faces and the shift.

.. _sec-results-orientationsweep:

OrientationSweep
----------------

Import: ``calm.OrientationSweep``. Obtain this result from
:ref:`search_orientations <sec-search-api-search-orientations>`.

* :calm-signature:`OrientationSweep.summary`
* :calm-signature:`OrientationSweep.to_rows`
* :calm-signature:`OrientationSweep.candidates`
* :calm-signature:`OrientationSweep.pareto`
* :calm-signature:`OrientationSweep.require_complete`
* :calm-signature:`OrientationSweep.plot`

After a project extension, ``reused_pairs`` lists the requested pairs recovered
without matching. The summary includes them in the complete count.

Each row gives the requested ``pair``, ``status``, ``n_admitted``,
``n_retained`` and any ``error``. A completed search is ``empty`` if it
admitted zero matches, ``truncated`` if the retention cap discarded any,
and ``complete`` otherwise. An unresolved cut is ``ambiguous``, an unfinished
enumeration is ``incomplete`` and other reported errors are ``failed``.
Counts are unknown (``None``) for these three cases. If stacking classification
exhausts its search bound, only pairs using that cut fail. Direct surface
generation still raises the classification error.

Pass one ``(miller_a, miller_b)`` tuple, a nonempty ordered list of pairs, or ``None`` for the full sweep to ``candidates()``, ``pareto()`` or ``plot()``. Use ``[pair]`` or ``list(pairs)`` for a subset shared with ``study.compare()``. Each pair retains its search order. Missing and duplicate pairs raise ``KeyError`` and ``ValueError`` respectively.

Use ``candidates()`` to :ref:`filter the population before ranking <orientation-comparison>`. The plot preserves each retained occurrence and its search-local ``is_pareto`` flag. The line and ``pooled_pareto`` show the collection front for atom count and dimensionless ``d_cell``. All nondominated ties survive the 12-decimal comparison.

For truncated or unresolved pairs, the plot indicates partial coverage. Both ``candidates()`` and ``pareto()`` raise ``calm.UnsupportedOperationError`` (a ``ValueError``), identifying the first affected pair and, for truncation, the required cap across the selection. Inspect ``sweep.to_rows()`` for all diagnostics or select only complete pairs.

A fully searched empty scope returns an empty front. Plotting requires
at least one retained occurrence. An empty plot request raises
``ValueError`` for a completed search or ``calm.UnsupportedOperationError``
for a partial population.

The read-only ``searches`` mapping includes completed searches, even when
empty or truncated. For an open project, save a search with
``project.save(sweep.searches[first], name="pair1")`` using the
:ref:`example pair <orientation-comparison>`. Reopen it with
``project.load("pair1")`` or query ``project.candidates(search="pair1")``.
The sweep, its pair ordering and its failure records are in memory only.

.. _sec-results-interfacesearchresult:

InterfaceSearchResult
---------------------

Import: ``calm.InterfaceSearchResult``. Immutable result of one completed standalone interface search.

**Key attributes:** ``scientific_id``, ``candidates``, ``complete``, ``truncated``, ``n_admitted``, ``n_retained``, ``best``, ``pareto``

**Public operations**

* :calm-signature:`InterfaceSearchResult.by_occurrence_id`
* :calm-signature:`InterfaceSearchResult.top`
* :calm-signature:`InterfaceSearchResult.where`
* :calm-signature:`InterfaceSearchResult.to_rows`
* :calm-signature:`InterfaceSearchResult.write_table`
* :calm-signature:`InterfaceSearchResult.enumeration_summary` checks the saved counts from admitted descriptions through exact pairs, saturated pairs, common bases and final pair classes.
* :calm-signature:`InterfaceSearchResult.require_complete`
* :calm-signature:`InterfaceSearchResult.require_best`
* :calm-signature:`InterfaceSearchResult.plot`

Compare ``requested_settings.max_candidates`` with ``settings.max_candidates``
for the requested and effective limits. Passing ``None`` retains the default cap
of 25. Use an explicit larger bound when the full population is needed.

``n_admitted`` counts distinct matches within the bounds. ``n_retained`` counts the ranked matches returned. A retention cap can set ``truncated`` while ``complete`` remains true. ``best`` is ``None`` if nothing was retained. ``pareto`` returns retained members of the full admitted front.

.. _sec-results-interfacecandidate:

InterfaceCandidate
------------------

Import: ``calm.InterfaceCandidate``. Immutable scientific view of one exact coupled correspondence.

**Key attributes:** ``scientific_id``, ``occurrence_id``, ``origin``, ``n_atoms``, ``n_atoms_estimate``, ``buildable``

Use ``candidate.n_atoms`` for the :ref:`exact count <sec-supercells-counting-atoms>`.
For a search or candidate collection, ``where(n_atoms=(None, 224))``
includes 224 atoms and ``top(2, by="n_atoms")`` selects the two smallest.
The alias ``n_atoms_estimate`` remains the key in dictionaries, default
tables, CSV files and plot rows. Use one spelling per filter. For a project inventory,
use ``project.candidates(occurrences=True).where("n_atoms", "<=", 224)``.

**Public operations**

* :calm-signature:`InterfaceCandidate.build`
* :calm-signature:`InterfaceCandidate.plot`

``build`` returns an unrelaxed periodic ``Interface`` for this exact ``occurrence_id``. Supply :ref:`BuildSettings <sec-search-api-buildsettings>` or individual controls. Mixing them raises ``TypeError``. An unbuildable candidate raises ``calm.UnsupportedOperationError``.

.. _sec-results-candidatecollection:

CandidateCollection
-------------------

Import: ``calm.CandidateCollection``. Small ordered finite candidate sequence for initial matching results.

**Public operations**

* :calm-signature:`CandidateCollection.where`
* :calm-signature:`CandidateCollection.one`
* :calm-signature:`CandidateCollection.top`
* :calm-signature:`CandidateCollection.pareto`
* :calm-signature:`CandidateCollection.to_rows`
* :calm-signature:`CandidateCollection.write_table`
* :calm-signature:`CandidateCollection.plot`

Use ``one(supercell_a=..., supercell_b=...)`` for exact signed integer maps.
A missing match raises ``LookupError``. Multiple occurrences raise
``calm.AmbiguousSelectionError``. Recover a retained match by its occurrence ID
with ``search.by_occurrence_id(occurrence_id)``.

With ``include_ties=True``, ``top`` includes all occurrences at the cutoff.
For ``d_cell`` CALM uses Pareto precision. Other metrics use equality,
and ``score`` follows saved rank.

``pareto(scope="search")`` keeps members of the original admitted front and requires evidence from one search. ``scope="collection"`` recomputes dominance on just the supplied matches. A filter on ``max_principal_strain`` here applies only to the current collection. An invalid scope or missing search evidence for a nonempty search-scope selection raises ``ValueError``.

.. _sec-results-interface:

Interface
---------

Import: ``calm.Interface``. Immutable atomistic interface state from one exact candidate recipe.

**Key attributes:** ``scientific_id``, ``stage``, ``history``, ``candidate``, ``area_A2``

**Public operations**

* :calm-signature:`Interface.to_ase`
* :calm-signature:`Interface.characterize`
* :calm-signature:`Interface.plot`

``to_ase()`` returns an ASE ``Atoms`` copy with cell vectors as rows. ``area_A2`` measures one contact. ``gap`` and ``periodic_gap`` are initial normal separations in Å. Inspect the coordinates for relaxed distances.

.. _sec-results-strainpartitionscan:

StrainPartitionScan
-------------------

Import: ``calm.StrainPartitionScan``. Store ordered standalone strain-partition samples, including sampled states, failures, effective settings, and deterministic best-state selection.

**Key attributes:** ``source_interface``, ``settings``, ``points``, ``best_point``, ``best_interface``, ``calculator``, ``status``, ``convention``, ``objective``, ``samples``

**Public operations**

* :calm-signature:`StrainPartitionScan.to_rows` includes failed samples, objective units and selection.
* :calm-signature:`StrainPartitionScan.require_source`
* :calm-signature:`StrainPartitionScan.require_best_interface`
* :calm-signature:`StrainPartitionScan.plot`

.. _sec-results-registrysearchresult:

RegistrySearchResult
--------------------

Import: ``calm.RegistrySearchResult``. Store standalone registry-search samples, objective evidence, effective seed, and selected interface.

**Key attributes:** ``source_interface``, ``settings``, ``requested_seed``, ``effective_seed``, ``seed_base_policy``, ``declaration_id``, ``operation_id``, ``calculator``, ``samples``, ``best_point``, ``best_interface``, ``best_translation``, ``status``, ``n_accepted``, ``trace``, ``score_trace``, ``proposal_trace``, ``objective``, ``objective_units``, ``protocol``

**Public operations**

* :calm-signature:`RegistrySearchResult.to_rows`
* :calm-signature:`RegistrySearchResult.write_table`
* :calm-signature:`RegistrySearchResult.require_source`
* :calm-signature:`RegistrySearchResult.require_best_interface`
* :calm-signature:`RegistrySearchResult.plot`

.. _sec-results-relaxationresult:

RelaxationResult
----------------

Import: ``calm.RelaxationResult``. Store terminal or converged interface geometry with optimizer evidence.

**Key attributes:** ``input_interface``, ``interface``, ``terminal_interface``, ``converged``, ``settings``, ``calculator_evidence``, ``n_steps``, ``max_force_eV_per_A``, ``optimizer_residual_eV_per_A``, ``optimizer_reported_converged``, ``termination_reason``, ``constraints``, ``status``, ``optimizer_protocol``, ``retained``

**Public operations**

* :calm-signature:`RelaxationResult.require_source`
* :calm-signature:`RelaxationResult.require_converged`
* :calm-signature:`RelaxationResult.plot`

.. _sec-results-energyresult:

EnergyResult
------------

Import: ``calm.EnergyResult``. Associate a raw total potential energy with one exact interface state.

**Key attributes:** ``interface``, ``total_energy_eV``, ``settings``, ``calculator_evidence``, ``status``, ``retained``

**Public operations**

* :calm-signature:`EnergyResult.require_source`
* :calm-signature:`EnergyResult.plot`

.. _sec-results-strainedbulkreference:

StrainedBulkReference
---------------------

Import: ``calm.StrainedBulkReference``. A calculated or manually declared strained-bulk reference with exact deformation and formula-unit evidence.

**Key attributes:** ``side``, ``total_energy_eV``, ``energy_eV_per_formula_unit``, ``n_formula_units``, ``reference_formula_units``, ``reduced_composition``, ``deformation_gradient_conventional``, ``deformation_evidence``, ``structure_fingerprint``, ``calculator_evidence``, ``atoms``

``total_energy_eV`` is the energy of the reference cell in ``atoms``. It equals ``reference_formula_units * energy_eV_per_formula_unit``. The contribution subtracted for the target slab is ``n_formula_units * energy_eV_per_formula_unit``. The two-contact normalization applies to the resulting excess. A saved manual record that substitutes the slab contribution for the reference-cell total fails validation. Recreate it from the original typed declaration under a fresh name. Loading never rewrites the stored evidence.

.. _sec-results-surfacereference:

SurfaceReference
----------------

Import: ``calm.SurfaceReference``. Store an isolated surface-reference slab, total energy, effective vacuum cell, and optional relaxation evidence.

**Key attributes:** ``side``, ``total_energy_eV``, ``structure_fingerprint``, ``calculator_evidence``, ``vacuum_padding_A``, ``cell_height_A``, ``relaxation_settings``, ``convergence_evidence``, ``atoms``

.. _sec-results-referenceenergyset:

ReferenceEnergySet
------------------

Import: ``calm.ReferenceEnergySet``. Bind calculated bulk or isolated-surface references to one exact interface and convention.

**Key attributes:** ``interface``, ``target_interface_id``, ``convention``, ``references``, ``calculator_evidence``, ``compatibility``, ``origin``, ``status``, ``reference_a``, ``reference_b``

* :calm-signature:`ReferenceEnergySet.require_source`

For calculated references, ``require_source`` returns the set if the joined
relaxation, occurrence, convention, calculator and requested controls agree.
A mismatch raises ``ValueError``. For :doc:`adhesion`, specify the surface
relaxation settings and vacuum per side (default 10 Å). Omit both for
strained bulk. This check neither runs nor verifies the provider.

.. _sec-results-interfacialenergyresult:

InterfacialEnergyResult
-----------------------

Import: ``calm.InterfacialEnergyResult``. Report convention-bound interface excess, normalization, and units.

**Key attributes:** ``energy``, ``references``, ``convention``, ``quantity``, ``numerator_eV``, ``normalization_area_A2``, ``n_interfaces``, ``denominator_A2``, ``value_eV_per_A2``, ``value_J_per_m2``, ``components``

**Public operations**

* :calm-signature:`InterfacialEnergyResult.plot`
