"""Typed scientific inputs for explicit project workflows."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from calm.interface.energy.standalone import InterfacialEnergyResult
    from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult
    from calm.public.records.datasets import DatasetValidationIssue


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
