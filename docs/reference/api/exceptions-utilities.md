# Exceptions and utilities

| Exception | Meaning | Recovery guidance | Direct bases |
| --- | --- | --- | --- |
| `calm.AmbiguousSelectionError` | Raised when the requested surface selectors match multiple slabs. | [Geometry troubleshooting](../troubleshooting-geometry.md) | `LookupError` |
| `calm.IncompleteSearchError` | A finite matching domain could not be fully enumerated under the limits. | [Geometry troubleshooting](../troubleshooting-geometry.md) | `RuntimeError` |
| `calm.CalculationError` | Raised when a constructed calculator fails during scientific execution. | [Calculation troubleshooting](../troubleshooting-calculations.md) | `CalculatorError`, `RuntimeError` |
| `calm.IncompatibleReferenceError` | Reference evidence does not match the target or convention. | [Energy and reference conventions](../../understand/energetics.md) | `CALMError`, `ValueError` |
| `calm.UnsupportedOperationError` | The operation does not support the requested scientific state or capability. | [Build and refine interfaces](../../use/build-refine.md) | `CALMError`, `ValueError` |
| `calm.ProjectPersistenceError` | Report that a directory-backed project cannot be opened or persisted safely. | [Projects](../../use/projects.md); [Geometry troubleshooting](../troubleshooting-geometry.md) | `CalmPublicAPIError` |
| `calm.UnsupportedReferenceWorkflowError` | Report a thermodynamic reference workflow that CALM does not implement. | [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md) | `UnsupportedOperationError` |
| `calm.DatasetIdentityConflictError` | Reject conflicting deterministic project declarations. | [Datasets and campaigns](../../use/datasets-campaigns.md) | `CALMError`, `ValueError` |
| `calm.CampaignIdentityConflictError` | Reject conflicting deterministic project declarations. | [Datasets and campaigns](../../use/datasets-campaigns.md) | `CALMError`, `ValueError` |

## `__version__` { #--version-- }

Import: `calm.__version__`. Installed CALM version.

## `AmbiguousSelectionError` { #ambiguousselectionerror }

Import: `calm.AmbiguousSelectionError`. Raised when the requested surface selectors match multiple slabs.

## `IncompleteSearchError` { #incompletesearcherror }

Import: `calm.IncompleteSearchError`. A finite matching domain could not be fully enumerated under the limits.

## `CalculationError` { #calculationerror }

Import: `calm.CalculationError`. Raised when a constructed calculator fails during scientific execution.

## `IncompatibleReferenceError` { #incompatiblereferenceerror }

Import: `calm.IncompatibleReferenceError`. Reference evidence does not match the target or convention.

## `UnsupportedOperationError` { #unsupportedoperationerror }

Import: `calm.UnsupportedOperationError`. The operation does not support the requested scientific state or capability.

## `ProjectPersistenceError` { #projectpersistenceerror }

Import: `calm.ProjectPersistenceError`. Report that a project cannot be opened or saved safely.

## `UnsupportedReferenceWorkflowError` { #unsupportedreferenceworkflowerror }

Import: `calm.UnsupportedReferenceWorkflowError`. Report a thermodynamic reference workflow that CALM does not implement.

## `tutorial_structure` { #tutorial-structure }

Import: `calm.tutorial_structure`. Load one package-owned structure used by the public tutorials.

```text
calm.tutorial_structure(name: str) -> Atoms
```

**Related workflow:** [Build your first interface](../../learn/first-interface.md)

## `export` { #export }

Import: `calm.export`. Write structures, figures and CSV tables with optional metadata and project tracking.

```text
calm.export(
    value: Any,
    path: str | Path,
    *,
    metadata: str | None = None,
    per_member: bool = False,
    track_in: Any = None,
) -> tuple[Path, ...]
```

## `verify_manifest` { #verify-manifest }

Import: `calm.verify_manifest`. Check a manifest against local software, calculator settings and file checksums.

```text
calm.verify_manifest(
    path: str | Path,
    *,
    potential: Potential | None = None,
    remap: Mapping | None = None,
) -> dict[str, Any]
```

## `prepare_batch` { #prepare-batch }

Import: `calm.prepare_batch`. Freeze scientific inputs and settings for independent jobs.

```text
calm.prepare_batch(
    directory: str | Path,
    items: Iterable[Any],
    *,
    operation: str,
    jobs: int = 1,
    settings: BuildSettings | RelaxSettings | EnergySettings | None = None,
    potential: Potential | None = None,
    retention: str = 'final',
    requires: Mapping[int, Iterable[int]] | None = None,
) -> Path
```

## `run_job` { #run-job }

Import: `calm.run_job`. Run one job with incremental checkpoints and no project connection.

```text
calm.run_job(
    plan: str | Path,
    job: int,
    *,
    checkpoint: str = 'periodic',
    every: int = 20,
    seconds: float = 30.0,
    output_directory: str | Path | None = None,
    scratch: str | Path | None = None,
) -> dict
```

## `batch_status` { #batch-status }

Import: `calm.batch_status`. Inspect verified job outcomes and incomplete checkpoints.

```text
calm.batch_status(
    plan: str | Path,
    *,
    output_directory: str | Path | None = None,
    jobs: Iterable[int] | None = None,
) -> dict
```

## `restart_batch` { #restart-batch }

Import: `calm.restart_batch`. Prepare a new plan for missing, interrupted or explicitly selected work.

```text
calm.restart_batch(
    plan: str | Path,
    *,
    statuses: Iterable[str] = ('missing', 'interrupted'),
    indices: Iterable[int] | None = None,
    reason: str | None = None,
    output_directory: str | Path | None = None,
) -> Path | None
```

## `DatasetIdentityConflictError` { #datasetidentityconflicterror }

Import: `calm.DatasetIdentityConflictError`. Reject conflicting deterministic project declarations.

## `CampaignIdentityConflictError` { #campaignidentityconflicterror }

Import: `calm.CampaignIdentityConflictError`. Reject conflicting deterministic project declarations.
