# Project operations

## Content-addressed scientific snapshots

`calm.open_project(path)` opens the optional snapshot project API. It supports
the explicit scientific snapshot codecs and writes each named object with its
retained transitive input/evidence graph in one transaction. The class at
`calm.Project` remains the legacy managed Project during the M08 transition;
the object returned by `open_project()` is the snapshot-only facade. No legacy
database is migrated or modified by this entry point.

```python
import calm

with calm.open_project("study.calm") as snapshots:
    snapshots.save(interface, name="cu-ni-interface")
    reopened = snapshots.load("cu-ni-interface")
    print(snapshots.names())
    print(snapshots.lineage("cu-ni-interface").to_rows())
```

Supported object codecs cover Materials, Surfaces and their collections,
InterfaceCandidates, CandidateCollections, completed InterfaceSearchResults,
Interfaces, BulkOptimizationResults, RelaxationResults, EnergyResults,
ReferenceEnergySets, InterfacialEnergyResults, StrainPartitionScans, and
RegistrySearchResults. Search-result snapshots currently support completed
searches only; incomplete/failed search outcomes do not have a result codec.
Loading returns detached scientific objects and does not rerun calculations.
The retained scientific evidence determines automatic dependency closure;
objects lacking a required input state are rejected rather than reconstructed
from an identity.

Open or create a project with `calm.open_project(...)`. The returned
`calm.Project` object is the entry point for saved workflows, queries,
exports, and provenance inspection.
{: .calm-lede }

```python
import calm

project = calm.open_project("study.calm")
```

Do not construct `calm.Project` directly. Use `calm.open_project()` so CALM
can initialize and validate the saved project correctly.

Use the [workflow manual](../../use/projects.md) to learn normal sequencing.
Use this page when you already know which operation you need and want its
exact signature, return type, or public exception boundary.

## Open a project

<a id="open-project"></a>

```python
calm.open_project(
    path: str | Path,
    *,
    reporter: Any | None = None,
    summarize: bool = False,
) -> Project
```

An incompatible project format raises `calm.ProjectPersistenceError`. CALM
does not rewrite older project formats in place.

## Operation index

### Project state and reproducibility

Workflow guidance: [Projects](../../use/projects.md).

