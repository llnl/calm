Project methods
===============

* :doc:`Export and reproducibility <exports>` for data and manifests.
* :doc:`Project inspection and cleanup <maintenance>` for reviewing a cleanup preview.

Open a project with :ref:`calm.open_project <sec-project-api-open-project>`. These methods operate on the open project.

.. _sec-methods-exact-signatures:

Method signatures
-----------------

.. _sec-methods-snapshot-persistence-and-lineage_1:

Snapshot persistence and lineage
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

See :doc:`Projects <projects>` for normal workflow sequencing and scientific interpretation.

.. _sec-methods-project-save:

save
~~~~

Bind an immutable name to a scientific snapshot or a query definition.

.. calm-signature:: project.save

.. _sec-methods-project-load:

load
~~~~

Reopen a query or selection by name, or load a scientific snapshot by name or exact entry.

.. calm-signature:: project.load

.. _sec-methods-project-names:

names
~~~~~

List saved names in sorted order.

.. calm-signature:: project.names

.. _sec-methods-project-require:

require
~~~~~~~

.. calm-signature:: project.require

Check names without loading their targets. A missing input raises ``KeyError``
with the missing names and project path.

.. _sec-methods-project-orientations:

orientations
~~~~~~~~~~~~

.. calm-signature:: project.orientations

Start a study with ordered bulk materials, shared settings and either
``layers`` or ``thickness`` in Å. Reopen by name alone once a search has been
saved. The view uses names such as ``cu-ni/100-110``. An empty prefix uses
``100-110``, as in the :doc:`Cu/Ni lessons <cu-ni>`. Reserve these names for
one study. Use ``study.search_name(pair)`` to obtain the exact name.

Pass an ordered list to ``study.extend(pairs)`` or supply both ``millers_a``
and ``millers_b``. Optional ``shifts_a`` and ``shifts_b`` follow
:ref:`search_orientations <sec-search-api-search-orientations>`. CALM checks
the saved materials, preparation, cuts, shifts and bounds before searching
missing pairs. The returned sweep includes reused results. Only fully retained
searches are saved, including empty ones. Inspect ``sweep.to_rows()`` and
correct unresolved pairs before repeating the call. A changed preparation
or retention limit requires a new study prefix.

For existing cuts, pass ``study.extend(surface_pairs=[(a, b), ...])``.
Use ``search_names={pair: name, ...}`` when opening a study with custom
search names. Supply the same mapping on reopen. Each fully retained
pair is saved before the next search begins. Retry the same request
after an interruption to calculate only the missing pairs.

Use ``study.compare(pairs)`` or supply both Miller lists to compare a declared
subset. Include every intended pair so that missing searches are reported.

.. _sec-methods-project-compare-searches:

compare_searches
~~~~~~~~~~~~~~~~

.. calm-signature:: project.compare_searches

Supply search names in order. Repeated names repeat their rows. Each search must be complete and fully retained, with compatible materials, slab sizes and bounds.

The detached comparison exposes ``names`` and ``candidates``. Use
``comparison.where(k_b=(None, 5))`` to restrict the population before ranking.
The returned comparison retains the original search names and ordinals and
recomputes ``pareto()`` over eligible candidates. Filtering the original front
can miss candidates previously dominated by an excluded match.

``is_pareto(chosen)`` raises ``LookupError`` for an absent occurrence.
Both ``to_rows()`` and ``write_table(path)`` preserve ``search``, rank, local
``is_pareto`` and ``pooled_pareto``. Use ``plot(ax=None, style=None)`` to
:doc:`select occurrences <plotting>`. An empty comparison has no points or rows to export.

.. _sec-methods-project-plan-refinement:

plan_refinement
~~~~~~~~~~~~~~~

.. calm-signature:: project.plan_refinement

Preview a fixed sequence of ``(search_name, occurrence_id)`` pairs from
fully retained searches on optimized bulks with the project's calculator.
Supply build, energy density scan, registry and relaxation settings.
Registry controls can be shared or specified per position. Repeated and
dominated occurrences keep their positions. Each label must be distinct.

