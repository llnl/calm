Python API
==========

Import public classes and functions from ``calm``. The supporting annotations listed under ``calm.types`` describe recorded evidence and result fields. A snapshot project is optional. For a first calculation, use the :doc:`getting-started`. See :ref:`functions by task <sec-api-find-the-operation-you-need>` for a list of operations and returned objects.

.. _sec-api-build-a-structure-without-a-project:

Build a structure without a project
-----------------------------------

:ref:`Recover the crystal directions <sec-derivation-recover-crystal-directions>` using the :ref:`surface <sec-results-surface>` transforms and :ref:`candidate <sec-results-interfacecandidate>` rotations for the chosen :ref:`interface <sec-results-interface>`.

.. code-block:: python

   import calm

   lif = calm.Material.from_ase(calm.tutorial_structure("lif"))
   li2o = calm.Material.from_ase(calm.tutorial_structure("li2o"))
   surface_a = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4).one(
       termination_top="LiF", termination_shift=0,
   )
   surface_b = calm.generate_surfaces(li2o, miller=(1, 0, 0), layers=4).one(
       termination_bottom="O", termination_shift=1,
   )
   search = calm.search_interfaces(surface_a, surface_b)
   candidate = search.best
   if candidate is None:
       raise RuntimeError(search.summary())
   interface = candidate.build(alpha=0.5, gap=1.5)
   atoms = interface.to_ase()

The result is an unrelaxed, periodic ASE structure. With these inputs and default search settings it has 88 atoms. ``search.best`` selects by geometric ranking, not by energy. If a computational limit stops the enumeration early, CALM raises ``calm.IncompleteSearchError``. A completed search can still return no retained candidate.

To :ref:`follow a long calculation <sec-selection-follow-a-calculation>`, use ``calm.set_verbosity("progress")`` in a script or ``with calm.verbosity("progress"):`` around a single operation.

The reference lists :ref:`settings and their defaults <sec-search-api-searchsettings>`. For a call that accepts ``settings`` and ``**controls``, pass either a settings object or its fields as keywords. Mixing them raises ``TypeError``. For example, ``max_atoms=200`` and ``settings=calm.SearchSettings(max_atoms=200)`` set the same search limit.

* :doc:`inputs`
* :doc:`search-api`
* :doc:`energy-api`
* :doc:`evidence`
* :doc:`methods`
* :doc:`Optional project operations <project-api>`
* :doc:`Returned scientific objects <results>`
* :doc:`Exceptions and utilities <exceptions>`

Use :doc:`workflow guidance <materials>` for executable sequences and :doc:`scientific interpretation <strain>` for model assumptions. Package implementation paths are not supported user import APIs.

.. _sec-api-find-the-operation-you-need:

Find the operation you need
---------------------------

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Task
     - Public entry point
     - What to inspect
   * - Import and inspect a bulk structure
     - :ref:`calm.Material.from_ase <sec-inputs-material>`
     - :doc:`Material guide <materials>` for cell conventions, optimizations and detached ASE copies
   * - Choose an orientation, thickness or cut
     - :ref:`calm.preview_thickness <sec-inputs-preview-thickness>` and :ref:`calm.generate_surfaces <sec-inputs-generate-surfaces>`
     - :ref:`SurfaceCollection.one <sec-results-surfacecollection>` for explicit termination selection; :ref:`molecular-cut diagnostics <sec-molecular-a-carbonate-cut-in-python>` for declared bonds
   * - Compare lattice matches
     - :ref:`calm.search_interfaces <sec-search-api-search-interfaces>` and :ref:`calm.SearchSettings <sec-search-api-searchsettings>`
     - :ref:`InterfaceSearchResult <sec-results-interfacesearchresult>` for counts, candidates, and the retained Pareto front
   * - Compare ordered Miller pairs
     - :ref:`calm.search_orientations <sec-search-api-search-orientations>`
     - :ref:`OrientationSweep <sec-results-orientationsweep>` for pair status and pooled Pareto plots
   * - Build a match or vary the registry
     - :ref:`InterfaceCandidate.build <sec-results-interfacecandidate>`, :ref:`calm.BuildSettings <sec-search-api-buildsettings>`, :ref:`calm.scan_strain_partition <sec-search-api-scan-strain-partition>` and :ref:`calm.search_registry <sec-search-api-search-registry>`
     - :doc:`Build and refine <building>` for partition, translation and the two contact gaps
   * - Relax atoms or evaluate energy
     - :ref:`calm.relax_interface <sec-energy-api-relax-interface>` and :ref:`calm.evaluate_energy <sec-energy-api-evaluate-energy>`
     - :ref:`RelaxationResult <sec-results-relaxationresult>` for convergence and :ref:`EnergyResult <sec-results-energyresult>` for raw calculator output
   * - Compute an excess energy or work of adhesion
     - :ref:`calm.evaluate_reference_energies <sec-energy-api-evaluate-reference-energies>` and :ref:`calm.derive_interfacial_energy <sec-energy-api-derive-interfacial-energy>`
     - :ref:`Energy theory <sec-energies-choose-a-reference-state>` for compatible reference states, signs, and normalization
   * - Export files or save scientific lineage
     - :ref:`calm.export <sec-exceptions-export>` and :ref:`calm.open_project <sec-project-api-open-project>`
     - :doc:`exports` and :doc:`projects`

