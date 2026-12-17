"""Immutable campaign input declarations and static preflight validation.

Execution and checkpoint lifecycle are intentionally provided by later campaign
milestones; this module owns declarations and deterministic preflight only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from math import isfinite
from pathlib import Path
from string import Formatter
from types import MappingProxyType
from typing import Any

from calm.operations.plotting import Plottable
from calm.calculators.potential import Potential
from calm.interface.settings import (
    BuildSettings, EnergyConvention, EnergySettings, ReferenceEnergySettings,
    RegistrySettings, RelaxSettings, SearchSettings, StrainPartitionSettings,
)
from calm.project.dataset_settings import DatasetSettings

_STAGES = ("search", "build", "refine", "relax", "energy", "dataset")
_DATASET_TEMPLATE = "{campaign}_{case}_dataset"
_DATASET_SCHEMAS = {"interface": "calm.interface.v1", "raw_energy": "calm.raw_energy.v1",
                    "thermodynamic": "calm.thermodynamic.v1", "learning": "calm.interface_learning.v1"}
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
    dataset_settings: DatasetSettings | None = None
    dataset_source: str | None = None
    dataset_name: str | None = None
    initial_dataset_results: tuple[Any, ...] = ()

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
        object.__setattr__(self, "initial_dataset_results", tuple(self.initial_dataset_results))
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
            ("dataset_settings", self.dataset_settings, DatasetSettings),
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
    dataset_settings: DatasetSettings | None = None
    dataset_source: str | None = None
    dataset_name_template: str = _DATASET_TEMPLATE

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
            (self.dataset_settings, DatasetSettings, "dataset_settings"),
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
        if "dataset" not in self.stages and (self.dataset_settings is not None or self.dataset_source is not None
                                             or self.dataset_name_template != _DATASET_TEMPLATE):
            raise ValueError("Dataset controls require the dataset stage.")
        if self.dataset_source is not None and self.dataset_source not in (*_DATASET_SCHEMAS, "explicit"):
            raise ValueError("Unknown campaign dataset_source.")
        if not isinstance(self.dataset_name_template, str):
            raise TypeError("dataset_name_template must be a string.")
        if any(name is not None and (name not in {"campaign", "case"} or spec or conversion is not None)
               for _, name, spec, conversion in Formatter().parse(self.dataset_name_template)):
            raise ValueError("dataset_name_template permits only {campaign} and {case} substitutions.")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {key: _value_dict(value) for key, value in vars(self).items()
                if "dataset" in self.stages or not key.startswith("dataset_")}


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
        "dataset_settings", "dataset_source",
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
                            "energy_settings", "energy_convention", "reference_settings", "surface_relaxation",
                            "dataset_settings", "dataset_source", "dataset_name")
                if getattr(case, key) is not None
            },
            "effective_settings": effective.to_dict(),
        })
        if case.initial_dataset_results:
            case_rows[-1]["initial_dataset_results_count"] = len(case.initial_dataset_results)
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

    def run(self, *, resume: bool = False, reuse: bool = True, retention: str | None = None,
            trajectory_directory: str | Path | None = None):
        """Run synchronously with optional final, history or trajectory retention.

        The campaign overrides this open project's optimization defaults.
        Store ASE trajectories in an external directory. Resuming an unfinished
        run reuses verified successful stages. Pass reuse=False to recompute.
        """
        from calm.operations.retention import using

        if type(reuse) is not bool:
            raise TypeError("reuse must be Boolean.")
        project = getattr(self, "_project", None)
        if project is None:
            raise RuntimeError("Campaign.run requires the open Project from which this campaign was loaded or created.")
        if trajectory_directory is not None and Path(trajectory_directory).expanduser().resolve().is_relative_to(project.path):
            raise ValueError("Choose a trajectory directory outside the project.")
        with using(project._retention, retention=retention, trajectory_directory=trajectory_directory,
                   exclude=project.path):
            return project._run_campaign(self, resume=resume, reuse=reuse)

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


def checkpoint_status(rows: Iterable[tuple[str, bool]]) -> str:
    """Summarize a declared stage from durable (status, has_output) rows."""
    states = {status if status != "completed" or output else "unfinished"
              for status, output in rows}
    for state in ("failed", "interrupted", "skipped"):
        if state in states:
            return state
    if states == {"not_run"}:
        return "not_run"
    return "completed" if states == {"completed"} else "unfinished"


def case_status(stages: Iterable[str], on_error: str) -> str:
    """Require success at every declared stage, including after an interruption."""
    states = set(stages)
    if "failed" in states:
        return "skipped" if on_error == "skip" else "failed"
    if "interrupted" in states:
        return "interrupted"
    if "skipped" in states:
        return "skipped"
    if states == {"not_run"}:
        return "not_run"
    return "completed" if states == {"completed"} else "unfinished"


@dataclass(frozen=True)
class CampaignCaseResult:
    case: CampaignCase
    status: str
    stages: tuple[CampaignStageOutcome, ...]
    resolved_settings: CampaignSettings
    reused: bool = False
    source_run_id: str | None = None

    @property
    def name(self) -> str:
        return self.case.name

    @property
    def dimensions(self) -> Mapping[str, str]:
        return self.case.dimensions

    @property
    def dataset(self):
        return next((stage.results[0] for stage in self.stages
                     if stage.stage == "dataset" and stage.status == "completed" and stage.results), None)


_SUMMARY_FIELDS = (
    "failure_type", "failure_message", "search_n_accepted_correspondences", "search_n_admitted",
    "search_n_retained", "search_truncated", "build_n_selected", "build_n_completed",
    "refine_n_completed", "relax_n_converged", "energy_n_completed", "thermodynamic_n_completed",
    "dataset_n_items", "reused",
)


def _case_summary(case: CampaignCaseResult):
    from calm.interface.energy.standalone import InterfacialEnergyResult
    from calm.interface.model import Interface, InterfaceCandidate
    from calm.interface.refinement.registry_search import RegistrySearchResult
    from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult
    from calm.interface.refinement.scan import StrainPartitionScan
    from calm.interface.results import InterfaceSearchResult

    row = dict.fromkeys(_SUMMARY_FIELDS)
    row["reused"] = case.reused
    scientific_metrics = {}
    for stage in case.stages:
        if stage.status not in {"completed", "failed"} and not (stage.status == "skipped" and stage.failure):
            continue
        if stage.failure and row["failure_type"] is None:
            row["failure_type"] = stage.failure.get("type")
            row["failure_message"] = stage.failure.get("message")
        if stage.stage == "search":
            search = next((item for item in stage.results if isinstance(item, InterfaceSearchResult)), None)
            if search is not None:
                for name in ("n_accepted_correspondences", "n_admitted", "n_retained", "truncated"):
                    row[f"search_{name}"] = getattr(search, name)
        elif stage.stage == "build":
            row["build_n_selected"] = sum(isinstance(item, InterfaceCandidate) for item in stage.inputs)
            row["build_n_completed"] = sum(isinstance(item, Interface) for item in stage.results)
        elif stage.stage == "refine":
            row["refine_n_completed"] = sum(
                isinstance(item, (StrainPartitionScan, RegistrySearchResult))
                and item.status == "completed" and item.best_interface is not None for item in stage.results
            )
        elif stage.stage == "relax":
            row["relax_n_converged"] = sum(isinstance(item, RelaxationResult) and item.converged
                                          for item in stage.results)
        elif stage.stage == "energy":
            raw = [item for item in stage.results if isinstance(item, EnergyResult)]
            derived = [item for item in stage.results if isinstance(item, InterfacialEnergyResult)]
            row["energy_n_completed"] = len(raw)
            if derived or case.resolved_settings.energy_convention is not None:
                row["thermodynamic_n_completed"] = len(derived)
            for item in derived:
                metric = f"energy_min_{item.quantity}_eV_per_A2"
                signature = (item.quantity, item.convention.formula, item.convention.n_interfaces,
                             item.convention.area_source)
                scientific_metrics.setdefault(metric, set()).add(signature)
                value = item.value_eV_per_A2
                if isfinite(value):
                    row[metric] = min(row.get(metric, value), value)
        elif stage.stage == "dataset" and case.dataset is not None:
            row["dataset_n_items"] = len(case.dataset.members)
    # A mixed convention has no meaningful case minimum.
    for metric, signatures in scientific_metrics.items():
        if len(signatures) != 1:
            row[metric] = None
    return row, scientific_metrics


@dataclass(frozen=True)
class CampaignComparisonGroup:
    """One partition of a comparison, in first-appearance order."""

    fields: tuple[str, ...]
    key: tuple[Any, ...]
    comparison: CampaignComparison

    @property
    def values(self) -> Mapping[str, Any]:
        return dict(zip(self.fields, self.key, strict=True))


@dataclass(frozen=True)
class CampaignComparison(Plottable):
    """Detached case summaries; ranking changes only the order of this view."""

    _columns: tuple[str, ...]
    _rows: tuple[Mapping[str, Any], ...] = field(repr=False)
    _conventions: tuple[Mapping[str, frozenset], ...] = field(repr=False)
    rank_metric: str | None = None
    rank_ascending: bool = True
    rank_groups: tuple[str, ...] = ()

    _plot_family = "campaign"

    def to_rows(self) -> tuple[dict[str, Any], ...]:
        """Return fresh scalar dictionaries in stable column and view order."""
        return tuple(dict(row) for row in self._rows)

    def to_dataframe(self):
        """Convert to a pandas DataFrame, if pandas is installed."""
        try:
            import pandas as pd
        except ImportError as exc:
            raise ImportError("to_dataframe() requires pandas; use to_rows() instead.") from exc
        return pd.DataFrame.from_records(self.to_rows(), columns=self._columns)

    def write_table(self, path: str | Path, *, overwrite: bool = False) -> None:
        """Write UTF-8 CSV without creating directories or overwriting by default."""
        import csv

        destination = Path(path)
        if destination.suffix.lower() != ".csv":
            raise ValueError("Campaign table path must have a .csv extension.")
        with destination.open("w" if overwrite else "x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=self._columns)
            writer.writeheader()
            writer.writerows(self._rows)

    def _groups(self, fields):
        groups = {}
        for field_name in fields:
            if field_name not in self._columns:
                raise KeyError(f"Unknown campaign comparison field {field_name!r}.")
        for index, row in enumerate(self._rows):
            groups.setdefault(tuple(row[name] for name in fields), []).append(index)
        return groups

    def group_by(self, *fields: str) -> tuple[CampaignComparisonGroup, ...]:
        """Partition by known fields without sorting the partitions or their rows."""
        if not fields:
            raise ValueError("group_by requires at least one field.")
        return tuple(CampaignComparisonGroup(fields, key, CampaignComparison(
            self._columns, tuple(self._rows[i] for i in indices), tuple(self._conventions[i] for i in indices),
            self.rank_metric, self.rank_ascending, self.rank_groups,
        )) for key, indices in self._groups(fields).items())

    def rank_by(self, metric: str, *, ascending: bool = True,
                group_by: tuple[str, ...] = ()) -> CampaignComparison:
        """Dense-rank finite values within groups, with stable ties and missing values last."""
        groups = tuple(group_by)
        partitions = self._groups(groups)
        if metric not in self._columns:
            raise KeyError(f"Unknown campaign comparison field {metric!r}.")
        rank_columns = ("rank", "rank_metric", "rank_value")
        if metric in rank_columns:
            raise ValueError("Ranking requires a case metric, not rank metadata.")
        columns = tuple(dict.fromkeys((*self._columns, *rank_columns)))
        rows = []
        conventions = []
        found = False
        for indices in partitions.values():
            # Validate only the population actually compared in each group.
            signatures = set().union(*(self._conventions[i].get(metric, ()) for i in indices))
            if len(signatures) > 1:
                raise ValueError(f"Incompatible scientific quantities or conventions for {metric!r}.")
            available, missing = [], []
            for index in indices:
                value = self._rows[index][metric]
                if isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value):
                    available.append(index)
                else:
                    missing.append(index)
            found |= bool(available)
            available.sort(key=lambda i: self._rows[i][metric], reverse=not ascending)
            previous = None
            rank = 0
            ordered = [(index, self._rows[index][metric]) for index in available]
            ordered.extend((index, None) for index in missing)
            for index, value in ordered:
                row = self._rows[index]
                if value is not None and value != previous:
                    rank += 1
                    previous = value
                rows.append(MappingProxyType({**row, "rank": rank if value is not None else None,
                                              "rank_metric": metric, "rank_value": value}))
                conventions.append(self._conventions[index])
        if not found:
            raise ValueError(f"Campaign comparison metric {metric!r} has no finite numeric values.")
        return CampaignComparison(columns, tuple(rows), tuple(conventions), metric, ascending, groups)


@dataclass(frozen=True)
class CampaignReport(Plottable):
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

    _plot_family = "campaign"

    def to_rows(self) -> tuple[dict[str, Any], ...]:
        return self.comparison().to_rows()

    def comparison(self) -> CampaignComparison:
        """Summarize typed outcomes without consulting the project or running science.

        Each ``energy_min_<quantity>_eV_per_A2`` is the minimum of the
        case's retained derived energy-stage results for that quantity and
        is absent as a value if the contributing conventions differ.
        """
        dimensions = sorted({key for case in self.cases for key in case.dimensions})
        summaries = [_case_summary(case) for case in self.cases]
        metrics = sorted({key for _, conventions in summaries for key in conventions})
        columns = ("case_name", "status", *(f"dimension_{key}" for key in dimensions), *_SUMMARY_FIELDS, *metrics)
        rows, conventions = [], []
        for case, (summary, signatures) in zip(self.cases, summaries, strict=True):
            values = {"case_name": case.name, "status": case.status,
                      **{f"dimension_{key}": case.dimensions.get(key) for key in dimensions}, **summary}
            rows.append(MappingProxyType({key: values.get(key) for key in columns}))
            conventions.append(MappingProxyType({key: frozenset(value) for key, value in signatures.items()}))
        return CampaignComparison(columns, tuple(rows), tuple(conventions))

    def to_dataframe(self):
        return self.comparison().to_dataframe()

    def write_table(self, path: str | Path, *, overwrite: bool = False) -> None:
        self.comparison().write_table(path, overwrite=overwrite)


__all__ = ["Campaign", "CampaignBuildSelection", "CampaignCase", "CampaignSettings",
           "CampaignCaseResult", "CampaignComparison", "CampaignComparisonGroup", "CampaignReport", "CampaignStageOutcome",
           "declaration_payload", "effective_settings_for_case"]
