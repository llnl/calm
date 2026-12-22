# Exceptions and utilities

| Exception | Meaning | Recovery guidance | Direct bases |
| --- | --- | --- | --- |
| `calm.WorkflowError` | Catch documented CALM workflow failures at an application boundary. | [Public API overview](../public-api.md) | `Exception` |
| `calm.AmbiguousSelectionError` | Raised when more than one result matches an exact selection. | [Geometry troubleshooting](../troubleshooting-geometry.md) | `WorkflowError`, `LookupError` |
| `calm.IncompleteSearchError` | A finite matching domain could not be fully enumerated under the limits. | [Search outcomes](../../use/searches.md#diagnose-an-empty-or-incomplete-search) | `WorkflowError`, `RuntimeError` |
| `calm.ProviderUnavailableError` | Raised when an optional calculator provider is unavailable. | [Calculation troubleshooting](../troubleshooting-calculations.md) | `CalculatorError`, `OptionalDependencyError` |
| `calm.CalculationError` | Raised when a constructed calculator fails during scientific execution. | [Calculation troubleshooting](../troubleshooting-calculations.md) | `CalculatorError`, `WorkflowError`, `RuntimeError` |
| `calm.IncompatibleReferenceError` | Reference evidence does not match the target or convention. | [Energy and reference conventions](../../understand/energetics.md) | `CALMError`, `WorkflowError`, `ValueError` |
| `calm.UnsupportedOperationError` | The operation does not support the requested scientific state or capability. | [Build and refine interfaces](../../use/build-refine.md) | `CALMError`, `WorkflowError`, `ValueError` |
| `calm.ProjectPersistenceError` | Report that a directory-backed project cannot be opened or persisted safely. | [Projects](../../use/projects.md); [Geometry troubleshooting](../troubleshooting-geometry.md) | `CalmPublicAPIError` |
| `calm.UnsupportedReferenceWorkflowError` | Report a thermodynamic reference workflow that CALM does not implement. | [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md) | `UnsupportedOperationError` |

## `__version__` { #--version-- }

Import: `calm.__version__`. Installed CALM version.

## `WorkflowError` { #workflowerror }

Import: `calm.WorkflowError`. Catch documented CALM workflow failures at an application boundary.

## `AmbiguousSelectionError` { #ambiguousselectionerror }

Import: `calm.AmbiguousSelectionError`. Raised when more than one result matches an exact selection.

## `IncompleteSearchError` { #incompletesearcherror }

Import: `calm.IncompleteSearchError`. A finite matching domain could not be fully enumerated under the limits.

Read `settings` and `diagnostic` on the exception.
No partial candidate set is returned.

## `ProviderUnavailableError` { #providerunavailableerror }

Import: `calm.ProviderUnavailableError`. Raised when an optional calculator provider is unavailable.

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

## `read_export_metadata` { #read-export-metadata }

Import: `calm.read_export_metadata`. Read a CALM JSON or YAML export companion.

```text
calm.read_export_metadata(path: str | Path) -> dict[str, Any]
```

**Related workflow:** [Export files](../../use/projects.md#export-files)

## `verify_export` { #verify-export }

Import: `calm.verify_export`. Verify a POSCAR or ordered batch and its metadata against the exact sources.

```text
calm.verify_export(path: str | Path, *, source: Any) -> bool
```

**Related workflow:** [Export files](../../use/projects.md#export-files)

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

**Related workflow:** [Export files](../../use/projects.md#export-files)

Returns absolute paths in output order, followed by companions.
Existing destinations raise `FileExistsError`. Use `metadata="json"` to
[verify file checksums and atom order](../../use/projects.md#check-a-poscar-against-its-saved-build).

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

**Related workflow:** [Check reproducibility](../../use/projects.md#check-reproducibility)

## `set_verbosity` { #set-verbosity }

Import: `calm.set_verbosity`. Set the default console feedback for subsequent CALM operations.

```text
calm.set_verbosity(mode: str) -> None
```

**Related workflow:** [Follow a calculation](../../use/searches.md#follow-a-calculation)

Choose `"quiet"` (default), `"summary"` (outer outcomes) or
`"progress"` (starts and updates). Feedback uses stderr. Invalid modes raise
`ValueError`. Python logging and warnings remain independent.

## `verbosity` { #verbosity }

Import: `calm.verbosity`. Temporarily change console feedback in the current thread and task.

```text
calm.verbosity(mode: str) -> AbstractContextManager[None]
```

**Related workflow:** [Follow a calculation](../../use/searches.md#follow-a-calculation)

`with calm.verbosity("progress"):` overrides the mode locally.
Nested blocks restore it on exit, including exceptions. See `set_verbosity` for valid modes.
