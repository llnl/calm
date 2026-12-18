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

## `set_verbosity` { #set-verbosity }

Import: `calm.set_verbosity`. Set the default console feedback for subsequent CALM operations.

```text
calm.set_verbosity(mode: str) -> None
```

**Related workflow:** [Follow a calculation](../../use/searches.md#follow-a-calculation)

Choose `"quiet"` (initial default), `"summary"` (one outcome per outer
operation) or `"progress"` (also show starts and sparse updates). Feedback
goes to standard error. Returns `None`. Invalid modes raise `ValueError`.
Python logging, warnings and project settings are independent.

## `verbosity` { #verbosity }

Import: `calm.verbosity`. Temporarily change console feedback in the current thread and task.

```text
calm.verbosity(mode: str) -> AbstractContextManager[None]
```

**Related workflow:** [Follow a calculation](../../use/searches.md#follow-a-calculation)

Use `with calm.verbosity("progress"):` to override the current setting
within one block. Accepts the same three modes as `set_verbosity`. Invalid
modes raise `ValueError`. Nested scopes restore the previous mode on exit,
including exceptional exit. The override stays in the calling thread and task.
