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

.. _sec-methods-project-calculate:

calculate
~~~~~~~~~

Run an energy evaluation or relaxation with optional verified reuse.

.. calm-signature:: project.calculate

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
