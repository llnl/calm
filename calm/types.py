"""Typed scientific inputs for explicit project workflows."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING
from typing import Any

from .api import _TYPE_EXPORTS

if TYPE_CHECKING:
    from calm.interface.energy.standalone import InterfacialEnergyResult
    from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult


@dataclass(frozen=True)
class DatasetValidationIssue:
    """A structured diagnostic tied to a dataset member when applicable."""

    code: str
    message: str
    item_uid_full: str | None = None
    dataset_index: int | None = None
    severity: str = "error"

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code, "message": self.message,
            "item_uid_full": self.item_uid_full, "dataset_index": self.dataset_index,
            "severity": self.severity,
        }


@dataclass(frozen=True, slots=True)
class LearningSample:
    """Select exact relaxation and energy evidence, without running calculations."""

    relaxation: RelaxationResult
    raw_energy: EnergyResult
    thermodynamic: InterfacialEnergyResult | None = None


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """Detached dataset validation and realized partition counts."""

    valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    n_requested: int
    n_included: int
    n_excluded: int
    n_duplicates: int
    content_fingerprint: str
    split_counts: Mapping[str, int] | None = None
    group_counts: Mapping[str, int] | None = None
    n_valid: int = 0
    issues: tuple[DatasetValidationIssue, ...] = ()

    @property
    def ok(self) -> bool:
        return self.valid

    def __post_init__(self) -> None:
        for name in ("split_counts", "group_counts"):
            counts = getattr(self, name)
            if counts is not None:
                object.__setattr__(self, name, MappingProxyType(dict(counts)))

    def raise_for_errors(self) -> None:
        if not self.valid:
            raise ValueError("Dataset validation failed: " + "; ".join(self.errors))


# These accepted evidence values are mapping projections, not constructible
# scientific objects. Their keys and meaning are owned by the producing object.
SurfaceGenerationEvidence = Mapping[str, Any]
CorrespondenceEvidence = Mapping[str, Any]
SearchOrigin = Mapping[str, Any]
SearchAudit = Mapping[str, Any]
SelectionEvidence = Mapping[str, Any]
StrainState = Mapping[str, Any]
CalculatorEvidence = Mapping[str, Any]
OperationEvidence = Mapping[str, Any]

_SCIENTIFIC_NAMES = (
    "Material", "BulkOptimizationResult", "Surface", "SurfaceCollection", "InterfaceCandidate",
    "InterfaceSearchResult", "CandidateCollection", "Interface", "StrainPartitionScan",
    "RegistrySearchResult", "RelaxationResult", "EnergyResult", "ReferenceEnergySet",
    "InterfacialEnergyResult",
)

__all__ = ["LearningSample", "ValidationReport", *_TYPE_EXPORTS,
           "SurfaceGenerationEvidence", "CorrespondenceEvidence", "SearchOrigin", "SearchAudit",
           "SelectionEvidence", "StrainState", "CalculatorEvidence", "OperationEvidence",
           "ScientificObject", "ReferenceSideEvidence"]  # noqa: F822 — lazy aliases


def __getattr__(name: str) -> Any:
    from importlib import import_module

    from .api import resolve

    if name in _TYPE_EXPORTS:
        owner, attribute = _TYPE_EXPORTS[name]
        value = getattr(import_module(owner), attribute)
    elif name == "ScientificObject":
        from functools import reduce
        from operator import or_

        value = reduce(or_, map(resolve, _SCIENTIFIC_NAMES))
    elif name == "ReferenceSideEvidence":
        value = resolve("StrainedBulkReference") | resolve("SurfaceReference")
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
