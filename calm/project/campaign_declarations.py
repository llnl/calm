"""Immutable campaign input declarations and static preflight validation.

Execution and checkpoint lifecycle are intentionally provided by later campaign
milestones; this module owns declarations and deterministic preflight only.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from calm.public.inputs.potentials import Potential
from calm.public.inputs.settings import (
    BuildSettings, EnergyConvention, EnergySettings, ReferenceEnergySettings,
    RegistrySettings, RelaxSettings, SearchSettings, StrainPartitionSettings,
)

_STAGES = ("search", "build", "refine", "relax", "energy")
_BUILD_METRICS = frozenset({"score", "n_atoms_estimate", "max_principal_strain", "strain_norm", "d_cell", "d_area", "d_shape", "rank"})


@dataclass(frozen=True)
class CampaignBuildSelection:
    mode: str
    n: int | None = None
    by: str = "score"
    occurrence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "occurrence_ids", tuple(self.occurrence_ids))
        if self.mode not in {"pareto_top", "top", "explicit"}:
            raise ValueError("Build selection mode must be pareto_top, top, or explicit.")
        if self.mode in {"pareto_top", "top"}:
            if isinstance(self.n, bool) or not isinstance(self.n, int) or self.n < 1:
                raise ValueError("Top build selection requires a positive integer n.")
            if self.occurrence_ids:
                raise ValueError("Top build selection cannot declare occurrence IDs.")
            if self.by not in _BUILD_METRICS:
                raise ValueError(f"Unsupported candidate ranking metric {self.by!r}.")
        elif self.n is not None or self.by != "score" or not self.occurrence_ids:
            raise ValueError("Explicit build selection requires occurrence IDs, n=None, and default by='score'.")
        if self.mode == "explicit" and (len(set(self.occurrence_ids)) != len(self.occurrence_ids) or any(
            not isinstance(item, str) or not item for item in self.occurrence_ids
        )):
            raise ValueError("Explicit occurrence IDs must be nonempty and unique.")

    def to_dict(self) -> dict[str, Any]:
        return {"mode": self.mode, "n": self.n, "by": self.by, "occurrence_ids": list(self.occurrence_ids)}


@dataclass(frozen=True)
class CampaignCase:
    name: str
    surface_a: Any
    surface_b: Any
    dimensions: Mapping[str, str] = field(default_factory=dict)
    initial_search: Any | None = None
    initial_interfaces: tuple[Any, ...] = ()
    initial_relaxations: tuple[Any, ...] = ()
    search_settings: SearchSettings | None = None
    build_selection: CampaignBuildSelection | None = None
    build_settings: BuildSettings | None = None
    strain_settings: StrainPartitionSettings | None = None
    registry_settings: RegistrySettings | None = None
    strain_convention: EnergyConvention | None = None
    relax_settings: RelaxSettings | None = None
    potential: Potential | None = None
    energy_settings: EnergySettings | None = None
    energy_convention: EnergyConvention | None = None
    reference_settings: ReferenceEnergySettings | None = None
    surface_relaxation: RelaxSettings | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.surface_a, str):
            from calm.slab.surface import Surface
            if not isinstance(self.surface_a, Surface):
                raise TypeError("CampaignCase surface_a must be Surface or exact saved name.")
        if not isinstance(self.surface_b, str):
            from calm.slab.surface import Surface
            if not isinstance(self.surface_b, Surface):
                raise TypeError("CampaignCase surface_b must be Surface or exact saved name.")
        object.__setattr__(self, "initial_interfaces", tuple(self.initial_interfaces))
        object.__setattr__(self, "initial_relaxations", tuple(self.initial_relaxations))
        object.__setattr__(self, "dimensions", MappingProxyType(dict(self.dimensions)))
        self.validate()

    def validate(self) -> None:
        if not isinstance(self.name, str) or not self.name or self.name != self.name.strip():
            raise ValueError("CampaignCase name must be nonempty and exact.")
        from calm.slab.surface import Surface
        for field_name in ("surface_a", "surface_b"):
            value = getattr(self, field_name)
            if not isinstance(value, (Surface, str)):
                raise TypeError(f"CampaignCase {field_name} must be a Surface or exact saved name.")
            if isinstance(value, str) and (not value or value != value.strip()):
                raise ValueError(f"CampaignCase {field_name} must be an exact saved name.")
        for key, value in self.dimensions.items():
            if not isinstance(key, str) or not key or key != key.strip() or not isinstance(value, str) or not value.strip():
                raise ValueError("Campaign dimensions must contain nonempty string keys and values.")
        for name, value, cls in (
            ("search_settings", self.search_settings, SearchSettings),
            ("build_selection", self.build_selection, CampaignBuildSelection),
            ("build_settings", self.build_settings, BuildSettings),
            ("strain_settings", self.strain_settings, StrainPartitionSettings),
            ("registry_settings", self.registry_settings, RegistrySettings),
            ("strain_convention", self.strain_convention, EnergyConvention),
            ("relax_settings", self.relax_settings, RelaxSettings),
            ("potential", self.potential, Potential),
            ("energy_settings", self.energy_settings, EnergySettings),
            ("energy_convention", self.energy_convention, EnergyConvention),
            ("reference_settings", self.reference_settings, ReferenceEnergySettings),
            ("surface_relaxation", self.surface_relaxation, RelaxSettings),
        ):
            if value is not None and not isinstance(value, cls):
                raise TypeError(f"CampaignCase {name} must be {cls.__name__}.")
            if value is not None and callable(getattr(value, "validate", None)) and not isinstance(value, Potential):
                value.validate()
        if self.strain_settings is not None and self.strain_settings.resolve_metric() == "gamma_eV_per_A2" and self.strain_convention is None:
            raise ValueError("Case gamma strain settings require strain_convention.")
        if self.energy_convention is None and self.reference_settings is not None:
            raise ValueError("reference_settings requires energy_convention.")
        if self.initial_interfaces and self.initial_search is not None and self.build_selection is not None:
            raise ValueError("A case cannot combine explicit initial_interfaces with initial_search build inputs.")
        if self.build_selection is not None and self.build_settings is None:
            # Selection may be declared at case level while construction uses
            # campaign-wide BuildSettings; None is an inherit marker.
            pass


@dataclass(frozen=True)
class CampaignSettings:
    stages: tuple[str, ...]
    search_settings: SearchSettings = field(default_factory=SearchSettings)
    build_selection: CampaignBuildSelection | None = None
    build_settings: BuildSettings = field(default_factory=BuildSettings)
    strain_settings: StrainPartitionSettings | None = None
    registry_settings: RegistrySettings | None = None
    strain_convention: EnergyConvention | None = None
    relax_settings: RelaxSettings = field(default_factory=RelaxSettings)
    potential: Potential | None = None
    energy_settings: EnergySettings = field(default_factory=EnergySettings)
    energy_convention: EnergyConvention | None = None
    reference_settings: ReferenceEnergySettings | None = None
    surface_relaxation: RelaxSettings | None = None
    on_error: str = "record"
    enabled_stages: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "stages", tuple(self.stages))
        object.__setattr__(self, "enabled_stages", tuple(self.enabled_stages))
        self.validate()

    def validate(self) -> None:
        if not self.stages or any(stage not in _STAGES for stage in self.stages):
            raise ValueError(f"Campaign stages must be a nonempty subset/order of {_STAGES}.")
        if tuple(stage for stage in _STAGES if stage in self.stages) != self.stages:
            raise ValueError("Campaign stages must follow the canonical order: " + ", ".join(_STAGES) + ".")
        if len(set(self.stages)) != len(self.stages):
            raise ValueError("Campaign stages cannot repeat.")
        for value, cls, name in (
            (self.search_settings, SearchSettings, "search_settings"),
            (self.build_settings, BuildSettings, "build_settings"),
            (self.strain_settings, StrainPartitionSettings, "strain_settings"),
            (self.registry_settings, RegistrySettings, "registry_settings"),
            (self.strain_convention, EnergyConvention, "strain_convention"),
            (self.relax_settings, RelaxSettings, "relax_settings"),
            (self.potential, Potential, "potential"),
            (self.energy_settings, EnergySettings, "energy_settings"),
            (self.energy_convention, EnergyConvention, "energy_convention"),
            (self.reference_settings, ReferenceEnergySettings, "reference_settings"),
            (self.surface_relaxation, RelaxSettings, "surface_relaxation"),
        ):
            if value is not None:
                _validate_setting(value, cls, name, validate_value=not isinstance(value, Potential))
        if self.build_selection is not None and not isinstance(self.build_selection, CampaignBuildSelection):
            raise TypeError("build_selection must be CampaignBuildSelection.")
        if "build" in self.stages and self.build_selection is None:
            raise ValueError("The build stage requires explicit build_selection.")
        if "refine" in self.stages:
            if self.strain_settings is None and self.registry_settings is None:
                raise ValueError("Refine stage requires strain_settings and/or registry_settings.")
            if self.strain_settings and self.strain_settings.resolve_metric() == "gamma_eV_per_A2" and self.strain_convention is None:
                raise ValueError("Gamma strain refinement requires strain_convention.")
        elif self.strain_settings is not None or self.registry_settings is not None or self.strain_convention is not None:
            raise ValueError("Refinement controls are unused without the refine stage.")
        if "energy" not in self.stages and any(x is not None for x in (self.energy_convention, self.reference_settings, self.surface_relaxation)):
            raise ValueError("Energy convention/reference controls require the energy stage.")
        if not isinstance(self.potential, (Potential, type(None))):
            raise TypeError("CampaignSettings.potential must be a Potential specification or None.")
        if any(stage in self.stages for stage in ("refine", "relax", "energy")) and self.potential is None:
            raise ValueError("Calculator-backed campaign stages require a Potential specification.")
        if self.on_error not in {"raise", "record", "skip"}:
            raise ValueError("on_error must be 'raise', 'record', or 'skip'.")
        active = set(self.enabled_stages or self.stages)
        if "search" not in active and self.search_settings != SearchSettings():
            raise ValueError("Nondefault search_settings are unused without the search stage.")
        if not self.enabled_stages and "build" not in self.stages:
            if self.build_selection is not None:
                raise ValueError("build_selection requires the build stage.")
            if self.build_settings != BuildSettings():
                raise ValueError("Nondefault build_settings are unused without the build stage.")
        if not self.enabled_stages and "refine" not in self.stages:
            if self.strain_settings is not None or self.registry_settings is not None or self.strain_convention is not None:
                raise ValueError("Refinement controls require the refine stage.")
        if not self.enabled_stages and "relax" not in self.stages and self.relax_settings != RelaxSettings():
            raise ValueError("Nondefault relax_settings are unused without the relax stage.")
        if not self.enabled_stages and "energy" not in self.stages and self.energy_settings != EnergySettings():
            raise ValueError("Nondefault energy_settings are unused without the energy stage.")
        if self.energy_convention is None and self.reference_settings is not None:
            raise ValueError("reference_settings requires energy_convention.")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {key: _value_dict(value) for key, value in vars(self).items()}


def _validate_setting(value: Any, cls: type, name: str = "setting", *, validate_value: bool = True) -> None:
    if not isinstance(value, cls):
        raise TypeError(f"{name} must be {cls.__name__}.")
    validate = getattr(value, "validate", None)
    if validate_value and callable(validate):
        validate()


def _value_dict(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, CampaignBuildSelection):
        return value.to_dict()
    if isinstance(value, Potential):
        return value.to_spec()
    if isinstance(value, ReferenceEnergySettings) and value.reference_evidence is not None:
        from calm.interface.energy.standalone import ManualReferenceEvidence
        from calm.project.storage.codecs import _encode_manual_evidence

        if not isinstance(value.reference_evidence, ManualReferenceEvidence):
            raise TypeError("reference_evidence must be ManualReferenceEvidence.")
        return {**value.to_dict(), "reference_evidence": _encode_manual_evidence(value.reference_evidence)}
    if isinstance(value, tuple):
        return list(value)
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return to_dict()
    return value


def effective_settings_for_case(case: CampaignCase, base: CampaignSettings) -> CampaignSettings:
    """Apply typed non-None case controls as whole-value overrides."""
    from dataclasses import replace
    names = (
        "search_settings", "build_selection", "build_settings", "strain_settings",
        "registry_settings", "strain_convention", "relax_settings", "potential",
        "energy_settings", "energy_convention", "reference_settings", "surface_relaxation",
    )
    overrides = {name: getattr(case, name) for name in names if getattr(case, name) is not None}
    overrides["enabled_stages"] = base.enabled_stages or base.stages
    resolved = replace(base, **overrides)
    resolved.validate()
    return resolved


def declaration_payload(name: str, cases: tuple[CampaignCase, ...], settings: CampaignSettings,
                        effective_settings: tuple[CampaignSettings, ...],
                        dependency_ids: tuple[tuple[str, int, str], ...]) -> dict[str, Any]:
    """Return deterministic campaign declaration metadata, excluding DB IDs."""
    case_rows = []
    for case, effective in zip(cases, effective_settings, strict=True):
        case_rows.append({
            "name": case.name,
            "dimensions": dict(sorted(case.dimensions.items())),
            "case_potential": None if case.potential is None else _value_dict(case.potential),
            "settings_overrides": {
                key: _value_dict(getattr(case, key))
                for key in ("search_settings", "build_selection", "build_settings", "strain_settings",
                            "registry_settings", "strain_convention", "relax_settings", "potential",
                            "energy_settings", "energy_convention", "reference_settings", "surface_relaxation")
                if getattr(case, key) is not None
            },
            "effective_settings": effective.to_dict(),
        })
    payload = {
        "declaration_version": 1,
        "name": name,
        "settings": {**settings.to_dict(), "enabled_stages": list(settings.stages)},
        "cases": case_rows,
        "dependency_roles": [[role, ordinal] for role, ordinal, _cid in dependency_ids],
    }
    return payload


@dataclass(frozen=True)
class Campaign:
    name: str
    cases: tuple[CampaignCase, ...]
    settings: CampaignSettings
    effective_settings: tuple[CampaignSettings, ...]
    declaration_id: str
    initial_searches: tuple[Any | None, ...] = ()
    initial_interfaces: tuple[tuple[Any, ...], ...] = ()
    initial_relaxations: tuple[tuple[Any, ...], ...] = ()
    _project: Any = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "cases", tuple(self.cases))
        object.__setattr__(self, "effective_settings", tuple(self.effective_settings))
        object.__setattr__(self, "initial_searches", tuple(self.initial_searches))
        object.__setattr__(self, "initial_interfaces", tuple(tuple(row) for row in self.initial_interfaces))
        object.__setattr__(self, "initial_relaxations", tuple(tuple(row) for row in self.initial_relaxations))
        if len({case.name for case in self.cases}) != len(self.cases):
            raise ValueError("Campaign case names must be unique.")
        if len(self.cases) != len(self.effective_settings):
            raise ValueError("Campaign effective settings must align with ordered cases.")

    def run(self, *, resume: bool = False):
        """Execute this declared search/build campaign synchronously."""
        project = getattr(self, "_project", None)
        if project is None:
            raise RuntimeError("Campaign.run requires the open Project from which this campaign was loaded or created.")
        return project._run_campaign(self, resume=resume)

    def reports(self):
        """Return detached reports for persisted attempts of this declaration."""
        project = getattr(self, "_project", None)
        if project is None:
            raise RuntimeError("Campaign.reports requires an open Project.")
        return project._campaign_reports(self)


@dataclass(frozen=True)
class CampaignStageOutcome:
    stage: str
    status: str
    inputs: tuple[Any, ...] = ()
    results: tuple[Any, ...] = ()
    failure: Mapping[str, Any] | None = None
    reused: bool = False
    source_run_id: str | None = None


@dataclass(frozen=True)
class CampaignCaseResult:
    case: CampaignCase
    status: str
    stages: tuple[CampaignStageOutcome, ...]
    resolved_settings: CampaignSettings
    reused: bool = False
    source_run_id: str | None = None


@dataclass(frozen=True)
class CampaignReport:
    campaign_name: str
    run_id: str
    attempt: int
    status: str
    cases: tuple[CampaignCaseResult, ...]
    reused: bool = False
    source_run_ids: tuple[str, ...] = ()
    _project: Any = field(default=None, repr=False, compare=False)

    @property
    def failures(self) -> tuple[CampaignCaseResult, ...]:
        return tuple(item for item in self.cases if item.status in {"failed", "skipped"})

    def to_rows(self) -> tuple[dict[str, Any], ...]:
        rows = []
        for case in self.cases:
            row: dict[str, Any] = {"case_name": case.case.name, "status": case.status,
                                   "reused": case.reused}
            row["failure_type"] = None if not case.stages or case.stages[-1].failure is None else case.stages[-1].failure.get("type")
            row["failure_message"] = None if not case.stages or case.stages[-1].failure is None else case.stages[-1].failure.get("message")
            for stage in ("search", "build", "refine", "relax", "energy", "thermodynamic", "dataset"):
                row[f"{stage}_n_completed"] = None
            for result in case.stages:
                row[f"{result.stage}_n_completed"] = len(result.results) if result.status == "completed" else 0
            rows.append(row)
        return tuple(rows)


__all__ = ["Campaign", "CampaignBuildSelection", "CampaignCase", "CampaignSettings",
           "CampaignCaseResult", "CampaignReport", "CampaignStageOutcome",
           "declaration_payload", "effective_settings_for_case"]