Symbol index
------------

* :ref:`__version__ <sec-exceptions---version-->`
* :ref:`AmbiguousSelectionError <sec-exceptions-ambiguousselectionerror>`
* :ref:`BuildSettings <sec-search-api-buildsettings>`
* :ref:`BulkOptimizationResult <sec-results-bulkoptimizationresult>`
* :ref:`BulkOptimizationSettings <sec-inputs-bulkoptimizationsettings>`
* :ref:`CalculationError <sec-exceptions-calculationerror>`
* :ref:`calm.types.CalculatorEvidence <sec-evidence-types-calculatorevidence>`
* :ref:`CandidateCollection <sec-results-candidatecollection>`
* :ref:`calm.types.CorrespondenceEvidence <sec-evidence-types-correspondenceevidence>`
* :ref:`derive_interfacial_energy <sec-energy-api-derive-interfacial-energy>`
* :ref:`EnergyConvention <sec-energy-api-energyconvention>`
* :ref:`EnergyResult <sec-results-energyresult>`
* :ref:`EnergySettings <sec-energy-api-energysettings>`
* :ref:`evaluate_energy <sec-energy-api-evaluate-energy>`
* :ref:`evaluate_reference_energies <sec-energy-api-evaluate-reference-energies>`
* :ref:`export <sec-exceptions-export>`
* :ref:`generate_surfaces <sec-inputs-generate-surfaces>`
* :ref:`IncompatibleReferenceError <sec-exceptions-incompatiblereferenceerror>`
* :ref:`IncompleteSearchError <sec-exceptions-incompletesearcherror>`
* :ref:`Interface <sec-results-interface>`
* :ref:`InterfaceCandidate <sec-results-interfacecandidate>`
* :ref:`InterfaceSearchResult <sec-results-interfacesearchresult>`
* :ref:`InterfacialEnergyResult <sec-results-interfacialenergyresult>`
* :ref:`calm.types.LineageSummary <sec-evidence-types-lineagesummary>`
* :ref:`manual_reference_energies <sec-energy-api-manual-reference-energies>`
* :ref:`ManualReferenceEvidence <sec-energy-api-manualreferenceevidence>`
* :ref:`Material <sec-inputs-material>`
* :ref:`open_project <sec-project-api-open-project>`
* :ref:`calm.types.OperationEvidence <sec-evidence-types-operationevidence>`
* :ref:`optimize_bulk <sec-inputs-optimize-bulk>`
* :ref:`OrientationSweep <sec-results-orientationsweep>`
* :ref:`plot <sec-energy-api-plot>`
* :ref:`Potential <sec-inputs-potential>`
* :ref:`preview_thickness <sec-inputs-preview-thickness>`
* :ref:`Project <sec-project-api-open-project>`
* :ref:`Project.apply_cleanup <sec-methods-project-apply-cleanup>`
* :ref:`Project.check_reuse <sec-methods-project-check-reuse>`
* :ref:`Project.calculate <sec-methods-project-calculate>`
* :ref:`Project.candidates <sec-methods-project-candidates>`
* :ref:`Project.close <sec-methods-project-close>`
* :ref:`ProviderUnavailableError <sec-exceptions-providerunavailableerror>`
* :ref:`Project.plan_refinement <sec-methods-project-plan-refinement>`
* :ref:`Project.revise_refinement <sec-methods-project-revise-refinement>`
* :ref:`Project.progress <sec-methods-project-progress>`
* :ref:`Project.compare_searches <sec-methods-project-compare-searches>`
* :ref:`Project.create_selection <sec-methods-project-create-selection>`
* :ref:`Project.export_manifest <sec-methods-project-export-manifest>`
* :ref:`Project.history <sec-methods-project-history>`
* :ref:`Project.lineage <sec-methods-project-lineage>`
* :ref:`Project.load <sec-methods-project-load>`
* :ref:`Project.materials <sec-methods-project-materials>`
* :ref:`Project.names <sec-methods-project-names>`
* :ref:`Project.orientations <sec-methods-project-orientations>`
* :ref:`Project.preview_cleanup <sec-methods-project-preview-cleanup>`
* :ref:`Project.record <sec-methods-project-record>`
* :ref:`Project.require <sec-methods-project-require>`
* :ref:`Project.results <sec-methods-project-results>`
* :ref:`Project.save <sec-methods-project-save>`
* :ref:`Project.searches <sec-methods-project-searches>`
* :ref:`Project.structures <sec-methods-project-structures>`
* :ref:`Project.summary <sec-methods-project-summary>`
* :ref:`Project.surfaces <sec-methods-project-surfaces>`
* :ref:`ProjectPersistenceError <sec-exceptions-projectpersistenceerror>`
* :ref:`calm.types.ReferenceCapability <sec-evidence-types-referencecapability>`
* :ref:`ReferenceEnergySet <sec-results-referenceenergyset>`
* :ref:`ReferenceEnergySettings <sec-energy-api-referenceenergysettings>`
* :ref:`calm.types.ReferenceSideEvidence <sec-evidence-types-referencesideevidence>`
* :ref:`calm.types.RegistryProposal <sec-evidence-types-registryproposal>`
* :ref:`RegistrySearchResult <sec-results-registrysearchresult>`
* :ref:`RegistrySettings <sec-search-api-registrysettings>`
* :ref:`relax_interface <sec-energy-api-relax-interface>`
* :ref:`RelaxationResult <sec-results-relaxationresult>`
* :ref:`RelaxSettings <sec-energy-api-relaxsettings>`
* :ref:`scan_strain_partition <sec-search-api-scan-strain-partition>`
* :ref:`calm.types.ScientificObject <sec-evidence-types-scientificobject>`
* :ref:`search_interfaces <sec-search-api-search-interfaces>`
* :ref:`search_orientations <sec-search-api-search-orientations>`
* :ref:`search_registry <sec-search-api-search-registry>`
* :ref:`calm.types.SearchAudit <sec-evidence-types-searchaudit>`
* :ref:`calm.types.SearchOrigin <sec-evidence-types-searchorigin>`
* :ref:`SearchSettings <sec-search-api-searchsettings>`
* :ref:`calm.types.SelectionEvidence <sec-evidence-types-selectionevidence>`
* :ref:`set_verbosity <sec-exceptions-set-verbosity>`
* :ref:`StrainedBulkReference <sec-results-strainedbulkreference>`
* :ref:`StrainPartitionScan <sec-results-strainpartitionscan>`
* :ref:`StrainPartitionSettings <sec-search-api-strainpartitionsettings>`
* :ref:`calm.types.StrainSample <sec-evidence-types-strainsample>`
* :ref:`calm.types.StrainState <sec-evidence-types-strainstate>`
* :ref:`Surface <sec-results-surface>`
* :ref:`SurfaceCollection <sec-results-surfacecollection>`
* :ref:`calm.types.SurfaceGenerationEvidence <sec-evidence-types-surfacegenerationevidence>`
* :ref:`SurfaceReference <sec-results-surfacereference>`
* :ref:`tutorial_structure <sec-exceptions-tutorial-structure>`
* :ref:`UnsupportedOperationError <sec-exceptions-unsupportedoperationerror>`
* :ref:`UnsupportedReferenceWorkflowError <sec-exceptions-unsupportedreferenceworkflowerror>`
* :ref:`WorkflowError <sec-exceptions-workflowerror>`
* :ref:`verbosity <sec-exceptions-verbosity>`
* :ref:`read_export_metadata <sec-exceptions-read-export-metadata>`
* :ref:`verify_export <sec-exceptions-verify-export>`
* :ref:`verify_manifest <sec-exceptions-verify-manifest>`