| Operation | Purpose |
| --- | --- |
| [`Project.summary()`](#project-summary) | Return a compact summary of the open project. |
| [`Project.reproducibility_manifest()`](#project-reproducibility-manifest) | Build an in-memory reproducibility snapshot for the current project state. |
| [`Project.write_reproducibility_manifest()`](#project-write-reproducibility-manifest) | Write an atomic project reproducibility manifest and return its typed snapshot. |
| [`Project.verify_reproducibility_manifest()`](#project-verify-reproducibility-manifest) | Compare a recorded manifest with the current project and runtime state. |
| [`Project.configure()`](#project-configure) | Save project-wide workflow defaults. |

### Queries, artifacts, and lineage

Workflow guidance: [Projects](../../use/projects.md).

| Operation | Purpose |
| --- | --- |
| [`Project.artifacts()`](#project-artifacts) | Return the project artifact-discovery helper. |
| [`Project.runs()`](#project-runs) | Return saved workflow runs. |
| [`Project.run()`](#project-run) | Return exactly one saved workflow run. |
| [`Project.followups()`](#project-followups) | Return saved follow-up results. |
| [`Project.followup()`](#project-followup) | Return exactly one saved follow-up result. |
| [`Project.run_artifacts()`](#project-run-artifacts) | Return artifacts attached to one saved run. |
| [`Project.edges()`](#project-edges) | Return saved provenance edges. |
| [`Project.lineage()`](#project-lineage) | Return the saved provenance subgraph for *target*. |

### Materials

Workflow guidance: [Materials](../../use/materials.md).

| Operation | Purpose |
| --- | --- |
| [`Project.materials()`](#project-materials) | Return saved materials, optionally filtered by name or identifier. |
| [`Project.add_material()`](#project-add-material) | Save one user-authored material and return it. |
| [`Project.optimize_material()`](#project-optimize-material) | Optimize and save a project material using the requested potential and settings. |
| [`Project.material()`](#project-material) | Return exactly one saved material. |
| [`Project.export_materials()`](#project-export-materials) | Export named materials and return the written paths. |

### Surfaces

Workflow guidance: [Surfaces and terminations](../../use/surfaces.md).

| Operation | Purpose |
| --- | --- |
| [`Project.surfaces()`](#project-surfaces) | Return saved surfaces, optionally filtered by public surface selectors. |
| [`Project.generate_surfaces()`](#project-generate-surfaces) | Generate and save slabs through the supported surface workflow. |
| [`Project.export_surfaces()`](#project-export-surfaces) | Export saved slabs/surfaces to POSCAR files and return written paths. |
| [`Project.surface()`](#project-surface) | Return exactly one saved surface. |

### Search, construction, and refinement

Workflow guidance: [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md).

| Operation | Purpose |
| --- | --- |
| [`Project.searches()`](#project-searches) | Return saved interface searches. |
| [`Project.search()`](#project-search) | Return exactly one saved interface search. |
| [`Project.build_interfaces()`](#project-build-interfaces) | Build selected candidates and save the resulting interfaces. |
| [`Project.refine_interfaces()`](#project-refine-interfaces) | Evaluate strain partitioning and registry refinement for interfaces from one search. |
| [`Project.refine_registry()`](#project-refine-registry) | Refine in-plane registry for strain-partitioned interfaces. |
| [`Project.candidates()`](#project-candidates) | Return saved interface candidates. |
| [`Project.interfaces()`](#project-interfaces) | Return saved interface models. |
| [`Project.refined_interfaces()`](#project-refined-interfaces) | Return strain- or registry-refined interfaces. |
| [`Project.interface()`](#project-interface) | Return exactly one saved interface. |
| [`Project.interface_atoms()`](#project-interface-atoms) | Return interface atoms or construct a temporary registry-shift variant. |
| [`Project.registry_runs()`](#project-registry-runs) | Return registry-search workflow runs. |
| [`Project.registry_results()`](#project-registry-results) | Return saved registry-search follow-up results. |
| [`Project.search_interfaces()`](#project-search-interfaces) | Run or resume one interface search and return its saved search object. |
| [`Project.plot_strain_partition_scan()`](#project-plot-strain-partition-scan) | Render the saved strain-partition scan for one run. |
| [`Project.plot_registry_search()`](#project-plot-registry-search) | Render the saved registry-search trace for one run. |

### Relaxation and energy

Workflow guidance: [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md).

| Operation | Purpose |
| --- | --- |
| [`Project.relaxed_interfaces()`](#project-relaxed-interfaces) | Return relaxed interfaces. |
| [`Project.relax_interfaces()`](#project-relax-interfaces) | Relax selected interfaces synchronously. |
| [`Project.evaluate_reference_energies()`](#project-evaluate-reference-energies) | Calculate and save per-interface thermodynamic references. |
| [`Project.evaluate_energies()`](#project-evaluate-energies) | Evaluate raw energies and optionally derive an explicit quantity. |
| [`Project.reference_energy_runs()`](#project-reference-energy-runs) | Return reference-energy workflow runs. |
| [`Project.reference_energy_results()`](#project-reference-energy-results) | Return per-interface reference-energy results. |
| [`Project.reference_energy_result()`](#project-reference-energy-result) | Return exactly one reference-energy result. |
| [`Project.energy_runs()`](#project-energy-runs) | Return raw-energy workflow runs. |
| [`Project.energy_results()`](#project-energy-results) | Return raw total-energy results. |
| [`Project.energy_result()`](#project-energy-result) | Return exactly one raw total-energy result. |
| [`Project.thermodynamic_runs()`](#project-thermodynamic-runs) | Return thermodynamic-derivation runs. |
| [`Project.thermodynamic_results()`](#project-thermodynamic-results) | Return derived thermodynamic quantities. |
| [`Project.thermodynamic_result()`](#project-thermodynamic-result) | Return exactly one derived thermodynamic quantity. |
| [`Project.relaxation_runs()`](#project-relaxation-runs) | Return structural-relaxation workflow runs. |
| [`Project.relaxation_results()`](#project-relaxation-results) | Return typed structural-relaxation results. |
| [`Project.relaxation_result()`](#project-relaxation-result) | Return one typed structural-relaxation result. |

### Datasets

Workflow guidance: [Datasets and campaigns](../../use/datasets-campaigns.md).

| Operation | Purpose |
| --- | --- |
| [`Project.datasets()`](#project-datasets) | Return saved learning datasets. |
| [`Project.dataset()`](#project-dataset) | Return exactly one project dataset. |
| [`Project.dataset_items()`](#project-dataset-items) | Return membership items for one dataset. |
| [`Project.create_dataset()`](#project-create-dataset) | Create a new dataset or reopen an identical saved dataset. |
| [`Project.add_dataset_items()`](#project-add-dataset-items) | Normalize and add items under the dataset's saved policy. |
| [`Project.validate_dataset()`](#project-validate-dataset) | Validate dataset membership, schema, and provenance. |
| [`Project.validate_ml_dataset()`](#project-validate-ml-dataset) | Validate one joined dataset for leakage-safe ML consumption. |
| [`Project.export_dataset()`](#project-export-dataset) | Atomically export a validated dataset and checksum manifest. |

### Campaigns

Workflow guidance: [Datasets and campaigns](../../use/datasets-campaigns.md).

| Operation | Purpose |
| --- | --- |
| [`Project.campaigns()`](#project-campaigns) | Return saved campaigns. |
| [`Project.create_campaign()`](#project-create-campaign) | Create a new campaign or reopen an identical saved campaign. |
| [`Project.run_campaign()`](#project-run-campaign) | Run a campaign synchronously in the current process. |
| [`Project.campaign()`](#project-campaign) | Return exactly one saved campaign. |
| [`Project.campaign_run()`](#project-campaign-run) | Return exactly one campaign run. |
| [`Project.campaign_for_dataset()`](#project-campaign-for-dataset) | Return the campaign associated with one saved dataset. |
| [`Project.campaign_run_for_dataset()`](#project-campaign-run-for-dataset) | Return the campaign run associated with one saved dataset. |

## Exact signatures

### Project state and reproducibility

See [Projects](../../use/projects.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.summary()` { #project-summary }

Return a compact summary of the open project.

```python
project.summary() -> str
```

#### `Project.reproducibility_manifest()` { #project-reproducibility-manifest }

Build an in-memory reproducibility snapshot for the current project state.

```python
project.reproducibility_manifest()
```

#### `Project.write_reproducibility_manifest()` { #project-write-reproducibility-manifest }

Write an atomic project reproducibility manifest and return its typed snapshot.

```python
project.write_reproducibility_manifest(
    destination: str | Path | None = None,
    *,
    overwrite: bool = False,
)
```

#### `Project.verify_reproducibility_manifest()` { #project-verify-reproducibility-manifest }

Compare a recorded manifest with the current project and runtime state.

```python
project.verify_reproducibility_manifest(source: str | Path | None = None)
```

#### `Project.configure()` { #project-configure }

Save project-wide workflow defaults.

```python
project.configure(
    *,
    mlip: str | None = None,
    calculator: Any | None = None,
    defaults: Mapping[str, Any] | None = None,
) -> dict[str, Any]
```

### Queries, artifacts, and lineage

See [Projects](../../use/projects.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.artifacts()` { #project-artifacts }

Return the project artifact-discovery helper.

```python
project.artifacts()
```

#### `Project.runs()` { #project-runs }

Return saved workflow runs.

```python
project.runs(
    *,
    run_type: str | None = None,
    status: str | None = None,
    limit: int | None = None,
)
```

#### `Project.run()` { #project-run }

Return exactly one saved workflow run.

```python
project.run(id_or_uid: str)
```

#### `Project.followups()` { #project-followups }

Return saved follow-up results.

```python
project.followups(
    *,
    run: str | None = None,
    prototype: str | None = None,
    kind: str | None = None,
    status: str | None = None,
    limit: int | None = None,
)
```

#### `Project.followup()` { #project-followup }

Return exactly one saved follow-up result.

```python
project.followup(id_or_uid: str)
```

#### `Project.run_artifacts()` { #project-run-artifacts }

Return artifacts attached to one saved run.

```python
project.run_artifacts(run: str)
```

#### `Project.edges()` { #project-edges }

Return saved provenance edges.

```python
project.edges(
    *,
    src: str | None = None,
    dst: str | None = None,
    kind: str | None = None,
    limit: int | None = None,
)
```

#### `Project.lineage()` { #project-lineage }

Return the saved provenance subgraph for *target*.

```python
project.lineage(
    target: Any,
    *,
    direction: str = 'both',
    depth: int | None = None,
    kinds: tuple[str, ...] | list[str] | set[str] | None = None,
)
```

### Materials

See [Materials](../../use/materials.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.materials()` { #project-materials }

Return saved materials, optionally filtered by name or identifier.

```python
project.materials()
```

**Returns:** `MaterialCollection` — A project-backed collection. Use its named table views, filters, and exact ``get`` lookup rather than inspecting storage rows.

#### `Project.add_material()` { #project-add-material }

Save one user-authored material and return it.

```python
project.add_material(material: Any, *, name: str | None = None, reporter: Any | None = None)
```

**Returns:** `Material` — The saved material facade with stable project identifiers.

**May raise:** `TypeError`, `ValueError`

#### `Project.optimize_material()` { #project-optimize-material }

Optimize and save a project material using the requested potential and settings.

```python
project.optimize_material(
    material,
    *,
    potential = None,
    calculator = None,
    fmax: float = 0.03,
    steps: int = 500,
    relax_cell: bool = True,
    optimizer: str = 'BFGS',
    name: str | None = None,
    reporter: Any | None = None,
)
```

**Returns:** `Material` — Optimized-bulk material with calculator and convergence provenance.

**May raise:** `KeyError`, `TypeError`, `ValueError`, `RuntimeError`

#### `Project.material()` { #project-material }

Return exactly one saved material.

```python
project.material(id_or_name: str)
```

#### `Project.export_materials()` { #project-export-materials }

Export named materials and return the written paths.

```python
project.export_materials(
    *names: str,
    directory: str | Path,
    format: str = 'vasp',
    reporter: Any | None = None,
) -> list[Path]
```

### Surfaces

See [Surfaces and terminations](../../use/surfaces.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.surfaces()` { #project-surfaces }

Return saved surfaces, optionally filtered by public surface selectors.

```python
project.surfaces(
    *,
    material: Any | None = None,
    miller: tuple[int, int, int] | None = None,
    termination: str | None = None,
    termination_top: str | None = None,
    termination_bottom: str | None = None,
    termination_shift: int | None = None,
    include_empty: bool = False,
)
```

#### `Project.generate_surfaces()` { #project-generate-surfaces }

Generate and save slabs through the supported surface workflow.

```python
project.generate_surfaces(
    material: str | Any | list[Any],
    *,
    millers: list[tuple[int, int, int]],
    layers: int | None = None,
    thickness: float | None = None,
    vacuum: float | None = None,
    enumerate_terminations: bool = True,
    reporter: Any | None = None,
) -> list[Any]
```

**Returns:** `list[GeneratedSurface]` — Generated surfaces in deterministic material, Miller, and termination order.

**May raise:** `KeyError`, `TypeError`, `ValueError`, `RuntimeError`

#### `Project.export_surfaces()` { #project-export-surfaces }

Export saved slabs/surfaces to POSCAR files and return written paths.

```python
project.export_surfaces(
    *ids_or_names: str,
    directory: str | Path,
    format: str = 'vasp',
    materials: list[str] | None = None,
    millers: list[tuple[int, int, int]] | None = None,
    reporter: Any | None = None,
) -> list[Path]
```

#### `Project.surface()` { #project-surface }

Return exactly one saved surface.

```python
project.surface(
    id_or_name: str | None = None,
    *,
    material: Any | None = None,
    miller: tuple[int, int, int] | None = None,
    termination: str | None = None,
    termination_top: str | None = None,
    termination_bottom: str | None = None,
    termination_shift: int | None = None,
)
```

### Search, construction, and refinement

See [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.searches()` { #project-searches }

Return saved interface searches.

```python
project.searches()
```

**Returns:** `SearchCollection` — Saved searches. Call ``search()`` to obtain the project-bound navigation view for one exact search.

#### `Project.search()` { #project-search }

Return exactly one saved interface search.

```python
project.search(search: Any) -> Any
```

**Returns:** `PersistedInterfaceSearch` — The saved view used to inspect candidates, buildability, interfaces, and downstream results.

**May raise:** `TypeError`, `ValueError`, `KeyError`

#### `Project.build_interfaces()` { #project-build-interfaces }

Build selected candidates and save the resulting interfaces.

```python
project.build_interfaces(
    search: Any,
    *,
    top: int = 1,
    settings: Any | None = None,
    name_prefix: str | None = None,
    reporter: Any | None = None,
)
```

**Returns:** `InterfaceCollection` — The newly built interface models.

**May raise:** `TypeError`, `ValueError`, `RuntimeError`

#### `Project.refine_interfaces()` { #project-refine-interfaces }

Evaluate strain partitioning and registry refinement for interfaces from one search.

```python
project.refine_interfaces(
    search: Any,
    *,
    strain_settings: Any,
    registry_settings: Any | None = None,
    interfaces: Any | None = None,
    top: int | None = None,
    pareto: bool = True,
    label_prefix: str | None = None,
    on_error: str = 'explain',
    reporter: Any | None = None,
)
```

**Returns:** `InterfaceRefinementResult` — Typed strain and optional registry runs, derived interfaces, status, and structured issues.

**May raise:** `TypeError`, `ValueError`, `RuntimeError`

#### `Project.refine_registry()` { #project-refine-registry }

Refine in-plane registry for strain-partitioned interfaces.

```python
project.refine_registry(
    interfaces: Any,
    *,
    settings: Any,
    label_prefix: str | None = None,
    on_error: str = 'explain',
    reporter: Any | None = None,
)
```

**Returns:** `InterfaceRefinementResult` — Registry run, refined interfaces, status, and structured issues.

**May raise:** `TypeError`, `ValueError`, `RuntimeError`

#### `Project.candidates()` { #project-candidates }

Return saved interface candidates.

```python
project.candidates() -> CandidateCollection
```

#### `Project.interfaces()` { #project-interfaces }

Return saved interface models.

```python
project.interfaces()
```

**Returns:** `InterfaceCollection` — A project-backed collection supporting stage, search, candidate, and named-view selection.

#### `Project.refined_interfaces()` { #project-refined-interfaces }

Return strain- or registry-refined interfaces.

```python
project.refined_interfaces(*, stage: str | None = None, search_name: str | None = None)
```

#### `Project.interface()` { #project-interface }

Return exactly one saved interface.

```python
project.interface(id_or_name: str)
```

#### `Project.interface_atoms()` { #project-interface-atoms }

Return interface atoms or construct a temporary registry-shift variant.

```python
project.interface_atoms(id_or_name: str, *, registry_shift: tuple[float, float] | None = None)
```

#### `Project.registry_runs()` { #project-registry-runs }

Return registry-search workflow runs.

```python
project.registry_runs(*, status: str | None = None, limit: int | None = None)
```

#### `Project.registry_results()` { #project-registry-results }

Return saved registry-search follow-up results.

```python
project.registry_results(
    *,
    run: str | None = None,
    prototype: str | None = None,
    status: str | None = None,
    limit: int | None = None,
)
```

#### `Project.search_interfaces()` { #project-search-interfaces }

Run or resume one interface search and return its saved search object.

```python
project.search_interfaces(
    surface_a,
    surface_b,
    *,
    settings = None,
    name: str | None = None,
    resume: bool = True,
    on_error: str = 'raise',
    reporter: Any | None = None,
)
```

**Returns:** `PersistedInterfaceSearch` — Saved project-bound search view.

**May raise:** `TypeError`, `ValueError`, `SearchIdentityConflictError`, `RuntimeError`

#### `Project.plot_strain_partition_scan()` { #project-plot-strain-partition-scan }

Render the saved strain-partition scan for one run.

```python
project.plot_strain_partition_scan(
    run: str,
    *,
    filename: str = 'strain_partition_scan.png',
    metric: str | None = None,
)
```

#### `Project.plot_registry_search()` { #project-plot-registry-search }

Render the saved registry-search trace for one run.

```python
project.plot_registry_search(run: str, *, filename: str = 'registry_search.png')
```

### Relaxation and energy

See [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.relaxed_interfaces()` { #project-relaxed-interfaces }

Return relaxed interfaces.

```python
project.relaxed_interfaces(*, run: str | None = None, search_name: str | None = None)
```

#### `Project.relax_interfaces()` { #project-relax-interfaces }

Relax selected interfaces synchronously.

```python
project.relax_interfaces(
    interfaces: Any | None = None,
    *,
    settings: Any | None = None,
    backend: Any = 'real',
    resume: bool = True,
    partial_resume: bool = True,
    on_error: str = 'raise',
    search_name: str | None = None,
    stage: str = 'registry_refined',
    reporter: Any | None = None,
)
```

**Returns:** `RelaxationWorkflowResult` — Run, per-target relaxation results, and relaxed interfaces.

**May raise:** `TypeError`, `ValueError`, `RuntimeError`

#### `Project.evaluate_reference_energies()` { #project-evaluate-reference-energies }

Calculate and save per-interface thermodynamic references.

```python
project.evaluate_reference_energies(
    interfaces: Any | None = None,
    *,
    convention: Any,
    settings: Any | None = None,
    surface_relaxation: Any | None = None,
    backend: Any = 'real',
    resume: bool = True,
    partial_resume: bool = True,
    on_error: str = 'raise',
    search_name: str | None = None,
    reporter: Any | None = None,
)
```

**Returns:** `ReferenceEnergyWorkflowResult` — Run, typed reference results, convention, and reference-map helpers.

**May raise:** `TypeError`, `ValueError`, `UnsupportedReferenceWorkflowError`, `RuntimeError`

#### `Project.evaluate_energies()` { #project-evaluate-energies }

Evaluate raw energies and optionally derive an explicit quantity.

```python
project.evaluate_energies(
    interfaces: Any | None = None,
    *,
    settings: Any | None = None,
    backend: Any = 'real',
    convention: Any | None = None,
    references: Any | None = None,
    resume: bool = True,
    partial_resume: bool = True,
    on_error: str = 'raise',
    search_name: str | None = None,
    reporter: Any | None = None,
)
```

**Returns:** `EnergyWorkflowResult` — Raw-energy run and results, plus optional thermodynamic run and derived quantities.

**May raise:** `TypeError`, `ValueError`, `RuntimeError`

#### `Project.reference_energy_runs()` { #project-reference-energy-runs }

Return reference-energy workflow runs.

```python
project.reference_energy_runs(*, status: str | None = None, limit: int | None = None)
```

#### `Project.reference_energy_results()` { #project-reference-energy-results }

Return per-interface reference-energy results.

```python
project.reference_energy_results(
    *,
    run: str | None = None,
    status: str | None = None,
    formula: str | None = None,
    reference_kind: str | None = None,
    limit: int = 100000,
)
```

#### `Project.reference_energy_result()` { #project-reference-energy-result }

Return exactly one reference-energy result.

```python
project.reference_energy_result(id_or_uid: str)
```

#### `Project.energy_runs()` { #project-energy-runs }

Return raw-energy workflow runs.

```python
project.energy_runs(*, status: str | None = None, limit: int | None = None)
```

#### `Project.energy_results()` { #project-energy-results }

Return raw total-energy results.

```python
project.energy_results(
    *,
    run: str | None = None,
    prototype: str | None = None,
    status: str | None = None,
    limit: int | None = None,
)
```

#### `Project.energy_result()` { #project-energy-result }

Return exactly one raw total-energy result.

```python
project.energy_result(id_or_uid: str)
```

#### `Project.thermodynamic_runs()` { #project-thermodynamic-runs }

Return thermodynamic-derivation runs.

```python
project.thermodynamic_runs(*, status: str | None = None, limit: int | None = None)
```

#### `Project.thermodynamic_results()` { #project-thermodynamic-results }

Return derived thermodynamic quantities.

```python
project.thermodynamic_results(
    *,
    run: str | None = None,
    prototype: str | None = None,
    status: str | None = None,
    limit: int | None = None,
)
```

#### `Project.thermodynamic_result()` { #project-thermodynamic-result }

Return exactly one derived thermodynamic quantity.

```python
project.thermodynamic_result(id_or_uid: str)
```

#### `Project.relaxation_runs()` { #project-relaxation-runs }

Return structural-relaxation workflow runs.

```python
project.relaxation_runs(*, status: str | None = None, limit: int | None = None)
```

#### `Project.relaxation_results()` { #project-relaxation-results }

Return typed structural-relaxation results.

```python
project.relaxation_results(
    *,
    run: str | None = None,
    prototype: str | None = None,
    status: str | None = None,
    limit: int | None = None,
)
```

#### `Project.relaxation_result()` { #project-relaxation-result }

Return one typed structural-relaxation result.

```python
project.relaxation_result(id_or_uid: str)
```

### Datasets

See [Datasets and campaigns](../../use/datasets-campaigns.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.datasets()` { #project-datasets }

Return saved learning datasets.

```python
project.datasets()
```

**Returns:** `DatasetCollection` — A project-backed collection that retains dataset membership, validation, split, export, and provenance operations.

#### `Project.dataset()` { #project-dataset }

Return exactly one project dataset.

```python
project.dataset(id_or_name: str)
```

#### `Project.dataset_items()` { #project-dataset-items }

Return membership items for one dataset.

```python
project.dataset_items(dataset: str)
```

#### `Project.create_dataset()` { #project-create-dataset }

Create a new dataset or reopen an identical saved dataset.

```python
project.create_dataset(
    name: str,
    items: Any | None = None,
    *,
    settings: Any | None = None,
    description: str | None = None,
    tags: Any | None = None,
)
```

**Returns:** `ProjectDataset` — The saved project dataset.

**May raise:** `TypeError`, `ValueError`, `DatasetIdentityConflictError`

#### `Project.add_dataset_items()` { #project-add-dataset-items }

Normalize and add items under the dataset's saved policy.

```python
project.add_dataset_items(dataset: str, items: Any)
```

#### `Project.validate_dataset()` { #project-validate-dataset }

Validate dataset membership, schema, and provenance.

```python
project.validate_dataset(dataset: str)
```

#### `Project.validate_ml_dataset()` { #project-validate-ml-dataset }

Validate one joined dataset for leakage-safe ML consumption.

```python
project.validate_ml_dataset(dataset: str, *, check_structures: bool = True)
```

**Returns:** `DatasetMLReadinessReport` — Structured errors, warnings, split counts, declaration counts, and readiness status.

**May raise:** `KeyError`, `ValueError`

#### `Project.export_dataset()` { #project-export-dataset }

Atomically export a validated dataset and checksum manifest.

```python
project.export_dataset(
    dataset: str,
    destination: str | Path,
    *,
    manifest_format: str = 'json',
    include_structures: bool = True,
    structure_format: str = 'extxyz',
    overwrite: bool = False,
)
```

### Campaigns

See [Datasets and campaigns](../../use/datasets-campaigns.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.campaigns()` { #project-campaigns }

Return saved campaigns.

```python
project.campaigns()
```

**Returns:** `CampaignCollection` — A project-backed collection containing deterministic campaign specifications and their saved runs.

#### `Project.create_campaign()` { #project-create-campaign }

Create a new campaign or reopen an identical saved campaign.

```python
project.create_campaign(
    *,
    name: str | None = None,
    spec: dict | None = None,
    cases: Any | None = None,
    settings: Any | None = None,
)
```

**Returns:** `ProjectCampaign` — The saved project campaign.

**May raise:** `TypeError`, `ValueError`, `CampaignIdentityConflictError`

#### `Project.run_campaign()` { #project-run-campaign }

Run a campaign synchronously in the current process.

```python
project.run_campaign(
    campaign: Any,
    *,
    resume: bool = True,
    export_root: str | Path | None = None,
    reporter: Any | None = None,
)
```

**Returns:** `CampaignWorkflowResult` — Campaign runs, per-case outcomes, comparison helpers, and reuse status.

**May raise:** `KeyError`, `ValueError`, `RuntimeError`

#### `Project.campaign()` { #project-campaign }

Return exactly one saved campaign.

```python
project.campaign(id_or_name: str)
```

**Returns:** `ProjectCampaign` — The matching campaign with project-bound ``runs`` and ``run`` operations.

**May raise:** `KeyError`, `AmbiguousProjectQueryError`

#### `Project.campaign_run()` { #project-campaign-run }

Return exactly one campaign run.

```python
project.campaign_run(id_or_name: str)
```

#### `Project.campaign_for_dataset()` { #project-campaign-for-dataset }

Return the campaign associated with one saved dataset.

```python
project.campaign_for_dataset(dataset_id_or_uid: str)
```

**Returns:** `ProjectCampaign` — The matching saved campaign.

**May raise:** `KeyError`

#### `Project.campaign_run_for_dataset()` { #project-campaign-run-for-dataset }

Return the campaign run associated with one saved dataset.

```python
project.campaign_run_for_dataset(dataset_id_or_uid: str)
```

**Returns:** `ProjectCampaignRun` — The matching campaign run.

**May raise:** `KeyError`