.. code-block:: python

   plan = project.plan_refinement(
       [("cu-ni/100-110", chosen.occurrence_id)],
       build=calm.BuildSettings(gap=2.4),
       scan=calm.StrainPartitionSettings(
           target_metric="potential_energy_density_eV_per_A2", alphas=(0, 0.5, 1)
       ),
       registry=calm.RegistrySettings(steps=20, seed=7),
       relaxation=calm.RelaxSettings(relax_cell=False),
   )
   print(plan.settings, plan.to_rows())
   project.save(plan, name="approved")

Review the rows before saving. Preview reads saved evidence without
constructing a calculator or building an interface. The scan determines
the starting strain partition, so each row lists the effective registry
seed for each possible alpha. Saving the plan starts no calculations.

.. _sec-methods-project-revise-refinement:

revise_refinement
~~~~~~~~~~~~~~~~~

.. calm-signature:: project.revise_refinement

Inspect the stopping reason before increasing a relaxation budget. Positions
are zero-based. The same occurrence can occupy more than one position.

.. code-block:: python

   row = project.progress("approved")["rows"][0]
   print(row["stages"]["relaxation"]["last_attempt"])
   original = project.load("approved")
   controls = row.get("relaxation", original.settings["relaxation"])
   retry = project.revise_refinement(
       original, positions=[0],
       relaxation=calm.RelaxSettings(**{**controls, "steps": 2 * controls["steps"]}),
   )
   print(retry.to_rows()[0])

After review, approve with ``project.save(retry, name="second-budget")``.
The successor retains its parent, ordered occurrences, builds, scans,
registry settings and seeds. Only revised positions receive new relaxation
and terminal energy names. Use their stage names from ``progress``.
Each new relaxation starts at the selected registry geometry.

.. _sec-methods-project-progress:

progress
~~~~~~~~

.. calm-signature:: project.progress

Pass the plan or its saved name. The dictionary reports ``planned``,
``completed``, ``outstanding`` and one row per position with ``next_stage``.
Without a plan the counts are unknown (``None``). Save checkpoints using
each label (default ``item-0``, ``item-1``, …) followed by ``-built``,
``-strain``, ``-registry``, ``-relaxation`` and ``-terminal-energy``.
CALM checks the inputs, settings, calculator and selected seed before
counting a completed chain. A conflicting checkpoint raises an error.

Each entry in ``row["stages"]`` gives the checkpoint name, content ID, status
and last attempt. The attempt includes its ID, saved name, status and
termination reason when available. A failed call may have no saved result.
Earlier records may lack an association between the attempt and its name.

.. code-block:: python

   view = project.progress("approved", include_results=True)
   for row in view["rows"]:
       if row["next_stage"] is None:
           print(row["position"], row["occurrence_id"], row["relaxation_energy_eV_per_atom"])

The same committed view supplies the counts, exact candidate and saved
stage results. Complete positions report ``(terminal_eV - registry_eV) / n_atoms``
from the measured energies. Negative values indicate a decrease in energy
per atom. Without a plan, only identifiable named chains can be recovered.

.. _sec-methods-project-preview-cleanup:

preview_cleanup
~~~~~~~~~~~~~~~

Inspect storage, protected references and potential savings before cleanup.

.. calm-signature:: project.preview_cleanup

**Returns:** ``CleanupPreview`` — Requested names, protected references, affected counts and estimated bytes by category.

**May raise:** ``KeyError``, ``ProjectPersistenceError``

.. _sec-methods-project-apply-cleanup:

apply_cleanup
~~~~~~~~~~~~~

Confirm a cleanup preview, retire its names and compact the database.

.. calm-signature:: project.apply_cleanup

**Returns:** ``CleanupResult`` — Retired names, database sizes and net bytes reclaimed.

**May raise:** ``ValueError``, ``ProjectPersistenceError``

.. _sec-methods-project-export-manifest:

export_manifest
~~~~~~~~~~~~~~~

Write reproducibility evidence for a selected result or a full project.

