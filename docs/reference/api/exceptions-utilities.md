# Exceptions and utilities

Catch CALM's public exceptions when an application needs to recover from a
known user-visible condition. File helpers are available from the same
top-level namespace.
{: .calm-lede }

## Package version

`calm.__version__` — Installed CALM version string.

## Public exceptions

| Exception | Meaning | Recovery guidance | Direct bases |
| --- | --- | --- | --- |
| `calm.CalmPublicAPIError` | Base exception for errors intentionally exposed by the CALM public API. | [Public API overview](../public-api.md) | `Exception` |
| `calm.CalmDependencyError` | Report a missing optional dependency required by a requested operation. | [Calculator support](../calculator-support.md); [Calculation troubleshooting](../troubleshooting-calculations.md) | `ImportError`, `CalmPublicAPIError` |
| `calm.CalmNoCandidatesError` | Report that a workflow requiring candidates produced none. | [Searches and candidates](../../use/searches.md); [Geometry troubleshooting](../troubleshooting-geometry.md) | `CalmPublicAPIError` |
| `calm.AmbiguousProjectQueryError` | Report a project query that requires further disambiguation. | [Projects](../../use/projects.md); [Geometry troubleshooting](../troubleshooting-geometry.md) | `CalmPublicAPIError` |
| `calm.SearchIdentityConflictError` | Report reuse of a search name with incompatible scientific inputs. | [Searches and candidates](../../use/searches.md) | `CalmPublicAPIError`, `ValueError` |
| `calm.DatasetIdentityConflictError` | Report reuse of a dataset name with incompatible scientifically defining inputs. | [Datasets and campaigns](../../use/datasets-campaigns.md) | `ValueError` |
| `calm.CampaignIdentityConflictError` | Report reuse of a campaign name with incompatible scientifically defining inputs. | [Datasets and campaigns](../../use/datasets-campaigns.md) | `ValueError` |
| `calm.ProjectPersistenceError` | Report that a project cannot be opened or saved safely. | [Projects](../../use/projects.md); [Geometry troubleshooting](../troubleshooting-geometry.md) | `CalmPublicAPIError` |
| `calm.ProjectReproducibilityError` | Report failure to create or verify a project reproducibility manifest. | [Projects](../../use/projects.md) | `CalmPublicAPIError` |
| `calm.DatasetValidationError` | Report dataset validation failure. | [Datasets and campaigns](../../use/datasets-campaigns.md); [Calculation troubleshooting](../troubleshooting-calculations.md) | `ValueError` |
| `calm.UnsupportedReferenceWorkflowError` | Report a thermodynamic reference workflow that CALM does not implement. | [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md) | `ValueError` |

Catch the narrowest exception that matches the recovery action. Catch
`calm.CalmPublicAPIError` only when one handler genuinely applies to all
CALM workflow errors.

## Structure and file utilities

### `calm.tutorial_structure()` { #tutorial-structure }

Load one package-owned structure used by the CALM tutorials.

```python
calm.tutorial_structure(name: str) -> Atoms
```

**Related workflow:** [Build your first interface](../../learn/first-interface.md)

### `calm.load_structure()` { #load-structure }

Load an atomistic structure from a supported file.

```python
calm.load_structure(
    path: str | Path,
    *,
    index: int | str = 0,
    format: str | None = None,
    validate: bool = True,
    expected_pbc: Optional[Sequence[bool]] = None,
    min_volume: float = 1e-10,
    **kwargs: Any,
) -> Atoms
```

**Related workflow:** [Materials](../../use/materials.md)

### `calm.write_structure()` { #write-structure }

Write an atomistic structure to a supported file.

```python
calm.write_structure(
    path: str | Path,
    atoms: Atoms,
    *,
    format: str | None = None,
    **kwargs: Any,
) -> None
```

**Related workflow:** [Materials](../../use/materials.md)

### `calm.write_json()` { #write-json }

Write JSON data to a file.

```python
calm.write_json(
    path: str | Path,
    obj: Any,
    *,
    indent: int = 2,
    sort_keys: bool = False,
    ensure_ascii: bool = False,
) -> None
```

**Related workflow:** [Projects](../../use/projects.md)
