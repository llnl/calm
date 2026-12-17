"""Typed scientific inputs for explicit project workflows."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .api import _TYPE_EXPORTS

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

__all__ = [*_TYPE_EXPORTS,
           "SurfaceGenerationEvidence", "CorrespondenceEvidence", "SearchOrigin", "SearchAudit",
           "SelectionEvidence", "StrainState", "CalculatorEvidence", "OperationEvidence",
           "ScientificObject", "ReferenceSideEvidence"]  # noqa: F822 — lazy aliases


def __getattr__(name: str) -> Any:
    from .api import resolve, resolve_type

    if name in _TYPE_EXPORTS:
        value = resolve_type(name)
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
