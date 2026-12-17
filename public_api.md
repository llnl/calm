# CALM public API

Use `import calm` for standalone science and optional snapshot management.
`calm.types` supplies stable supporting annotations and evidence types, not a
second workflow API. Read and write external atomistic structures with ASE.
Call [`characterize()`](docs/use/materials.md#characterize-a-material-or-slab)
on a material, surface, surface collection or interface for structural descriptors.
Choose [optimization retention](docs/use/projects.md#choose-how-much-optimization-detail-to-keep)
before execution. Read available final properties and history from `result.retained`.
Use [`calm.export()`](docs/use/projects.md#export-files) for a structure,
an ordered batch, a figure or a CSV table.
[Check reproducibility](docs/use/projects.md#check-reproducibility) with
`project.export_manifest()` and `calm.verify_manifest()`.

[Plot scientific observations](docs/use/searches.md#plot-scientific-observations)
with `calm.plot()` or the object's `plot()` method.

Use [independent jobs](docs/use/projects.md#run-independent-jobs) to
divide a list of calculations with `calm.prepare_batch()` and execute
each part with `calm.run_job()`. Inspect `calm.batch_status()`, import
verified attempts with `project.collect_batch()` and select retries with
`calm.restart_batch()`.

Create a geometry-only project with `calm.open_project(path)` or bind one
potential at creation with `calm.open_project(path, potential=potential)`.
Reopening by path preserves the original scope in `project.potential`.
For [individual calculations](docs/use/projects.md#reuse-a-verified-calculation),
`project.calculate()` uses that potential and supports opt-in reuse.
Start with `project.summary()` and a paged inventory such as `project.searches()`.
Use [scientific queries](docs/use/projects.md#query-a-study) to filter, group,
sort and limit rows. Choose a search or an explicit aggregate for ranks.
Save an inventory with `project.save(query, name="low-strain")` and use
`project.load("low-strain")` for a fresh view of the current project.
Keep the exact matches with `project.create_selection("shortlist", query)`.
For [dynamic selections](docs/use/projects.md#save-a-fixed-or-dynamic-selection),
pass `dynamic=True` and use `selection.refresh(name="shortlist-2")` to
save a new evaluation while retaining the original membership.
Inspect space and dependencies with [a cleanup preview](docs/use/projects.md#review-and-reclaim-project-space).
Applying the preview permanently retires the requested names.
A `calm.Project` supports immutable names, save/load, lineage, history,
campaigns and datasets. It rejects incompatible legacy project directories
without migrating them.
Use `calm.open_project(path, read_only=True)` to inspect an existing project
without allowing writes. Opening a handle never starts recording.
Calculators, project persistence, and table conversion are only needed for
workflows that request them. The [API reference](docs/reference/public-api.md)
provides signatures and result attributes.

## Canonical imports

<!-- public-api-table:begin -->
| Import path | Kind | Group | Purpose |
| --- | --- | --- | --- |
| calm.__version__ | constant | metadata | Installed CALM version. |
| calm.Project | class | project | Project operations for immutable supported scientific snapshots. |
| calm.open_project | function | project | Open an optional directory-backed snapshot project. |
| calm.Material | class | inputs | Immutable validated snapshot of one periodic bulk-material state. |
| calm.Potential | class | inputs | Typed calculator or machine-learned interatomic-potential input. |
| calm.BulkOptimizationSettings | class | inputs | Control calculator-backed bulk relaxation and cell optimization. |
| calm.BulkOptimizationResult | class | results | Report bulk optimization outcome, terminal geometry, and stopping evidence. |
| calm.optimize_bulk | function | science | Optimize a periodic bulk with an ASE calculator or Potential. |
| calm.Surface | class | results | A realized, detached finite slab derived from one bulk ``Material``. |
| calm.SurfaceCollection | class | results | Small immutable ordered result sequence from surface generation. |
| calm.generate_surfaces | function | science | Generate every baseline decorated termination as standalone surfaces. |
| calm.search_interfaces | function | science | Search two ordered Surface snapshots using CALM's coupled-v2 kernel. |
| calm.InterfaceSearchResult | class | results | Immutable result of one completed standalone interface search. |
| calm.InterfaceCandidate | class | results | Immutable scientific view of one exact coupled correspondence. |
| calm.CandidateCollection | class | results | Small ordered finite candidate sequence for initial matching results. |
| calm.Interface | class | results | Immutable atomistic interface state from one exact candidate recipe. |
| calm.SearchSettings | class | inputs | Control deterministic interface-superlattice search and admissibility. |
| calm.StrainPartitionSettings | class | inputs | Control authoritative strain-partition scanning and objective selection. |
| calm.StrainPartitionScan | class | results | Store ordered standalone strain-partition samples, including sampled states, failures, effective settings, and deterministic best-state selection. |
| calm.scan_strain_partition | function | science | Evaluate raw density or explicit two-contact strained-bulk excess across geodesic strain partitions of one interface. |
| calm.BuildSettings | class | inputs | Control periodic bicrystal construction with two normal contact gaps. |
| calm.RegistrySettings | class | inputs | Control deterministic in-plane registry refinement. |
| calm.RegistrySearchResult | class | results | Store standalone registry-search samples, objective evidence, effective seed, and selected interface. |
| calm.search_registry | function | science | Search the periodic fractional registry of one interface. |
| calm.RelaxationResult | class | results | Store terminal or converged interface geometry with optimizer evidence. |
| calm.relax_interface | function | science | Relax an interface with fixed-cell or supported in-plane cell controls. |
| calm.EnergyResult | class | results | Associate a raw total potential energy with one exact interface state. |
| calm.evaluate_energy | function | science | Evaluate raw total potential energy for one exact interface snapshot. |
| calm.StrainedBulkReference | class | results | A calculated or manually declared strained-bulk reference with exact deformation and formula-unit evidence. |
| calm.SurfaceReference | class | results | Store an isolated surface-reference slab, total energy, effective vacuum cell, and optional relaxation evidence. |
| calm.ReferenceEnergySet | class | results | Bind calculated bulk or isolated-surface references to one exact interface and convention. |
| calm.ManualReferenceEvidence | class | inputs | Provide typed target, actual reference structures, calculator identity, deformation, composition, and applicable convergence evidence for declared manual energies. |
| calm.evaluate_reference_energies | function | science | Calculate strained-bulk or isolated-surface references required by a supported formula for one exact interface. |
| calm.manual_reference_energies | function | science | Bind explicit manual reference energies to compatible typed calculated geometry and convergence evidence. |
| calm.InterfacialEnergyResult | class | results | Report convention-bound interface excess, normalization, and units. |
| calm.derive_interfacial_energy | function | science | Validate compatible calculated references and derive the selected interfacial energy quantity. |
| calm.RelaxSettings | class | inputs | Control authoritative structural relaxation and convergence. |
| calm.EnergySettings | class | inputs | Control authoritative raw total-energy evaluation. |
| calm.EnergyConvention | class | inputs | Declare the formula and normalization for a derived interfacial quantity. |
| calm.ReferenceEnergySettings | class | inputs | Supply explicit thermodynamic reference energies with named units. |
| calm.DatasetFeature | class | inputs | Declare one named machine-learning feature from a joined dataset row. |
| calm.DatasetTarget | class | inputs | Declare one named supervised-learning target from a joined dataset row. |
| calm.DatasetSplitSettings | class | inputs | Configure deterministic group-preserving train/validation/test assignment. |
| calm.DatasetSettings | class | inputs | Configure authoritative dataset schema, validation, splitting, and export behavior. |
| calm.Dataset | class | results | An immutable, ordered dataset with no live project or calculator binding. |
| calm.CampaignCase | class | inputs | Declare one ordered surface pair, inputs, and overrides. |
| calm.CampaignSettings | class | inputs | Declare ordered campaign stages and their settings. |
| calm.CampaignBuildSelection | class | inputs | Declare how candidate occurrences are selected for construction. |
| calm.Campaign | class | results | Immutable campaign declaration with execution and report access. |
| calm.CampaignReport | class | results | Detached report for one campaign attempt. |
| calm.CampaignComparison | class | results | Detached comparison of campaign case summaries. |
| calm.CampaignComparisonGroup | class | results | One group of campaign comparisons. |
| calm.AmbiguousSelectionError | class | errors | Raised when the requested surface selectors match multiple slabs. |
| calm.IncompleteSearchError | class | errors | A finite matching domain could not be fully enumerated under the limits. |
| calm.CalculationError | class | errors | Raised when a constructed calculator fails during scientific execution. |
| calm.IncompatibleReferenceError | class | errors | Reference evidence does not match the target or convention. |
| calm.UnsupportedOperationError | class | errors | The operation does not support the requested scientific state or capability. |
| calm.ProjectPersistenceError | class | errors | Report that a directory-backed project cannot be opened or persisted safely. |
| calm.UnsupportedReferenceWorkflowError | class | errors | Report a thermodynamic reference workflow that CALM does not implement. |
| calm.tutorial_structure | function | utilities | Load one package-owned structure used by the public tutorials. |
| calm.export | function | utilities | Write structures, figures and CSV tables with optional metadata and project tracking. |
| calm.verify_manifest | function | utilities | Check a manifest against local software, calculator settings and file checksums. |
| calm.prepare_batch | function | utilities | Freeze scientific inputs and settings for independent jobs. |
| calm.run_job | function | utilities | Run one job with incremental checkpoints and no project connection. |
| calm.batch_status | function | utilities | Inspect verified job outcomes and incomplete checkpoints. |
| calm.restart_batch | function | utilities | Prepare a new plan for missing, interrupted or explicitly selected work. |
| calm.plot | function | science | Plot existing scientific observations and inspect the underlying data. |
| calm.DatasetIdentityConflictError | class | errors | Reject conflicting dataset declarations. |
| calm.CampaignIdentityConflictError | class | errors | Reject conflicting campaign declarations. |
<!-- public-api-table:end -->

## Supporting types

<!-- supporting-type-table:begin -->
| Import path | Kind | Purpose |
| --- | --- | --- |
| calm.types.LearningSample | class | Select exact relaxation and energy evidence, without running calculations. |
| calm.types.ValidationReport | class | Detached dataset validation and realized partition counts. |
| calm.types.ManualReferenceEvidence | class | Typed structure, state, and calculation evidence for manual values. |
| calm.types.CampaignBuildSelection | class | Declare how candidate occurrences are selected for construction. |
| calm.types.CampaignReport | class | Detached report for one campaign attempt. |
| calm.types.CampaignComparison | class | Detached comparison of campaign case summaries. |
| calm.types.CampaignComparisonGroup | class | One group of campaign comparisons. |
| calm.types.LineageSummary | class | Detached summary of the actual stored dependency nodes and edges. |
| calm.types.CampaignCaseResult | class | Detached result for one case. |
| calm.types.CampaignStageOutcome | class | Typed outcome and evidence for one campaign stage. |
| calm.types.StrainSample | class | One sampled interface and its raw-energy or reference-derived objective. |
| calm.types.RegistryProposal | class | Standalone registry trace entry for the exact evaluated translation. |
| calm.types.ReferenceCapability | class | Typed support contract for one thermodynamic reference formula. |
| calm.types.SurfaceGenerationEvidence | alias | Mapping annotation for evidence provided by the owning scientific object. |
| calm.types.CorrespondenceEvidence | alias | Mapping annotation for evidence provided by the owning scientific object. |
| calm.types.SearchOrigin | alias | Mapping annotation for evidence provided by the owning scientific object. |
| calm.types.SearchAudit | alias | Mapping annotation for evidence provided by the owning scientific object. |
| calm.types.SelectionEvidence | alias | Mapping annotation for evidence provided by the owning scientific object. |
| calm.types.StrainState | alias | Mapping annotation for evidence provided by the owning scientific object. |
| calm.types.CalculatorEvidence | alias | Mapping annotation for evidence provided by the owning scientific object. |
| calm.types.OperationEvidence | alias | Mapping annotation for evidence provided by the owning scientific object. |
| calm.types.ScientificObject | alias | Closed union of supported scientific snapshots. |
| calm.types.ReferenceSideEvidence | alias | Ordered bulk or surface reference evidence. |
<!-- supporting-type-table:end -->

## Project operations

<!-- project-method-table:begin -->
| Method | Group | Purpose |
| --- | --- | --- |
| Project.save | project | Bind an immutable name to a scientific snapshot or a query definition. |
| Project.load | project | Reopen a query or selection by name, or load a scientific snapshot by name or exact entry. |
| Project.names | project | List saved names in sorted order. |
| Project.summary | queries_and_provenance | Count scientific identities, occurrences, queries, selection snapshots and recorded outcomes. |
| Project.materials | queries_and_provenance | Browse source and optimized materials by formula and state. |
| Project.surfaces | queries_and_provenance | Find surfaces by material, Miller indices and termination labels. |
| Project.searches | queries_and_provenance | Inspect ordered surface pairs and search population sizes. |
| Project.candidates | queries_and_provenance | Inspect unique candidates or exact occurrences in search order. |
| Project.structures | queries_and_provenance | Find built and relaxed interfaces by surface and stage. |
| Project.results | queries_and_provenance | Browse saved calculation results and available status. |
| Project.datasets | queries_and_provenance | Inspect dataset declarations and member counts. |
| Project.campaigns | queries_and_provenance | Find campaign names and case counts for study navigation. |
| Project.create_selection | queries_and_provenance | Save ordered inventory rows as a fixed or dynamic selection. |
| Project.preview_cleanup | project | Inspect storage, protected references and potential savings before cleanup. |
| Project.apply_cleanup | project | Confirm a cleanup preview, retire its names and compact the database. |
| Project.export_manifest | project | Write reproducibility evidence for a selected result or a full project. |
| Project.collect_batch | project | Validate and collect immutable job attempts and scientific results. |
| Project.calculate | project | Run an energy evaluation or relaxation with optional verified reuse. |
| Project.create_dataset | datasets | Save ordered results or a selection of compatible dataset sources. |
| Project.lineage | queries_and_provenance | Trace scientific dependencies and downstream consumers. |
| Project.history | queries_and_provenance | Inspect recorded attempts, settings and outcomes. |
| Project.create_campaign | campaigns | Save an immutable managed campaign declaration. |
| Project.close | project | Close project storage without invalidating detached results. |
<!-- project-method-table:end -->

## Returned workflow objects

<!-- workflow-object-table:begin -->
| Object | Implementation owner | Role |
| --- | --- | --- |
| BulkOptimizationResult | calm.bulk.optimization.BulkOptimizationResult | Report bulk optimization outcome, terminal geometry, and stopping evidence. |
| Surface | calm.slab.surface.Surface | A realized, detached finite slab derived from one bulk ``Material``. |
| SurfaceCollection | calm.slab.surface.SurfaceCollection | Small immutable ordered result sequence from surface generation. |
| InterfaceSearchResult | calm.interface.results.InterfaceSearchResult | Immutable result of one completed standalone interface search. |
| InterfaceCandidate | calm.interface.model.InterfaceCandidate | Immutable scientific view of one exact coupled correspondence. |
| CandidateCollection | calm.interface.model.CandidateCollection | Small ordered finite candidate sequence for initial matching results. |
| Interface | calm.interface.model.Interface | Immutable atomistic interface state from one exact candidate recipe. |
| StrainPartitionScan | calm.interface.refinement.scan.StrainPartitionScan | Store ordered standalone strain-partition samples, including sampled states, failures, effective settings, and deterministic best-state selection. |
| RegistrySearchResult | calm.interface.refinement.registry_search.RegistrySearchResult | Store standalone registry-search samples, objective evidence, effective seed, and selected interface. |
| RelaxationResult | calm.interface.refinement.relaxation.RelaxationResult | Store terminal or converged interface geometry with optimizer evidence. |
| EnergyResult | calm.interface.refinement.relaxation.EnergyResult | Associate a raw total potential energy with one exact interface state. |
| StrainedBulkReference | calm.interface.energy.standalone.StrainedBulkReference | A calculated or manually declared strained-bulk reference with exact deformation and formula-unit evidence. |
| SurfaceReference | calm.interface.energy.standalone.SurfaceReference | Store an isolated surface-reference slab, total energy, effective vacuum cell, and optional relaxation evidence. |
| ReferenceEnergySet | calm.interface.energy.standalone.ReferenceEnergySet | Bind calculated bulk or isolated-surface references to one exact interface and convention. |
| InterfacialEnergyResult | calm.interface.energy.standalone.InterfacialEnergyResult | Report convention-bound interface excess, normalization, and units. |
| Dataset | calm.project.snapshot_dataset.Dataset | An immutable, ordered dataset with no live project or calculator binding. |
| Campaign | calm.project.campaign_declarations.Campaign | Immutable campaign declaration with execution and report access. |
| CampaignReport | calm.project.campaign_declarations.CampaignReport | Detached report for one campaign attempt. |
| CampaignComparison | calm.project.campaign_declarations.CampaignComparison | Detached comparison of campaign case summaries. |
| CampaignComparisonGroup | calm.project.campaign_declarations.CampaignComparisonGroup | One group of campaign comparisons. |
<!-- workflow-object-table:end -->

Implementation modules are internal. `CampaignDeclarationCase` and
`CampaignDeclarationSettings` have been replaced by `CampaignCase` and
`CampaignSettings`, respectively.
