# Project operations

Open or create a project with `calm.open_project(...)`. The returned
`calm.Project` object saves and loads exact scientific snapshots, inspects
their lineage, and manages explicit campaigns and datasets.
{: .calm-lede }

```python
import calm

project = calm.open_project("study.calm")
```

Do not construct `calm.Project` directly. Use `calm.open_project()` so CALM
can initialize and validate the saved project correctly.

Use the [workflow manual](../../use/projects.md) to learn normal sequencing.
For standalone workflows see [materials](../../use/materials.md),
[searches](../../use/searches.md), and [relaxation and energy](../../use/relax-evaluate.md).
Use this page when you already know which operation you need and want its
exact signature, return type, or public exception boundary.

## Open a project

<a id="open-project"></a>

```python
calm.open_project(path: str | Path) -> SnapshotProject
```

An incompatible project format raises `calm.ProjectPersistenceError`. CALM
does not rewrite older project formats in place.

## Operation index

### Project state and reproducibility

Workflow guidance: [Projects](../../use/projects.md).

| Operation | Purpose |
| --- | --- |
| [`Project.save()`](#project-save) | Bind an exact name to a scientific snapshot and its dependencies. |
| [`Project.load()`](#project-load) | Read the typed snapshot bound to an exact name. |
| [`Project.names()`](#project-names) | List saved names in sorted order. |
| [`Project.close()`](#project-close) | Close project storage without invalidating detached results. |

### Queries, artifacts, and lineage

Workflow guidance: [Projects](../../use/projects.md).

| Operation | Purpose |
| --- | --- |
| [`Project.lineage()`](#project-lineage) | Inspect the retained snapshot dependency graph. |

### Datasets

Workflow guidance: [Datasets and campaigns](../../use/datasets-campaigns.md).

| Operation | Purpose |
| --- | --- |
| [`Project.create_dataset()`](#project-create-dataset) | Create a new dataset or reopen an identical saved dataset. |

### Campaigns

Workflow guidance: [Datasets and campaigns](../../use/datasets-campaigns.md).

| Operation | Purpose |
| --- | --- |
| [`Project.create_campaign()`](#project-create-campaign) | Create a new campaign or reopen an identical saved campaign. |

## Exact signatures

### Project state and reproducibility

See [Projects](../../use/projects.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.save()` { #project-save }

Bind an exact name to a scientific snapshot and its dependencies.

```python
project.save(obj: ScientificObject, *, name: str) -> None
```

#### `Project.load()` { #project-load }

Read the typed snapshot bound to an exact name.

```python
project.load(name: str) -> ScientificObject | Campaign | Dataset
```

#### `Project.names()` { #project-names }

List saved names in sorted order.

```python
project.names() -> tuple[str, ...]
```

#### `Project.close()` { #project-close }

Close project storage without invalidating detached results.

```python
project.close() -> None
```

### Queries, artifacts, and lineage

See [Projects](../../use/projects.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.lineage()` { #project-lineage }

Inspect the retained snapshot dependency graph.

```python
project.lineage(obj_or_name: Any) -> LineageSummary
```

### Datasets

See [Datasets and campaigns](../../use/datasets-campaigns.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.create_dataset()` { #project-create-dataset }

Create a new dataset or reopen an identical saved dataset.

```python
project.create_dataset(name: str, results, *, settings)
```

### Campaigns

See [Datasets and campaigns](../../use/datasets-campaigns.md) for normal workflow sequencing and
scientific interpretation.

#### `Project.create_campaign()` { #project-create-campaign }

Create a new campaign or reopen an identical saved campaign.

```python
project.create_campaign(*, name: str, cases: Any, settings: Any)
```
