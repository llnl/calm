"""Typed scientific inputs for explicit project workflows."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from calm.interface.energy.standalone import InterfacialEnergyResult
    from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult


@dataclass(frozen=True, slots=True)
class LearningSample:
    """Select exact relaxation and energy evidence, without running calculations."""

    relaxation: RelaxationResult
    raw_energy: EnergyResult
    thermodynamic: InterfacialEnergyResult | None = None