.. calm-signature:: project.export_manifest

**Returns:** ``Path`` — Absolute path of the completed manifest.

**May raise:** ``FileExistsError``, ``ValueError``, ``ProjectPersistenceError``

.. _sec-methods-project-record:

record
~~~~~~

.. calm-signature:: project.record

Use ``with project.record():`` around a standalone CALM operation such as
``search_registry`` or ``evaluate_reference_energies``. The writable project
records attempts, inputs, results and software evidence. Bind names separately
with ``project.save()``. Recording does not request calculation reuse.

.. _sec-methods-project-check-reuse:

check_reuse
~~~~~~~~~~~

.. calm-signature:: project.check_reuse

Inspect a named checkpoint without running a calculator or writing history.
The dictionary contains ``decision``, ``reason``, the source attempt content ID
(``source``) and its ``attempt_id`` when known. A missing name reports
``missing``. A compatible execution reports ``verified``. A known mismatch
reports ``incompatible``. Missing implementation evidence reports
``unverifiable``. Historical results remain available through ``load``.

.. _sec-methods-project-calculate:

calculate
~~~~~~~~~

Run a bulk or interface calculation with optional verified reuse.

.. calm-signature:: project.calculate

For ``operation="optimize_bulk"``, pass a material and
``BulkOptimizationSettings``. For an interface use ``evaluate_energy`` (default),
``relax_interface``, ``scan_strain_partition`` with energy density settings,
or ``search_registry``. Use the standalone scan with an explicit convention for gamma.
Only bulk optimization and relaxation support history or trajectory retention.

Supply ``name`` to save the successful result together with its attempt.
An unconverged relaxation keeps the terminal geometry and stopping evidence
under ``name-attempt-1``, then the next unused number. A retry starts from
the supplied geometry with a new optimizer. For a bound name, ``reuse=True``
applies the same checks as ``check_reuse``. A known mismatch blocks reuse.
See :doc:`exports` for review of unverifiable evidence.

.. _sec-methods-project-lineage:

lineage
~~~~~~~

Trace scientific dependencies and downstream consumers.

.. calm-signature:: project.lineage

.. _sec-methods-project-history:

history
~~~~~~~

Inspect recorded attempts, settings and outcomes.

.. calm-signature:: project.history

.. _sec-methods-project-close:

close
~~~~~

Close project storage.

.. calm-signature:: project.close

.. _sec-methods-project-discovery_1:

Project discovery
^^^^^^^^^^^^^^^^^

See :doc:`Projects <projects>` for normal workflow sequencing and scientific interpretation.

.. _sec-methods-project-summary:

summary
~~~~~~~

Count scientific identities, occurrences, queries, selection snapshots and recorded outcomes.

.. calm-signature:: project.summary

.. _sec-methods-project-materials:

materials
~~~~~~~~~

Browse source and optimized materials by formula and state.

.. calm-signature:: project.materials

.. _sec-methods-project-surfaces:

surfaces
~~~~~~~~

Find surfaces by material, Miller indices and termination labels.

.. calm-signature:: project.surfaces

.. _sec-methods-project-searches:

searches
~~~~~~~~

Inspect ordered surface pairs and search population sizes.

.. calm-signature:: project.searches

.. _sec-methods-project-candidates:

candidates
~~~~~~~~~~

Inspect unique candidates or exact occurrences in search order.

.. calm-signature:: project.candidates

.. _sec-methods-project-structures:

structures
~~~~~~~~~~

Find built and relaxed interfaces by surface and stage.

.. calm-signature:: project.structures

.. _sec-methods-project-results:

results
~~~~~~~

Browse saved calculation results and available status.

.. calm-signature:: project.results

.. _sec-methods-project-create-selection:

create_selection
~~~~~~~~~~~~~~~~

Save ordered inventory rows as a fixed or dynamic selection.

.. calm-signature:: project.create_selection

**Returns:** ``Selection`` — The saved membership. Loading it never reruns the query.

**May raise:** ``TypeError``, ``ValueError``, ``ProjectPersistenceError``
