# Returned objects and collections

Project operations return typed objects for inspection, filtering, selection,
export, validation, and workflow continuation. Users normally receive these
objects from a `calm.Project`; their constructors are not part of the normal
workflow.
{: .calm-lede }

Collections share a consistent vocabulary: `where()` filters, `get()` requires
exactly one result, `one_or_none()` permits no result, and `latest()` selects the
most recently created matching result.

## Object index

| Object | Role | Related workflow |
| --- | --- | --- |
| [`GeneratedSurface`](#generatedsurface) | Oriented surface object returned by surface generation and queries. | [Surfaces and terminations](../../use/surfaces.md); [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md) |
| [`SurfaceCollection`](#surfacecollection) | Collection returned by `Project.surfaces()`. | [Surfaces and terminations](../../use/surfaces.md); [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md) |
| [`PersistedInterfaceSearch`](#persistedinterfacesearch) | Saved interface search with candidate and downstream-result navigation. | [Surfaces and terminations](../../use/surfaces.md); [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md) |
| [`CandidateCollection`](#candidatecollection) | Candidate collection with filtering, Pareto inspection, plotting, and selection. | [Surfaces and terminations](../../use/surfaces.md); [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md) |
| [`InterfaceCollection`](#interfacecollection) | Collection of constructed, refined, or relaxed interfaces. | [Surfaces and terminations](../../use/surfaces.md); [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md) |
| [`RelaxationWorkflowResult`](#relaxationworkflowresult) | Composite relaxation result with run status, per-target results, and relaxed interfaces. | [Relax and evaluate](../../use/relax-evaluate.md); [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`EnergyWorkflowResult`](#energyworkflowresult) | Composite energy result with raw and optional derived quantities. | [Relax and evaluate](../../use/relax-evaluate.md); [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`CampaignWorkflowResult`](#campaignworkflowresult) | Composite campaign result with cases, datasets, failures, and comparison views. | [Relax and evaluate](../../use/relax-evaluate.md); [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`ProjectDataset`](#projectdataset) | Project dataset with validation, splitting, table, and export operations. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`ProjectDatasetItem`](#projectdatasetitem) | One item in a project dataset. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`DatasetValidationReport`](#datasetvalidationreport) | Structured dataset-validation report. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`DatasetExportResult`](#datasetexportresult) | Structured dataset-export result and checksum inventory. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`ProjectCampaign`](#projectcampaign) | Project campaign and its saved runs. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`ProjectCampaignRun`](#projectcampaignrun) | One campaign execution. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`ProjectRun`](#projectrun) | Saved workflow-run summary. | [Projects](../../use/projects.md) |
| [`ProjectSearch`](#projectsearch) | Saved interface-search summary. | [Projects](../../use/projects.md) |
| [`ProjectFollowupResult`](#projectfollowupresult) | Saved refinement or follow-up result. | [Projects](../../use/projects.md) |
| [`ProjectArtifact`](#projectartifact) | File or other artifact attached to a workflow run. | [Projects](../../use/projects.md) |
| [`ProjectEdge`](#projectedge) | Directed provenance relationship between two saved objects. | [Projects](../../use/projects.md) |
| [`LineageGraph`](#lineagegraph) | Provenance graph returned by `Project.lineage()`. | [Projects](../../use/projects.md) |
| [`ProjectReproducibilityManifest`](#projectreproducibilitymanifest) | Immutable snapshot of project reproducibility evidence. | [Projects](../../use/projects.md) |
| [`ReproducibilityVerificationReport`](#reproducibilityverificationreport) | Comparison between a recorded manifest and the current project state. | [Projects](../../use/projects.md) |
| [`ProjectInterface`](#projectinterface) | Saved interface summary. | [Build and refine interfaces](../../use/build-refine.md); [Relax and evaluate](../../use/relax-evaluate.md) |
| [`ProjectEnergyResult`](#projectenergyresult) | Raw total-energy result. | [Build and refine interfaces](../../use/build-refine.md); [Relax and evaluate](../../use/relax-evaluate.md) |
| [`ProjectThermodynamicResult`](#projectthermodynamicresult) | Derived interfacial quantity under an explicit convention. | [Build and refine interfaces](../../use/build-refine.md); [Relax and evaluate](../../use/relax-evaluate.md) |

## Surfaces, searches, candidates, and interfaces

**Related workflow:** [Surfaces and terminations](../../use/surfaces.md); [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md)

### `GeneratedSurface` { #generatedsurface }

Oriented surface object returned by surface generation and queries.

**Key attributes:** `id_short`, `uid_full`, `label`, `material`, `miller`, `formula`, `natoms`, `area`, `vacuum`, `thickness`, `layers`, `termination_top`, `termination_bottom`

**Public operations**

- `summary() -> str`
- `to_ase()`
- `to_file(path: str | Path, *, format: str = 'vasp') -> Path`
- `characterize()`
- `to_surface()`

### `SurfaceCollection` { #surfacecollection }

Collection returned by `Project.surfaces()`.

**Public operations**

- `available_views() -> tuple[str, ...]`
- `to_rows(*, view: str = 'summary') -> list[dict[str, Any]]`
- `to_table(*, view: str = 'summary', title: str = 'Records', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None, max_rows: int = 50, max_width: int = 120, max_col_width: int = 40, sort_by: str | None = None, descending: bool = False, file: TextIO | None = None) -> TableView`
- `to_dataframe(*, view: str = 'summary')`
- `write_table(path, *, view: str = 'summary', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None) -> None`
- `where(**filters)`
- `get(*args, **filters)`
- `one_or_none(*args, **filters)`
- `latest(**filters)`
- `characterizations()`
- `usable_surfaces() -> SurfaceCollection`
- `select(*, material: Any | None = None, miller: tuple[int, int, int] | None = None, termination: str | None = None, termination_top: str | None = None, termination_bottom: str | None = None, termination_shift: int | None = None) -> SurfaceCollection`
- `one(*, selection: str | None = None)`

### `PersistedInterfaceSearch` { #persistedinterfacesearch }

Saved interface search with candidate and downstream-result navigation.

**Key attributes:** `name`, `id_short`, `uid_full`, `run_status`, `empty`

**Public operations**

- `candidates() -> CandidateCollection`
- `validate_buildable() -> BuildabilityReport`
- `status() -> dict`
- `buildability_summary() -> PersistedSearchBuildabilitySummary`
- `summary() -> str`
- `explain() -> str`
- `interfaces()`
- `prototype_ids(*, top: int | None = None, pareto: bool = True) -> list[str]`
- `reference_energy_results(*, run: Any | None = None, status: str | None = None, latest_run: bool = False, formula: str | None = None, reference_kind: str | None = None)`
- `energy_results(*, run: Any | None = None, status: str | None = None, latest_run: bool = False)`
- `thermodynamic_results(*, run: Any | None = None, status: str | None = None, latest_run: bool = False)`

### `CandidateCollection` { #candidatecollection }

Candidate collection with filtering, Pareto inspection, plotting, and selection.

**Public operations**

- `available_views() -> tuple[str, ...]`
- `to_rows(*, view: str = 'summary') -> list[dict[str, Any]]`
- `to_table(*, view: str = 'summary', title: str = 'Records', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None, max_rows: int = 50, max_width: int = 120, max_col_width: int = 40, sort_by: str | None = None, descending: bool = False, file: TextIO | None = None) -> TableView`
- `to_dataframe(*, view: str = 'summary')`
- `write_table(path, *, view: str = 'summary', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None) -> None`
- `where(**filters)`
- `get(*args, **filters)`
- `one_or_none(*args, **filters)`
- `latest(**filters)`
- `plot_pareto(*, x: str = 'n_atoms_estimate', y: str = 'd_cell', front: str = 'global', save: str | None = None, **kwargs)`
- `materials(*names: str)`
- `atoms(*, min: int | None = None, max: int | None = None)`
- `pareto(*, scope: str = 'auto')`
- `strain(strain_filter: Any)`
- `miller_pair(miller_a: tuple[int, int, int], miller_b: tuple[int, int, int])`
- `tags(*tags: str)`
- `terminations(*terminations: str)`
- `select_top(n: int = 1, by: str = 'score')`
- `select(*, n_per_pair: int | None = None, pareto: bool = False, strain: Any | None = None, **kwargs)`
- `validate_buildable()`

### `InterfaceCollection` { #interfacecollection }

Collection of constructed, refined, or relaxed interfaces.

**Public operations**

- `available_views() -> tuple[str, ...]`
- `to_rows(*, view: str = 'summary') -> list[dict[str, Any]]`
- `to_table(*, view: str = 'summary', title: str = 'Records', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None, max_rows: int = 50, max_width: int = 120, max_col_width: int = 40, sort_by: str | None = None, descending: bool = False, file: TextIO | None = None) -> TableView`
- `to_dataframe(*, view: str = 'summary')`
- `write_table(path, *, view: str = 'summary', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None) -> None`
- `where(**filters)`
- `get(*args, **filters)`
- `one_or_none(*args, **filters)`
- `latest(**filters)`
- `materials(*names: str)`
- `stage(stage: str)`
- `refined(*, stage: str | None = None)`
- `relaxed()`
- `candidate(candidate_id: str | None = None, *, candidate_uid: str | None = None)`
- `search(name: str | None = None, *, id: str | None = None)`
- `write_structures(directory: str | Path, *, format: str | None = None) -> list[Path]`
- `plot_build_summary(*, x: str = 'interface_id', y: str = 'n_atoms', save: str | None = None, **kwargs)`

## Composite workflow results

**Related workflow:** [Relax and evaluate](../../use/relax-evaluate.md); [Datasets and campaigns](../../use/datasets-campaigns.md)

### `RelaxationWorkflowResult` { #relaxationworkflowresult }

Composite relaxation result with run status, per-target results, and relaxed interfaces.

**Key attributes:** `run`, `results`, `relaxed_interfaces`, `ok`, `failures`

**Public operations**

- `available_views() -> tuple[str, ...]`
- `to_rows(*, view: str = 'summary') -> list[dict[str, Any]]`
- `to_table(*, view: str = 'summary', title: str = 'Results', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None, max_rows: int = 50, max_width: int = 120, max_col_width: int = 40, sort_by: str | None = None, descending: bool = False, file: TextIO | None = None) -> TableView`
- `to_dataframe(*, view: str = 'summary')`
- `write_table(path: str | Path, *, view: str = 'summary', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None) -> None`
- `summary() -> str`

### `EnergyWorkflowResult` { #energyworkflowresult }

Composite energy result with raw and optional derived quantities.

**Key attributes:** `energy_run`, `energy_results`, `thermodynamic_run`, `thermodynamic_results`, `ok`, `failures`

**Public operations**

- `available_views(*, kind: str = 'raw') -> tuple[str, ...]`
- `to_rows(*, kind: str = 'raw', view: str = 'summary') -> list[dict]`
- `to_table(*, kind: str = 'raw', view: str = 'summary', title: str = 'Energy results', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None, max_rows: int = 50, max_width: int = 120, max_col_width: int = 40, sort_by: str | None = None, descending: bool = False, file: TextIO | None = None)`
- `to_dataframe(*, kind: str = 'raw', view: str = 'summary')`
- `write_table(path: str | Path, *, kind: str = 'raw', view: str = 'summary', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None) -> None`
- `summary() -> str`

### `CampaignWorkflowResult` { #campaignworkflowresult }

Composite campaign result with cases, datasets, failures, and comparison views.

**Key attributes:** `campaign`, `run`, `cases`, `status`, `reused`, `datasets`, `failures`

**Public operations**

- `available_views() -> tuple[str, ...]`
- `to_rows(*, view: str = 'summary') -> list[dict[str, Any]]`
- `to_table(*, view: str = 'summary', title: str = 'Results', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None, max_rows: int = 50, max_width: int = 120, max_col_width: int = 40, sort_by: str | None = None, descending: bool = False, file: TextIO | None = None) -> TableView`
- `to_dataframe(*, view: str = 'summary')`
- `write_table(path: str | Path, *, view: str = 'summary', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None) -> None`
- `comparison() -> CampaignComparison`
- `summary() -> str`

## Datasets and campaigns

**Related workflow:** [Datasets and campaigns](../../use/datasets-campaigns.md)

### `ProjectDataset` { #projectdataset }

Project dataset with validation, splitting, table, and export operations.

**Key attributes:** `uid_full`, `id_short`, `name`, `description`, `created_at`, `schema_version`

**Public operations**

- `items()`
- `add(items: Any)`
- `validate()`
- `validate_ml(*, check_structures: bool = True)`
- `split(name: str)`
- `groups()`
- `available_views() -> tuple[str, ...]`
- `to_rows(*, view: str = 'learning') -> list[dict[str, Any]]`
- `to_table(*, view: str = 'learning', title: str = 'Dataset items', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None, max_rows: int = 50, max_width: int = 120, max_col_width: int = 40, sort_by: str | None = None, descending: bool = False, file: TextIO | None = None)`
- `to_dataframe(*, view: str = 'learning')`
- `write_table(path: Any, *, view: str = 'learning', include: Sequence[str] | None = None, exclude: Sequence[str] | None = None) -> None`
- `export(destination: Any, **kwargs)`

### `ProjectDatasetItem` { #projectdatasetitem }

One item in a project dataset.

**Key attributes:** `uid_full`, `id_short`, `index`, `created_at`, `features`, `targets`, `group_id`, `split_name`

### `DatasetValidationReport` { #datasetvalidationreport }

Structured dataset-validation report.

**Key attributes:** `dataset_uid_full`, `n_items`, `n_valid`, `issues`, `content_fingerprint`, `ok`

**Public operations**

- `summary() -> str`
- `raise_for_errors() -> None`

### `DatasetExportResult` { #datasetexportresult }

Structured dataset-export result and checksum inventory.

**Key attributes:** `dataset_uid_full`, `destination`, `manifest_path`, `n_items`, `files`, `checksums`, `content_fingerprint`

**Public operations**

- `summary() -> str`

### `ProjectCampaign` { #projectcampaign }

Project campaign and its saved runs.

**Key attributes:** `uid_full`, `id_short`, `name`, `created_at`

**Public operations**

- `runs()`
- `run(**kwargs)`

### `ProjectCampaignRun` { #projectcampaignrun }

One campaign execution.

**Key attributes:** `uid_full`, `id_short`, `status`, `started_at`, `finished_at`

## Provenance and reproducibility

**Related workflow:** [Projects](../../use/projects.md)

### `ProjectRun` { #projectrun }

Saved workflow-run summary.

**Key attributes:** `uid_full`, `id_short`, `run_type`, `status`, `created_at`, `updated_at`

### `ProjectSearch` { #projectsearch }

Saved interface-search summary.

**Key attributes:** `name`, `uid_full`, `id_short`, `run_uid_full`, `status`, `n_candidates`, `created_at`, `updated_at`

### `ProjectFollowupResult` { #projectfollowupresult }

Saved refinement or follow-up result.

**Key attributes:** `uid_full`, `id_short`, `kind`, `status`, `target_uid_full`, `best_energy`, `param1`, `param2`, `n_points`, `created_at`, `updated_at`

### `ProjectArtifact` { #projectartifact }

File or other artifact attached to a workflow run.

**Key attributes:** `uid_full`, `id_short`, `kind`, `uri`, `created_at`

### `ProjectEdge` { #projectedge }

Directed provenance relationship between two saved objects.

**Key attributes:** `src_uid_full`, `dst_uid_full`, `kind`, `created_at`

### `LineageGraph` { #lineagegraph }

Provenance graph returned by `Project.lineage()`.

**Key attributes:** `root_uid_full`, `nodes`, `edges`

**Public operations**

- `node(uid_full: str) -> LineageNode`
- `upstream(uid_full: str | None = None) -> tuple[LineageNode, ...]`
- `downstream(uid_full: str | None = None) -> tuple[LineageNode, ...]`
- `to_rows() -> list[dict[str, Any]]`

### `ProjectReproducibilityManifest` { #projectreproducibilitymanifest }

Immutable snapshot of project reproducibility evidence.

**Key attributes:** `schema_version`, `snapshot_id`, `generated_at_utc`, `files`, `backends`, `seeds`

**Public operations**

- `write(path: str | Path, *, overwrite: bool = False) -> Path`
- `summary() -> str`
- `read(path: str | Path) -> ProjectReproducibilityManifest`

### `ReproducibilityVerificationReport` { #reproducibilityverificationreport }

Comparison between a recorded manifest and the current project state.

**Key attributes:** `manifest_path`, `recorded_snapshot_id`, `current_snapshot_id`, `issues`, `ok`, `warnings`, `errors`

**Public operations**

- `raise_for_errors() -> None`
- `summary() -> str`

## Saved interfaces and energy results

**Related workflow:** [Build and refine interfaces](../../use/build-refine.md); [Relax and evaluate](../../use/relax-evaluate.md)

### `ProjectInterface` { #projectinterface }

Saved interface summary.

**Key attributes:** `uid_full`, `id_short`, `label`, `prototype_uid_full`, `stage`

### `ProjectEnergyResult` { #projectenergyresult }

Raw total-energy result.

**Key attributes:** `uid_full`, `id_short`, `status`, `target_uid_full`, `target_kind`, `quantity`, `energy_eV`, `units`, `backend`, `succeeded`

### `ProjectThermodynamicResult` { #projectthermodynamicresult }

Derived interfacial quantity under an explicit convention.

**Key attributes:** `uid_full`, `id_short`, `status`, `target_uid_full`, `target_kind`, `quantity`, `value_eV_per_A2`, `value_J_per_m2`, `normalization_area_A2`, `n_interfaces`, `units`, `succeeded`

## Standalone bulk optimization

`calm.optimize_bulk()` returns this result without requiring a project.

### `calm.BulkOptimizationResult` { #bulkoptimizationresult }

Report bulk optimization outcome, terminal geometry, and stopping evidence.

**Key attributes:** `input_material`, `material`, `terminal_atoms`, `converged`, `settings`, `calculator`, `final_energy_eV`, `n_steps`, `max_atomic_force_eV_per_A`, `max_optimizer_residual`, `termination_reason`, `geometry_transition`, `terminal_stress_eV_per_A3`, `optimizer_reported_converged`, `status`

## Standalone strain-partition scan

`calm.scan_strain_partition()` returns this standalone result. Its raw
objective divides total energy by actual sampled area. The supported
`gamma_eV_per_A2` objective requires an explicit
`interface_excess_strained_bulk` convention with
`area_source="authoritative_interface_area"` and `n_interfaces=2`.
Each alpha uses
compatible strained-bulk references for that sample's deformation;
excess is divided by twice its actual area. Both contact gaps and the
fractional registry are preserved. Each sample retains references and
derived energy. Unlike the legacy managed scan, this uses corrected
periodic geometry; contacts are not assumed equivalent.

### `calm.StrainPartitionScan` { #strainpartitionscan }

Store ordered raw-density or strained-bulk excess samples, references, failures, and selected interface state.

**Key attributes:** `source_interface`, `settings`, `points`, `best_point`, `best_interface`, `calculator`, `status`, `convention`, `objective`, `samples`


Each point carries its actual `interface`, `scientific_state`, total
energy in eV, sampled area in Å², and objective value. Gamma points
also retain their reference set and derived interfacial energy.

## Standalone registry search

`calm.search_registry()` performs a finite translation-only search of
the periodic fractional registry. Its raw objective is unrelaxed total
potential energy divided by realized area (eV/Å²); it is not an
interfacial excess energy or a global optimum. The effective seed is
derived from a canonical scientific operation declaration with
requested/effective seed excluded, not a
project label or database record.
Each typed proposal trace record binds the raw PCG64 draw to the
canonical translation actually evaluated, its score/failure status,
and the resulting current and best states. `write_table()` accepts
a `.csv` path and applies the explicit overwrite rule.

### `calm.RegistrySearchResult` { #registrysearchresult }

Store standalone registry-search samples, objective evidence, effective seed, and selected interface.

**Key attributes:** `source_interface`, `settings`, `requested_seed`, `effective_seed`, `seed_base_policy`, `declaration_id`, `operation_id`, `calculator`, `samples`, `best_point`, `best_interface`, `best_translation`, `status`, `n_accepted`, `trace`, `score_trace`, `proposal_trace`, `objective`, `objective_units`, `protocol`

**Public operations**

- `to_rows() -> list[dict[str, Any]]`
- `write_table(path: str | Path, *, overwrite: bool = False) -> Path`

## Standalone interface relaxation

`calm.relax_interface()` returns actual terminal geometry. A nonconverged
Converged results have status 'completed'. Nonconverged results have status 'nonconverged', retain terminal diagnostics, and set `interface` to None. Execution errors are raised.

### `calm.RelaxationResult` { #relaxationresult }

Store terminal or converged interface geometry with optimizer evidence.

**Key attributes:** `input_interface`, `interface`, `terminal_interface`, `converged`, `settings`, `calculator_evidence`, `n_steps`, `max_force_eV_per_A`, `optimizer_residual_eV_per_A`, `optimizer_reported_converged`, `termination_reason`, `constraints`, `status`, `optimizer_protocol`

## Standalone raw interface energy

`calm.evaluate_energy()` reports one exact-state raw total energy in eV.
It does not infer convergence or subtract references.

### `calm.EnergyResult` { #energyresult }

Associate a raw total potential energy with one exact interface state.

**Key attributes:** `interface`, `total_energy_eV`, `settings`, `calculator_evidence`, `status`

## Table views

Collections and workflow results provide named views for rows, terminal
tables, dataframes, and CSV output. Inspect the live choices before selecting
columns:

```python
print(result.available_views())
rows = result.to_rows(view="summary")
```

The lists below show the stable analytical fields published in each view.
Implementation metadata and diagnostic fields are omitted.
Objects may append declared feature, target, dimension, or metric columns when
a view explicitly allows additional columns.

Candidate `area_A2` is a search-prototype quantity. Interface `area_A2` and
`n_atoms` describe the realized atomistic interface, while
`prototype_area_A2` preserves the source search estimate.

### Object index

| Object | Default | Canonical views | Aliases |
| --- | --- | --- | --- |
| `ArtifactCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `CampaignCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `CampaignRunCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `CampaignWorkflowResult` | `summary` | `summary`, `comparison`, `provenance`, `all` | `full` |
| `CandidateCollection` | `summary` | `summary`, `strain`, `provenance`, `all` | `full` |
| `DatasetCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `DatasetItemCollection` | `summary` | `summary`, `learning`, `provenance`, `all` | `features`, `ml`, `model`, `full` |
| `EdgeCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `EnergyResultCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `EnergyWorkflowResult` | `summary` | `summary`, `provenance`, `all` | `full` |
| `FollowupCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `InterfaceCollection` | `summary` | `summary`, `construction`, `strain`, `provenance`, `all` | `full` |
| `InterfaceSearchResult` | `summary` | `summary`, `strain`, `provenance`, `all` | `full` |
| `MaterialCollection` | `summary` | `summary`, `characterization`, `characterization_all`, `all` | `characterizations` |
| `ProjectDataset` | `learning` | `summary`, `learning`, `provenance`, `all` | `features`, `ml`, `model`, `full` |
| `ReferenceEnergyResultCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `ReferenceEnergyWorkflowResult` | `summary` | `summary`, `provenance`, `all` | `full` |
| `RegistrySearchRun` | `summary` | `summary`, `provenance`, `all` | `full` |
| `RelaxationResultCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `RelaxationWorkflowResult` | `summary` | `summary`, `provenance`, `all` | `full` |
| `RunCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `SearchCollection` | `summary` | `summary`, `provenance`, `all` | `full` |
| `StrainPartitionScan` | `summary` | `summary`, `provenance`, `all` | `full` |
| `SurfaceCollection` | `summary` | `summary`, `characterization`, `characterization_all`, `all` | `characterizations` |
| `ThermodynamicResultCollection` | `summary` | `summary`, `provenance`, `all` | `full` |

### `ArtifactCollection`

#### `summary` — default

Concise run-artifact location summary.

- Fields: `id_short`, `run_id_short`, `kind`, `uri`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Artifact identifier, parent run, timestamp.

- Fields: `uid_full`, `id_short`, `run_uid_full`, `run_id_short`, `kind`, `uri`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public artifact row.

- Fields: `uid_full`, `id_short`, `run_uid_full`, `run_id_short`, `kind`, `uri`, `created_at`
- Aliases: `full`
- Additional declared columns: no


### `CampaignCollection`

#### `summary` — default

Concise campaign declaration and stage summary.

- Fields: `campaign_id`, `name`, `n_cases`, `stages`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Campaign identifier, specification version.

- Fields: `uid_full`, `id_short`, `campaign_id`, `name`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public campaign row.

- Fields: `uid_full`, `id_short`, `campaign_id`, `name`, `created_at`
- Aliases: `full`
- Additional declared columns: yes


### `CampaignRunCollection`

#### `summary` — default

Concise campaign-run status and timing summary.

- Fields: `run_id`, `campaign_id`, `status`, `backend_id`, `started_at`, `finished_at`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Campaign run identifier, backend, hash.

- Fields: `uid_full`, `id_short`, `run_id`, `campaign_uid_full`, `campaign_id`, `run_spec_hash`, `backend_id`, `status`, `started_at`, `finished_at`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public campaign-run row.

- Fields: `uid_full`, `id_short`, `run_id`, `campaign_uid_full`, `campaign_id`, `run_spec_hash`, `backend_id`, `status`, `started_at`, `finished_at`
- Aliases: `full`
- Additional declared columns: yes


### `CampaignWorkflowResult`

#### `summary` — default

Reader-facing campaign case execution summary.

- Fields: `campaign_name`, `case_name`, `search_name`, `status`, `dataset_name`, `export_path`, `failure_type`, `failure_message`
- Aliases: none
- Additional declared columns: no

#### `comparison`

Grid dimensions and scalar stage metrics appended to the case summary.

- Fields: `campaign_name`, `case_name`, `search_name`, `status`, `dataset_name`, `export_path`, `failure_type`, `failure_message`
- Aliases: none
- Additional declared columns: yes

#### `provenance`

Campaign, run, dataset, export, and failure lineage.

- Fields: `campaign_uid_full`, `campaign_id_short`, `campaign_name`, `campaign_run_uid_full`, `campaign_run_id_short`, `case_name`, `search_name`, `dataset_uid_full`, `dataset_id_short`, `dataset_name`, `export_path`, `failure_type`, `failure_message`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete nested campaign case result.

- Fields: `case`, `status`, `stages`, `dataset`, `export_path`, `campaign_uid_full`, `campaign_run_uid_full`
- Aliases: `full`
- Additional declared columns: no


### `CandidateCollection` and `InterfaceSearchResult`

#### `summary` — default

Concise geometric comparison of interface candidates.

- Fields: `candidate_id`, `d_cell`, `d_area`, `d_shape`, `max_principal_strain`, `n_atoms_estimate`, `score`, `is_pareto`
- Aliases: none
- Additional declared columns: no

#### `strain`

Detailed candidate strain diagnostics.

- Fields: `candidate_id`, `miller_a`, `miller_b`, `d_cell`, `d_area`, `d_shape`, `eps1`, `eps2`, `max_principal_strain`, `strain_norm`, `isotropic_strain_signed`, `isotropic_strain_norm`, `deviatoric_strain_norm`, `n_atoms_estimate`, `is_pareto`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Candidate identifiers and Pareto status.

- Fields: `rank`, `candidate_id`, `candidate_uid`, `prototype_uid`, `project_prototype_uid`, `project_prototype_id`, `search_id`, `search_name`, `run_uid`, `run_id`, `surface_a_uid_full`, `surface_b_uid_full`, `is_pareto`, `pareto_rank`, `pareto_status`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public candidate row.

- Fields: `rank`, `candidate_id`, `candidate_uid`, `prototype_uid`, `project_prototype_uid`, `project_prototype_id`, `uid`, `search_id`, `search_name`, `run_uid`, `run_id`, `material_a`, `material_b`, `surface_a`, `surface_b`, `surface_a_label`, `surface_b_label`, `surface_a_uid_full`, `surface_b_uid_full`, `surface_a_id_short`, `surface_b_id_short`, `miller_a`, `miller_b`, `termination_a`, `termination_b`, `termination_shift_a`, `termination_shift_b`, `score`, `d_cell`, `d_area`, `d_shape`, `d_size`, `rel_da`, `rel_db`, `d_gamma_deg`, `eps1`, `eps2`, `max_principal_strain`, `strain_norm`, `isotropic_strain_signed`, `isotropic_strain_norm`, `deviatoric_strain_norm`, `n_atoms_estimate`, `area_A2`, `gap`, `k_a`, `k_b`, `hnf_key_a`, `hnf_key_b`, `tags`, `n_candidates`, `is_pareto`, `pareto_rank`, `pareto_status`
- Aliases: `full`
- Additional declared columns: no


### `DatasetCollection`

#### `summary` — default

Concise dataset identifiers, schema, and membership count.

- Fields: `dataset_id`, `name`, `schema_version`, `n_items`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Dataset identifiers, content fingerprint.

- Fields: `uid_full`, `id_short`, `dataset_id`, `name`, `schema_version`, `content_fingerprint`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public dataset row.

- Fields: `uid_full`, `id_short`, `dataset_id`, `name`, `description`, `schema_version`, `settings`, `created_at`
- Aliases: `full`
- Additional declared columns: yes


### `DatasetItemCollection` and `ProjectDataset`

#### `summary` — default

Concise dataset membership and split summary.

- Fields: `dataset_index`, `source_id_short`, `source_kind`, `interface_id_short`, `interface_label`, `group_id`, `split`, `status`
- Aliases: none
- Additional declared columns: no

#### `learning` — default

Declared feature and target columns for model development.

- Fields: `dataset_index`, `source_id`, `source_kind`, `interface_id`, `interface_label`, `search_name`, `group_id`, `split`
- Aliases: `features`, `ml`, `model`
- Additional declared columns: yes

#### `provenance`

Dataset membership, source lineage, artifacts.

- Fields: `uid_full`, `id_short`, `dataset_uid_full`, `dataset_index`, `source_uid_full`, `source_id_short`, `source_kind`, `run_uid_full`, `interface_uid_full`, `interface_id_short`, `prototype_uid_full`, `group_id`, `split`, `artifact_refs`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public dataset-item row.

- Fields: `uid_full`, `id_short`, `dataset_uid_full`, `dataset_index`, `source_uid_full`, `source_id_short`, `source_kind`, `terminal_source_kind`, `run_uid_full`, `interface_uid_full`, `interface_id_short`, `interface_label`, `prototype_uid_full`, `search_name`, `group_id`, `split`, `status`, `features`, `targets`, `artifact_refs`, `created_at`
- Aliases: `full`
- Additional declared columns: yes


### `EdgeCollection`

#### `summary` — default

Concise directed provenance-edge summary.

- Fields: `src_id_short`, `dst_id_short`, `kind`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Edge identifier, saved endpoints, timestamp.

- Fields: `uid_full`, `src_uid_full`, `src_id_short`, `dst_uid_full`, `dst_id_short`, `kind`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public provenance-edge row.

- Fields: `uid_full`, `src_uid_full`, `src_id_short`, `dst_uid_full`, `dst_id_short`, `kind`, `created_at`
- Aliases: `full`
- Additional declared columns: no


### `EnergyResultCollection` and `EnergyWorkflowResult`

#### `summary` — default

Reader-facing raw total-energy results.

- Fields: `id_short`, `status`, `target_uid_full`, `target_kind`, `quantity`, `energy_eV`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Raw-energy run, target, backend, and artifact provenance.

- Fields: `uid_full`, `id_short`, `run_uid_full`, `run_id_short`, `prototype_uid_full`, `target_uid_full`, `target_kind`, `backend`, `settings`, `artifact_refs`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete raw-energy result view.

- Fields: `uid_full`, `id_short`, `kind`, `status`, `run_uid_full`, `run_id_short`, `prototype_uid_full`, `prototype_id_short`, `target_uid_full`, `target_id_short`, `target_kind`, `best_energy`, `param1`, `param2`, `n_points`, `quantity`, `energy_eV`, `energy`, `units`, `backend`, `settings`, `artifact_refs`, `created_at`, `updated_at`
- Aliases: `full`
- Additional declared columns: no


### `FollowupCollection`

#### `summary` — default

Concise generic follow-up result and target summary.

- Fields: `id_short`, `run_id_short`, `target_kind`, `target_id_short`, `kind`, `status`, `best_energy`, `n_points`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Follow-up run, target, timestamps.

- Fields: `uid_full`, `id_short`, `run_uid_full`, `run_id_short`, `prototype_uid_full`, `prototype_id_short`, `target_uid_full`, `target_id_short`, `target_kind`, `kind`, `created_at`, `updated_at`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public follow-up result row.

- Fields: `uid_full`, `id_short`, `kind`, `status`, `run_uid_full`, `run_id_short`, `prototype_uid_full`, `prototype_id_short`, `target_uid_full`, `target_id_short`, `target_kind`, `best_energy`, `param1`, `param2`, `alpha_opt`, `shift_a`, `shift_b`, `n_points`, `created_at`, `updated_at`
- Aliases: `full`
- Additional declared columns: no


### `InterfaceCollection`

#### `summary` — default

Concise identifier and size summary for saved interfaces.

- Fields: `id_short`, `label`, `stage`, `search_name`, `candidate_id`, `n_atoms`, `area_A2`
- Aliases: none
- Additional declared columns: no

#### `construction`

Interface construction controls with realized atom count and cell area; the source prototype area remains explicit.

- Fields: `id_short`, `label`, `stage`, `search_name`, `candidate_id`, `strain_alpha`, `registry_shift_frac_a`, `gap_A`, `periodic_gap_A`, `n_atoms`, `area_A2`, `prototype_area_A2`
- Aliases: none
- Additional declared columns: no

#### `strain`

Construction, incremental matching, current total, and relaxation principal-log-strain diagnostics.

- Fields: `id_short`, `label`, `stage`, `strain_alpha`, `deformation_state`, `lower_construction_max_abs_principal_log_strain`, `upper_construction_max_abs_principal_log_strain`, `lower_incremental_matching_max_abs_principal_log_strain`, `upper_incremental_matching_max_abs_principal_log_strain`, `lower_current_total_max_abs_principal_log_strain`, `upper_current_total_max_abs_principal_log_strain`, `relaxation_cell_max_abs_principal_log_strain`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Interface identifiers, lineage, artifact metadata.

- Fields: `id_short`, `uid_full`, `prototype_uid_full`, `candidate_uid`, `search_name`, `search_id`, `run_uid_full`, `run_id_short`, `source_interface_uid`, `source_followup_uid`, `source_run_uid`, `project_interface_uid`, `project_interface_id`, `slab_a_uid_full`, `slab_b_uid_full`, `artifact_refs`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public interface row.

- Fields: `id_short`, `label`, `stage`, `search_name`, `candidate_id`, `n_atoms`, `area_A2`, `strain_alpha`, `registry_shift_frac_a`, `gap_A`, `periodic_gap_A`, `prototype_area_A2`, `uid_full`, `prototype_uid_full`, `candidate_uid`, `search_id`, `run_uid_full`, `run_id_short`, `source_interface_uid`, `source_followup_uid`, `source_run_uid`, `project_interface_uid`, `project_interface_id`, `slab_a_uid_full`, `slab_b_uid_full`, `artifact_refs`, `created_at`, `structure_id`, `kind`
- Aliases: `full`
- Additional declared columns: yes


### `MaterialCollection`

#### `summary` — default

Ordinary reader-facing material summary.

- Fields: `id_short`, `label`, `kind`, `formula`, `natoms`, `spacegroup`
- Aliases: none
- Additional declared columns: no

#### `characterization`

Concise structural characterization for material comparison.

- Fields: `label`, `reduced_formula`, `spacegroup_symbol`, `spacegroup_number`, `lattice_a_A`, `lattice_b_A`, `lattice_c_A`, `cell_volume_A3`, `mass_density_g_cm3`
- Aliases: `characterizations`
- Additional declared columns: no

#### `characterization_all`

Complete material-characterization view.

- Fields: `id_short`, `label`, `schema`, `provenance`, `material`, `kind`, `formula`, `reduced_formula`, `composition`, `reduced_composition`, `n_atoms`, `n_formula_units`, `lattice_a_A`, `lattice_b_A`, `lattice_c_A`, `alpha_deg`, `beta_deg`, `gamma_deg`, `cell_volume_A3`, `volume_per_atom_A3`, `volume_per_formula_unit_A3`, `total_mass_amu`, `mass_density_g_cm3`, `spacegroup_symbol`, `spacegroup_number`, `crystal_system`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized saved material row.

- Fields: `id_short`, `label`, `kind`, `formula`, `natoms`, `spacegroup`
- Aliases: none
- Additional declared columns: yes


### `ReferenceEnergyResultCollection` and `ReferenceEnergyWorkflowResult`

#### `summary` — default

Reader-facing calculated reference-energy results.

- Fields: `id_short`, `status`, `target_uid_full`, `reference_kind`, `side`, `energy_eV`, `energy_eV_per_formula_unit`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Reference identifiers, source, backend, and artifact provenance.

- Fields: `uid_full`, `id_short`, `run_uid_full`, `run_id_short`, `prototype_uid_full`, `target_uid_full`, `reference_uid_full`, `reference_kind`, `side`, `formula_id`, `reference_formula_units`, `interface_formula_units`, `source_bulk_uid_full`, `source_slab_uid_full`, `structure_fingerprint`, `backend`, `settings`, `artifact_refs`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete reference-energy result view.

- Fields: `uid_full`, `id_short`, `status`, `run_uid_full`, `run_id_short`, `prototype_uid_full`, `target_uid_full`, `source_interface_uid_full`, `reference_uid_full`, `reference_kind`, `side`, `formula_id`, `energy_eV`, `energy_eV_per_formula_unit`, `reference_formula_units`, `interface_formula_units`, `source_bulk_uid_full`, `source_slab_uid_full`, `structure_fingerprint`, `backend`, `settings`, `artifact_refs`
- Aliases: `full`
- Additional declared columns: no


### `RegistrySearchRun`

#### `summary` — default

Reader-facing registry-search outcome per target.

- Fields: `prototype_id`, `registry_shift_frac_a`, `gap_A`, `periodic_gap_A`, `score`, `n_steps`, `n_accepted`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Run, target, objective, and exact-current provenance.

- Fields: `run_id`, `followup_id`, `prototype_id`, `target_kind`, `objective`, `objective_units`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete registry-search result view.

- Fields: `run_id`, `followup_id`, `prototype_id`, `target_kind`, `registry_shift_frac_a`, `z_padding`, `vacuum`, `objective`, `objective_units`, `score`, `n_steps`, `n_accepted`
- Aliases: `full`
- Additional declared columns: no


### `RelaxationResultCollection` and `RelaxationWorkflowResult`

#### `summary` — default

Reader-facing structural-relaxation outcomes.

- Fields: `id_short`, `status`, `target_uid_full`, `converged`, `n_steps`, `final_energy_eV`, `max_force_eV_per_A`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Relaxation run, target, backend, and artifact provenance.

- Fields: `uid_full`, `id_short`, `run_uid_full`, `run_id_short`, `prototype_uid_full`, `target_uid_full`, `target_kind`, `relaxed_interface_uid`, `optimizer_reported_converged`, `residual_satisfied`, `max_optimizer_residual`, `termination_reason`, `backend`, `settings`, `artifact_refs`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete structural-relaxation result view.

- Fields: `uid_full`, `id_short`, `status`, `run_uid_full`, `run_id_short`, `prototype_uid_full`, `target_uid_full`, `target_kind`, `relaxed_interface_uid`, `final_energy_eV`, `n_steps`, `converged`, `optimizer_reported_converged`, `residual_satisfied`, `max_force_eV_per_A`, `max_optimizer_residual`, `termination_reason`, `backend`, `settings`, `artifact_refs`
- Aliases: `full`
- Additional declared columns: no


### `RunCollection`

#### `summary` — default

Concise workflow-run status and creation summary.

- Fields: `id_short`, `run_type`, `status`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Run identifiers, lifecycle timestamps.

- Fields: `uid_full`, `id_short`, `run_type`, `status`, `created_at`, `updated_at`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public run row.

- Fields: `uid_full`, `id_short`, `run_type`, `status`, `created_at`, `updated_at`
- Aliases: `full`
- Additional declared columns: no


### `SearchCollection`

#### `summary` — default

Concise saved interface-search status summary.

- Fields: `id_short`, `name`, `status`, `n_candidates`, `created_at`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Search identifiers, run lineage, timestamps.

- Fields: `uid_full`, `id_short`, `name`, `run_uid_full`, `run_id_short`, `created_at`, `updated_at`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized public search row.

- Fields: `search_id`, `search_name`, `name`, `uid_full`, `id_short`, `run_uid_full`, `run_id_short`, `status`, `n_candidates`, `settings`, `created_at`, `updated_at`
- Aliases: `full`
- Additional declared columns: yes


### `StrainPartitionScan`

#### `summary` — default

Reader-facing strain-partition scan points.

- Fields: `prototype_id`, `alpha`, `is_selected`, `potential_energy_density_eV_per_A2`, `gamma_eV_per_A2`, `gamma_J_per_m2`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Run, target, and objective provenance for the scan.

- Fields: `run_id`, `followup_id`, `prototype_id`, `target_kind`, `target_metric`, `target_alpha`, `target_value`, `energy_reference`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete strain-partition point view.

- Fields: `run_id`, `followup_id`, `prototype_id`, `target_kind`, `target_alpha`, `target_metric`, `target_value`, `alpha`, `is_selected`, `side_a_principal_log_strains`, `side_b_principal_log_strains`, `side_a_max_abs_principal_log_strain`, `side_b_max_abs_principal_log_strain`, `side_a_airm_distance`, `side_b_airm_distance`, `potential_energy_eV`, `area_A2`, `interface_area_A2`, `potential_energy_density_eV_per_A2`, `gamma_eV_per_A2`, `gamma_J_per_m2`, `n_fu_slab_A`, `n_fu_slab_B`, `mu_bulk_A_eV_per_fu`, `mu_bulk_B_eV_per_fu`, `energy_reference`
- Aliases: `full`
- Additional declared columns: no


### `SurfaceCollection`

#### `summary` — default

Ordinary reader-facing surface summary.

- Fields: `id_short`, `label`, `bulk`, `miller`, `termination`, `area`, `natoms`
- Aliases: none
- Additional declared columns: no

#### `characterization`

Concise generated-surface characterization.

- Fields: `id_short`, `material`, `miller`, `termination`, `termination_shift`, `symmetric_termination`, `reduced_formula`, `bulk_formula_units`, `area_A2`, `slab_thickness_A`, `layers`, `n_atoms`
- Aliases: `characterizations`
- Additional declared columns: no

#### `characterization_all`

Complete surface-characterization view.

- Fields: `id_short`, `label`, `schema`, `provenance`, `material`, `miller`, `termination`, `termination_top`, `termination_bottom`, `termination_shift`, `symmetric_termination`, `formula`, `reduced_formula`, `composition`, `reduced_composition`, `n_atoms`, `n_formula_units`, `parent_reduced_formula`, `parent_reduced_composition`, `bulk_composition_compatible`, `bulk_formula_units`, `max_complete_bulk_formula_units`, `excess_composition`, `bulk_composition_relation`, `requires_chemical_potential_reservoir`, `reservoir_status`, `reservoir_reason`, `area_A2`, `cell_height_A`, `slab_thickness_A`, `vacuum_A`, `layers`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete normalized saved surface row.

- Fields: `id_short`, `label`, `bulk`, `miller`, `termination`, `area`, `natoms`
- Aliases: none
- Additional declared columns: yes


### `ThermodynamicResultCollection`

#### `summary` — default

Reader-facing derived interfacial thermodynamic results.

- Fields: `id_short`, `status`, `target_uid_full`, `quantity`, `value_eV_per_A2`, `value_J_per_m2`
- Aliases: none
- Additional declared columns: no

#### `provenance`

Thermodynamic formula, reference, and calculator provenance.

- Fields: `uid_full`, `id_short`, `run_uid_full`, `run_id_short`, `prototype_uid_full`, `target_uid_full`, `target_kind`, `raw_energy_followup_uid`, `formula_id`, `normalization_area_A2`, `n_interfaces`, `reference_source`
- Aliases: none
- Additional declared columns: no

#### `all`

Complete thermodynamic result view.

- Fields: `uid_full`, `id_short`, `status`, `run_uid_full`, `run_id_short`, `prototype_uid_full`, `target_uid_full`, `target_kind`, `raw_energy_followup_uid`, `quantity`, `formula_id`, `value_eV_per_A2`, `value_J_per_m2`, `normalization_area_A2`, `n_interfaces`, `convention`, `references`, `reference_source`, `components`, `units`
- Aliases: `full`
- Additional declared columns: no
