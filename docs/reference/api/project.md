# Snapshot project operations

`calm.open_project(path)` returns a `calm.Project` for optional snapshot persistence.
A new project is permanently geometry-only unless created with
`calm.open_project(path, potential=potential)`. Reopening by path preserves
the original `project.potential`. Save changed content under a new name.
Use `calm.open_project(path, read_only=True)` to inspect an existing project
without creating files or allowing writes. Opening a project is passive.
Standalone scientific operations do not require a project. CALM rejects incompatible
project files without migrating or modifying them.

Searches share identical recipes and surface evidence. Each returned
candidate retains its original search, position, rank and buildability.
The name and all required data are committed together.

```python
import calm

search = calm.search_interfaces(surface_a, surface_b)
with calm.open_project("study.calm") as project:
    project.save(search, name="surface-pair-search")
    reopened = project.load("surface-pair-search")
```

Use [Projects](../../use/projects.md) when named snapshots, campaigns, or
datasets help organize a study.

## Project operations

### Snapshot persistence and lineage

Workflow guidance: [Projects](../../use/projects.md).

| Operation | Purpose |
| --- | --- |
| [`save`](#project-save) | Save a supported scientific snapshot under an immutable exact name. |
| [`load`](#project-load) | Load the typed snapshot bound to an exact saved name. |
| [`names`](#project-names) | List exact saved snapshot names. |
| [`lineage`](#project-lineage) | Trace scientific dependencies and downstream consumers. |
| [`history`](#project-history) | Inspect recorded attempts, settings and outcomes. |
| [`close`](#project-close) | Close project storage. |

### Datasets

Workflow guidance: [Datasets and campaigns](../../use/datasets-campaigns.md).

| Operation | Purpose |
| --- | --- |
| [`create_dataset`](#project-create-dataset) | Create an explicit ordered dataset population. |

### Campaigns

Workflow guidance: [Datasets and campaigns](../../use/datasets-campaigns.md).

| Operation | Purpose |
| --- | --- |
| [`create_campaign`](#project-create-campaign) | Save a typed campaign declaration for synchronous execution. |

## Exact signatures

### Snapshot persistence and lineage

See [Projects](../../use/projects.md) for normal workflow sequencing and
scientific interpretation.

#### `save` { #project-save }

Save a supported scientific snapshot under an immutable exact name.

```text
project.save(obj: ScientificObject, *, name: str) -> None
```

#### `load` { #project-load }

Load the typed snapshot bound to an exact saved name.

```text
project.load(name: str) -> ScientificObject | Campaign | Dataset
```

#### `names` { #project-names }

List exact saved snapshot names.

```text
project.names() -> tuple[str, ...]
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

### Datasets

See [Datasets and campaigns](../../use/datasets-campaigns.md) for normal workflow sequencing and
scientific interpretation.

#### `create_dataset` { #project-create-dataset }

Create an explicit ordered dataset population.

```text
project.create_dataset(name: str, results, *, settings)
```

### Campaigns

See [Datasets and campaigns](../../use/datasets-campaigns.md) for normal workflow sequencing and
scientific interpretation.

#### `create_campaign` { #project-create-campaign }

Save a typed campaign declaration for synchronous execution.

```text
project.create_campaign(*, name: str, cases: Any, settings: Any)
```
