# CALM public API

Use `import calm` for standalone science and optional snapshot management.
`calm.types` supplies stable supporting annotations and evidence types, not a
second workflow API. Read and write external atomistic structures with ASE.
Call [`characterize()`](sphinx-manual/source/materials.rst#characterize-a-material-or-slab)
on a material, surface, surface collection or interface for structural descriptors.
Choose [optimization retention](sphinx-manual/source/projects.rst#choose-how-much-optimization-detail-to-keep)
before execution. Read available final properties and history from `result.retained`.
Use [`calm.export()`](sphinx-manual/source/exports.rst#export-files) for a structure,
an ordered batch, a figure or a CSV table. Check a POSCAR against its source
with `calm.verify_export(path, source=model)`.
[Check reproducibility](sphinx-manual/source/exports.rst#check-reproducibility) with
`project.export_manifest()` and `calm.verify_manifest()`.

[Plot scientific observations](sphinx-manual/source/plotting.rst#plot-scientific-observations)
with `calm.plot()` or the object's `plot()` method.

Create a geometry-only project with `calm.open_project(path)` or bind one
potential at creation with `calm.open_project(path, potential=potential)`.
Reopening by path preserves the original scope in `project.potential`.
For [individual calculations](sphinx-manual/source/exports.rst#reuse-a-verified-calculation),
`project.calculate()` uses that potential and supports opt-in reuse.
Use `create=False` to reopen an existing project for writing. Check prerequisites
with `project.require("pick", "built")`. Extend named orientation searches with
`project.orientations("cu-ni").extend(pairs)` and compare an explicit population
with `project.compare_searches(names)`. See the [Cu/Ni lessons](sphinx-manual/source/cu-ni.rst).
Use `project.plan_refinement()` to review exact occurrences and effective
registry seeds before building. Save the approved plan and call
`project.progress("approved", include_results=True)` for the stage references,
last attempts and measured energies from one committed view. Check reuse
with `project.check_reuse()` before resuming. Use `project.revise_refinement()`
to preview a new relaxation budget for selected positions.
Start with `project.summary()` and a paged inventory such as `project.searches()`.
Use [scientific queries](sphinx-manual/source/queries.rst#query-a-study) to filter, group,
sort and limit rows. Choose a search or an explicit aggregate for ranks.
Save an inventory with `project.save(query, name="low-strain")` and use
`project.load("low-strain")` for a fresh view of the current project.
Keep the exact matches with `project.create_selection("shortlist", query)`.
For [dynamic selections](sphinx-manual/source/queries.rst#save-a-fixed-or-dynamic-selection),
pass `dynamic=True` and use `selection.refresh(name="shortlist-2")` to
save a new evaluation while retaining the original membership.
Inspect space and dependencies with [a cleanup preview](sphinx-manual/source/maintenance.rst#review-and-reclaim-project-space).
Applying the preview permanently retires the requested names.
A `calm.Project` supports immutable names, save/load, lineage, history,
queries and selections. It rejects incompatible legacy project directories
without migrating them.
Use `calm.open_project(path, read_only=True)` to inspect an existing project
without allowing writes. Opening a handle never starts recording.
Calculators, project persistence, and table conversion are only needed for
workflows that request them. The [API reference](sphinx-manual/source/api.rst)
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
| calm.preview_thickness | function | science | Compare finite, exactly closing and shared slab sizes for each registered cut. |
| calm.generate_surfaces | function | science | Generate every baseline decorated termination as standalone surfaces. |
| calm.search_interfaces | function | science | Search two ordered Surface snapshots using CALM's coupled-v2 kernel. |
| calm.search_orientations | function | science | Search an ordered list of Miller pairs or the product of two Miller lists. |
| calm.OrientationSweep | class | results | Inspect ordered pair outcomes and compare retained matches across orientations. |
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
| calm.WorkflowError | class | errors | Catch documented CALM workflow failures at an application boundary. |
| calm.AmbiguousSelectionError | class | errors | Raised when more than one result matches an exact selection. |
| calm.IncompleteSearchError | class | errors | A finite matching domain could not be fully enumerated under the limits. |
| calm.ProviderUnavailableError | class | errors | Raised when an optional calculator provider is unavailable. |
| calm.CalculationError | class | errors | Raised when a constructed calculator fails during scientific execution. |
| calm.IncompatibleReferenceError | class | errors | Reference evidence does not match the target or convention. |
| calm.UnsupportedOperationError | class | errors | The operation does not support the requested scientific state or capability. |
| calm.ProjectPersistenceError | class | errors | Report that a directory-backed project cannot be opened or persisted safely. |
| calm.UnsupportedReferenceWorkflowError | class | errors | Report a thermodynamic reference workflow that CALM does not implement. |
| calm.tutorial_structure | function | utilities | Load one package-owned structure used by the public tutorials. |
| calm.read_export_metadata | function | utilities | Read a CALM JSON or YAML export companion. |
| calm.verify_export | function | utilities | Verify a POSCAR and its companion against the exact source. |
| calm.export | function | utilities | Write structures, figures and CSV tables with optional metadata and project tracking. |
| calm.verify_manifest | function | utilities | Check a manifest against local software, calculator settings and file checksums. |
| calm.set_verbosity | function | utilities | Set the default console feedback for subsequent CALM operations. |
| calm.verbosity | function | utilities | Temporarily change console feedback in the current thread and task. |
| calm.plot | function | science | Plot existing scientific observations and inspect the underlying data. |
<!-- public-api-table:end -->

## Supporting types

<!-- supporting-type-table:begin -->
| Import path | Kind | Purpose |
| --- | --- | --- |
| calm.types.ManualReferenceEvidence | class | Typed structure, state, and calculation evidence for manual values. |
| calm.types.LineageSummary | class | Detached summary of the actual stored dependency nodes and edges. |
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
| Project.require | project | Check that all prerequisite names are present. |
| Project.orientations | project | Extend a study of ordered Miller pairs using individual search snapshots. |
| Project.compare_searches | queries_and_provenance | Compare complete saved searches in a declared order. |
| Project.plan_refinement | queries_and_provenance | Preview ordered occurrences, settings and registry seeds without calculations. |
| Project.revise_refinement | queries_and_provenance | Preview a successor with changed relaxation settings for selected positions. |
| Project.progress | queries_and_provenance | Check refinement checkpoints against a fixed plan and count outstanding positions. |
| Project.summary | queries_and_provenance | Count scientific identities, occurrences, queries, selection snapshots and recorded outcomes. |
| Project.materials | queries_and_provenance | Browse source and optimized materials by formula and state. |
| Project.surfaces | queries_and_provenance | Find surfaces by material, Miller indices and termination labels. |
| Project.searches | queries_and_provenance | Inspect ordered surface pairs and search population sizes. |
| Project.candidates | queries_and_provenance | Inspect unique candidates or exact occurrences in search order. |
| Project.structures | queries_and_provenance | Find built and relaxed interfaces by surface and stage. |
| Project.results | queries_and_provenance | Browse saved calculation results and available status. |
| Project.create_selection | queries_and_provenance | Save ordered inventory rows as a fixed or dynamic selection. |
| Project.preview_cleanup | project | Inspect storage, protected references and potential savings before cleanup. |
| Project.apply_cleanup | project | Confirm a cleanup preview, retire its names and compact the database. |
| Project.export_manifest | project | Write reproducibility evidence for a selected result or a full project. |
| Project.record | project | Record attempts and software evidence during explicit standalone calls. |
| Project.check_reuse | project | Check a named calculation and its source attempt without running or recording work. |
| Project.calculate | project | Run a bulk or interface calculation with optional verified reuse. |
| Project.lineage | project | Trace scientific dependencies and downstream consumers. |
| Project.history | project | Inspect recorded attempts, settings and outcomes. |
| Project.close | project | Close project storage without invalidating detached results. |
<!-- project-method-table:end -->

## Returned workflow objects

<!-- workflow-object-table:begin -->
| Object | Implementation owner | Role |
| --- | --- | --- |
| BulkOptimizationResult | calm.bulk.optimization.BulkOptimizationResult | Report bulk optimization outcome, terminal geometry, and stopping evidence. |
| Surface | calm.slab.surface.Surface | A realized, detached finite slab derived from one bulk ``Material``. |
| SurfaceCollection | calm.slab.surface.SurfaceCollection | Small immutable ordered result sequence from surface generation. |
| OrientationSweep | calm.interface.orientations.OrientationSweep | Inspect ordered pair outcomes and compare retained matches across orientations. |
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
<!-- workflow-object-table:end -->

Implementation modules are internal.
