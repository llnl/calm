# Snapshot project operations

## `open_project` { #open-project }

Import: `calm.open_project`. Create a local study or reopen its saved calculations.

```text
calm.open_project(
    path: str | Path,
    *,
    potential: Potential | None = None,
    read_only: bool = False,
    create: bool = True,
    retention: str = 'final',
    trajectory_directory: str | Path | None = None,
) -> Project
```

`calm.open_project(path)` returns a `calm.Project` for optional snapshot persistence.
A new project is permanently geometry-only unless created with
`calm.open_project(path, potential=potential)`. Reopening by path preserves
the original `project.potential`. Save changed content under a new name.
Use `calm.open_project(path, read_only=True)` to inspect an existing project
without creating files or allowing writes. Opening a project is passive.
Standalone scientific operations do not require a project. CALM rejects incompatible
project files without migrating or modifying them.

A missing read-only project raises `FileNotFoundError`. A conflicting
potential or a write through a read-only project raises `calm.ProjectPersistenceError`.
For [an exact round trip](../../use/projects.md#recover-the-match-used-in-a-build),
compare the loaded build’s candidate with its saved search by `occurrence_id`.

Searches share identical recipes and surface evidence. Each returned
candidate retains its original search, position, rank and buildability.
The name and all required data are saved together. This example uses
the [two selected slabs](../../learn/first-interface.md#choose-which-planes-touch) from the first lesson.

```python
import calm

search = calm.search_interfaces(surface_a, surface_b)
with calm.open_project("study.calm") as project:
    project.save(search, name="surface-pair-search")
with calm.open_project("study.calm", read_only=True) as reader:
    reopened = reader.load("surface-pair-search")
```

Use [Projects](../../use/projects.md) to organize saved results and selections.

## Exploring a saved project

Start with `project.summary()`. The domain inventories return a live
`Inventory`. Use `count()` for its size or `page(offset=0, limit=20)` for
a detached page of 1 to 200 requested rows. A page supports indexing,
`has_more`, `to_rows()` and optional `to_dataframe()`. Each `InventoryEntry`
has a descriptive label, names, a variant count and scientific details.
Use `project.load(entry)` on an exact row. For several variants, first
use `inventory.expand(entry).page()` to choose one.

Visibility is `all`, `named` or `unnamed`.
Use the open project to request pages. A stale inventory raises
`ProjectPersistenceError`. Request a fresh inventory after a write.

### Scientific queries

Chain these methods on a live inventory. Each returns a new inventory.
See [Query a study](../../use/projects.md#query-a-study) for fields, units,
Boolean conditions and provenance examples.

| Method | Meaning |
| --- | --- |
| `where(field, operator, value=None, *, unit=None)` | Require a condition or pass one nested Boolean tuple. Ranges include both endpoints. |
| `aggregate(field, function)` | Use one candidate minimum or maximum across matching occurrences. Choose `min` or `max` before filtering or sorting contextual fields. |
| `order_by(field, *, descending=False, across_groups=False)` | Append a stable sort key. Energy values stay in compatible groups by default. |
| `group_by(*fields)` | Keep individual rows together with group keys and sizes. |
| `limit(count)` | Apply one positive cap across the ordered population. |
| `refresh()` | Start a fresh view with the same criteria. |

Use `project.save(inventory, name=...)` in its originating project to
retain the versioned criteria and explicit scope. Saving does not copy
matches. `project.load(name)` returns a new inventory, evaluated on its
first count or page. See [Save and reopen a query](../../use/projects.md#save-and-reopen-a-query).

### Saved membership

Use `project.create_selection(name, source)` to save a fixed selection.
Pass an inventory or a nonempty ordered iterable of exact entries from
one inventory family in this project. An inventory includes every row
up to its query limit. Pass `dynamic=True` with an inventory to allow
explicit refresh. See [Save a fixed or dynamic selection](../../use/projects.md#save-a-fixed-or-dynamic-selection).

For a dynamic selection, `selection.refresh(name=...)` evaluates the
query in the open, writable project and returns a saved selection.
Changed membership requires a new name. Unchanged membership reuses
the same snapshot. A fixed selection raises `ValueError` on refresh.

Loading a named selection returns the saved positions, including repeats.
Use `selection.count()` and `selection.page(offset=0, limit=20)` to inspect
them. Load an exact row with `project.load(row)`. The zero-based
`selection_position` in its details is independent of the search ordinal.
Use `selection.history()` for the snapshots leading to this membership.
`selection.diff(earlier)` reports added positions in the new snapshot,
removed positions in the earlier one and moves as pairs of old and new
positions. Repeated entries are matched in their original order.

### Project cleanup

Use [a read-only preview](../../use/projects.md#review-and-reclaim-project-space)
to inspect `space`, `affected`, `protected` and `blocked` before confirming.
An empty name list requests compaction only. Retirement is permanent.
Check the result's `reclaimed_bytes` and `compaction_error` after confirmation.

## Project operations

### Snapshot persistence and lineage

Workflow guidance: [Projects](../../use/projects.md).

| Operation | Purpose |
| --- | --- |
| [`save`](#project-save) | Bind an immutable name to a scientific snapshot or a query definition. |
| [`load`](#project-load) | Reopen a query or selection by name, or load a scientific snapshot by name or exact entry. |
| [`names`](#project-names) | List saved names in sorted order. |
| [`require`](#project-require) | Check that all prerequisite names are present. |
| [`orientations`](#project-orientations) | Extend a study of ordered Miller pairs using individual search snapshots. |
| [`preview_cleanup`](#project-preview-cleanup) | Inspect storage, protected references and potential savings before cleanup. |
| [`apply_cleanup`](#project-apply-cleanup) | Confirm a cleanup preview, retire its names and compact the database. |
| [`export_manifest`](#project-export-manifest) | Write reproducibility evidence for a selected result or a full project. |
| [`record`](#project-record) | Record attempts and software evidence during explicit standalone calls. |
| [`check_reuse`](#project-check-reuse) | Check a named calculation and its source attempt without running or recording work. |
| [`calculate`](#project-calculate) | Run a bulk or interface calculation with optional verified reuse. |
| [`lineage`](#project-lineage) | Trace scientific dependencies and downstream consumers. |
| [`history`](#project-history) | Inspect recorded attempts, settings and outcomes. |
| [`close`](#project-close) | Close project storage. |

### Project discovery

Workflow guidance: [Projects](../../use/projects.md).

| Operation | Purpose |
| --- | --- |
| [`compare_searches`](#project-compare-searches) | Compare complete saved searches in a declared order. |
| [`plan_refinement`](#project-plan-refinement) | Preview ordered occurrences, settings and registry seeds without calculations. |
| [`revise_refinement`](#project-revise-refinement) | Preview a successor with changed relaxation settings for selected positions. |
| [`progress`](#project-progress) | Check refinement checkpoints against a fixed plan and count outstanding positions. |
| [`summary`](#project-summary) | Count scientific identities, occurrences, queries, selection snapshots and recorded outcomes. |
| [`materials`](#project-materials) | Browse source and optimized materials by formula and state. |
| [`surfaces`](#project-surfaces) | Find surfaces by material, Miller indices and termination labels. |
| [`searches`](#project-searches) | Inspect ordered surface pairs and search population sizes. |
| [`candidates`](#project-candidates) | Inspect unique candidates or exact occurrences in search order. |
| [`structures`](#project-structures) | Find built and relaxed interfaces by surface and stage. |
| [`results`](#project-results) | Browse saved calculation results and available status. |
| [`create_selection`](#project-create-selection) | Save ordered inventory rows as a fixed or dynamic selection. |

## Exact signatures

### Snapshot persistence and lineage

See [Projects](../../use/projects.md) for normal workflow sequencing and
scientific interpretation.

#### `save` { #project-save }

Bind an immutable name to a scientific snapshot or a query definition.

```text
project.save(
    obj: ScientificObject | Inventory | refinement.RefinementPlan,
    *,
    name: str,
) -> None
```

#### `load` { #project-load }

Reopen a query or selection by name, or load a scientific snapshot by name or exact entry.

```text
project.load(
    name: str | InventoryEntry,
) -> ScientificObject | Inventory | Selection | refinement.RefinementPlan
```

#### `names` { #project-names }

List saved names in sorted order.

```text
project.names() -> tuple[str, ...]
```

#### `require` { #project-require }

Check that all prerequisite names are present.

```text
project.require(*names: str) -> None
```

#### `orientations` { #project-orientations }

Extend a study of ordered Miller pairs using individual search snapshots.

```text
project.orientations(
    name: str,
    material_a = None,
    material_b = None,
    *,
    layers: int | None = None,
    thickness: float | None = None,
    settings = None,
    search_names = None,
) -> OrientationStudy
```

#### `preview_cleanup` { #project-preview-cleanup }

Inspect storage, protected references and potential savings before cleanup.

```text
project.preview_cleanup(*, names: Iterable[str] = ()) -> cleanup.CleanupPreview
```

**Returns:** `CleanupPreview` — Requested names, protected references, affected counts and estimated bytes by category.

**May raise:** `KeyError`, `ProjectPersistenceError`

#### `apply_cleanup` { #project-apply-cleanup }

Confirm a cleanup preview, retire its names and compact the database.

```text
project.apply_cleanup(preview: cleanup.CleanupPreview) -> cleanup.CleanupResult
```

**Returns:** `CleanupResult` — Retired names, database sizes and net bytes reclaimed.

**May raise:** `ValueError`, `ProjectPersistenceError`

#### `export_manifest` { #project-export-manifest }

Write reproducibility evidence for a selected result or a full project.

```text
project.export_manifest(path: str | Path, *, result: str | InventoryEntry | None = None) -> Path
```

**Returns:** `Path` — Absolute path of the completed manifest.

**May raise:** `FileExistsError`, `ValueError`, `ProjectPersistenceError`

#### `record` { #project-record }

Record attempts and software evidence during explicit standalone calls.

```text
project.record()
```

#### `check_reuse` { #project-check-reuse }

Check a named calculation and its source attempt without running or recording work.

```text
project.check_reuse(
    source: Any,
    *,
    operation: str,
    name: str,
    settings: Any = None,
    retention: str | None = None,
) -> dict[str, Any]
```

#### `calculate` { #project-calculate }

Run a bulk or interface calculation with optional verified reuse.

```text
project.calculate(
    interface: Any,
    *,
    operation: str = 'evaluate_energy',
    settings: Any = None,
    reuse: bool = False,
    retention: str | None = None,
    name: str | None = None,
    accept_unverified: str | None = None,
) -> Any
```

#### `lineage` { #project-lineage }

Trace scientific dependencies and downstream consumers.

```text
project.lineage(obj_or_name: Any, *, direction: str = 'both') -> LineageSummary
```

#### `history` { #project-history }

Inspect recorded attempts, settings and outcomes.

```text
project.history(obj_or_name: Any = None, *, direction: str = 'both') -> tuple[dict, ...]
```

#### `close` { #project-close }

Close project storage.

```text
project.close() -> None
```

### Project discovery

See [Projects](../../use/projects.md) for normal workflow sequencing and
scientific interpretation.

#### `compare_searches` { #project-compare-searches }

Compare complete saved searches in a declared order.

```text
project.compare_searches(names) -> SearchComparison
```

#### `plan_refinement` { #project-plan-refinement }

Preview ordered occurrences, settings and registry seeds without calculations.

```text
project.plan_refinement(
    picks,
    *,
    build,
    scan,
    registry,
    relaxation,
    labels = None,
) -> refinement.RefinementPlan
```

#### `revise_refinement` { #project-revise-refinement }

Preview a successor with changed relaxation settings for selected positions.

```text
project.revise_refinement(plan, *, positions, relaxation) -> refinement.RefinementPlan
```

#### `progress` { #project-progress }

Check refinement checkpoints against a fixed plan and count outstanding positions.

```text
project.progress(plan = None, *, include_results: bool = False) -> dict[str, Any]
```

#### `summary` { #project-summary }

Count scientific identities, occurrences, queries, selection snapshots and recorded outcomes.

```text
project.summary() -> dict[str, Any]
```

#### `materials` { #project-materials }

Browse source and optimized materials by formula and state.

```text
project.materials(*, visibility: str = 'all') -> Inventory
```

#### `surfaces` { #project-surfaces }

Find surfaces by material, Miller indices and termination labels.

```text
project.surfaces(
    *,
    material: str | InventoryEntry | None = None,
    miller: tuple[int, int, int] | None = None,
    termination_top: str | None = None,
    termination_bottom: str | None = None,
    visibility: str = 'all',
) -> Inventory
```

#### `searches` { #project-searches }

Inspect ordered surface pairs and search population sizes.

```text
project.searches(
    *,
    surface: str | InventoryEntry | None = None,
    visibility: str = 'all',
) -> Inventory
```

#### `candidates` { #project-candidates }

Inspect unique candidates or exact occurrences in search order.

```text
project.candidates(
    *,
    search: str | InventoryEntry | None = None,
    occurrences: bool = False,
    visibility: str = 'all',
) -> Inventory
```

#### `structures` { #project-structures }

Find built and relaxed interfaces by surface and stage.

```text
project.structures(
    *,
    surface: str | InventoryEntry | None = None,
    stage: str | None = None,
    visibility: str = 'all',
) -> Inventory
```

#### `results` { #project-results }

Browse saved calculation results and available status.

```text
project.results(*, visibility: str = 'all') -> Inventory
```

#### `create_selection` { #project-create-selection }

Save ordered inventory rows as a fixed or dynamic selection.

```text
project.create_selection(
    name: str,
    source: Inventory | Iterable[InventoryEntry],
    *,
    dynamic: bool = False,
) -> Selection
```

**Returns:** `Selection` — The saved membership. Loading it never reruns the query.

**May raise:** `TypeError`, `ValueError`, `ProjectPersistenceError`
