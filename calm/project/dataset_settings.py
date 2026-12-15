"""Typed controls for project-owned dataset assembly and validation."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from numbers import Integral, Real
from typing import Any, Mapping

from calm.project.dataset_contract import DATASET_SPLIT_POLICY_VERSION, canonical_dataset_schema

_DATASET_SOURCE_ROOTS = {"interface", "relaxation", "raw_energy", "thermodynamic", "lineage"}
_DATASET_LINEAGE_ALIASES = {"prototype", "candidate", "occurrence", "interface", "material_a", "material_b", "calculator", "relaxed_interface", "relaxation_result", "raw_energy_result", "thermodynamic_result", "terminal_source"}

def _require_unit_interval(name: str, value: object) -> None:
    result = float(value)
    if not isfinite(result) or not 0.0 <= result <= 1.0:
        raise ValueError(f"{name} must be finite and between 0 and 1.")

def _validate_dataset_source_path(value: str, *, field_name: str) -> None:
    path = str(value).strip()
    parts = path.split(".")
    if len(parts) < 2 or any(not part for part in parts):
        raise ValueError(f"{field_name} must be a dotted joined-record path.")
    if parts[0] not in _DATASET_SOURCE_ROOTS:
        roots = ", ".join(sorted(_DATASET_SOURCE_ROOTS))
        raise ValueError(f"{field_name} must be rooted at one of: {roots}.")
    if parts[0] == "lineage" and (
        len(parts) != 2 or parts[1] not in _DATASET_LINEAGE_ALIASES
    ):
        aliases = ", ".join(
            f"lineage.{name}" for name in sorted(_DATASET_LINEAGE_ALIASES)
        )
        raise ValueError(f"{field_name} must use a public lineage alias: {aliases}.")

@dataclass(frozen=True)
class DatasetFeature:
    """Declare one named machine-learning feature from a joined dataset row.

    The declaration is identity-bearing and CALM materializes the resolved value
    into every authoritative learning-dataset item.

    Attributes:
        name: Unique output column name within the feature declarations.
        source: Dotted joined-record path rooted at ``interface``, ``relaxation``,
            ``raw_energy``, ``thermodynamic``, or ``lineage``.
        dtype: Required scalar coercion: ``"float"``, ``"int"``, ``"bool"``,
            or ``"str"``. Default: ``"float"``.
        required: Whether missing or invalid values fail readiness validation.
            Default: ``True``.
        units: Optional human-readable units persisted with the declaration.
            Default: ``None``.
        description: Optional scientific description of the feature. Default:
            ``None``.
    """

    name: str
    source: str
    dtype: str = "float"
    required: bool = True
    units: str | None = None
    description: str | None = None

    @classmethod
    def from_value(cls, value: Any) -> "DatasetFeature":
        if isinstance(value, cls):
            return value
        if isinstance(value, Mapping):
            return cls(**dict(value))
        raise TypeError("Dataset features must be DatasetFeature objects or mappings.")

    def validate(self) -> None:
        if not str(self.name).strip():
            raise ValueError("DatasetFeature.name must be non-empty.")
        _validate_dataset_source_path(
            self.source,
            field_name="DatasetFeature.source",
        )
        if self.dtype not in {"float", "int", "bool", "str"}:
            raise ValueError(
                "DatasetFeature.dtype must be 'float', 'int', 'bool', or 'str'."
            )
        if not isinstance(self.required, bool):
            raise TypeError("DatasetFeature.required must be a bool.")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        row: dict[str, Any] = {
            "name": str(self.name),
            "source": str(self.source),
            "dtype": self.dtype,
            "required": self.required,
        }
        if self.units is not None:
            row["units"] = str(self.units)
        if self.description is not None:
            row["description"] = str(self.description)
        return row

@dataclass(frozen=True)
class DatasetTarget:
    """Declare one named supervised-learning target from a joined dataset row.

    Attributes:
        name: Unique output column name within the target declarations.
        source: Dotted joined-record path rooted at ``interface``, ``relaxation``,
            ``raw_energy``, ``thermodynamic``, or ``lineage``.
        dtype: Required scalar coercion: ``"float"``, ``"int"``, ``"bool"``,
            or ``"str"``. Default: ``"float"``.
        required: Whether missing or invalid values fail readiness validation.
            Default: ``True``.
        units: Optional human-readable units persisted with the declaration.
            Default: ``None``.
        description: Optional scientific description of the target. Default:
            ``None``.
    """

    name: str
    source: str
    dtype: str = "float"
    required: bool = True
    units: str | None = None
    description: str | None = None

    @classmethod
    def from_value(cls, value: Any) -> "DatasetTarget":
        if isinstance(value, cls):
            return value
        if isinstance(value, Mapping):
            return cls(**dict(value))
        raise TypeError("Dataset targets must be DatasetTarget objects or mappings.")

    def validate(self) -> None:
        if not str(self.name).strip():
            raise ValueError("DatasetTarget.name must be non-empty.")
        _validate_dataset_source_path(
            self.source,
            field_name="DatasetTarget.source",
        )
        if self.dtype not in {"float", "int", "bool", "str"}:
            raise ValueError(
                "DatasetTarget.dtype must be 'float', 'int', 'bool', or 'str'."
            )
        if not isinstance(self.required, bool):
            raise TypeError("DatasetTarget.required must be a bool.")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        row: dict[str, Any] = {
            "name": str(self.name),
            "source": str(self.source),
            "dtype": self.dtype,
            "required": self.required,
        }
        if self.units is not None:
            row["units"] = str(self.units)
        if self.description is not None:
            row["description"] = str(self.description)
        return row

@dataclass(frozen=True)
class DatasetSplitSettings:
    """Current deterministic group-preserving split policy.

    Policy version 2 hashes canonical seed/group bytes and compares the exact
    unsigned 64-bit prefix ratio with half-open binary64 thresholds. All members
    of one leakage group receive the same partition.

    Attributes:
        train_fraction: Non-negative train interval fraction. Default: ``0.8``.
        validation_fraction: Non-negative validation interval fraction.
            Default: ``0.1``.
        test_fraction: Non-negative test interval fraction. Default: ``0.1``.
        seed: Exact integer included in deterministic split decisions.
            Default: ``0``.
        policy_version: Required split-policy version. Current/default value: ``2``.

    Notes:
        The three fractions must sum to one within ``1e-12``. Mappings must
        declare ``policy_version`` explicitly; unversioned historical mappings
        are rejected rather than reinterpreted.
    """

    train_fraction: float = 0.8
    validation_fraction: float = 0.1
    test_fraction: float = 0.1
    seed: int = 0
    policy_version: int = DATASET_SPLIT_POLICY_VERSION

    @classmethod
    def from_value(cls, value: Any) -> "DatasetSplitSettings":
        if isinstance(value, cls):
            return value
        if isinstance(value, Mapping):
            payload = dict(value)
            if "policy_version" not in payload:
                raise ValueError(
                    "Dataset split mappings must declare policy_version=2."
                )
            return cls(**payload)
        raise TypeError(
            "split must be a DatasetSplitSettings object, mapping, or None."
        )

    def validate(self) -> None:
        raw_fractions = (
            self.train_fraction,
            self.validation_fraction,
            self.test_fraction,
        )
        if any(
            isinstance(value, bool) or not isinstance(value, Real)
            for value in raw_fractions
        ):
            raise TypeError("Dataset split fractions must be real numbers.")
        fractions = tuple(float(value) for value in raw_fractions)
        if any(not isfinite(value) or value < 0.0 for value in fractions):
            raise ValueError("Dataset split fractions must be finite and non-negative.")
        if abs(sum(fractions) - 1.0) > 1.0e-12:
            raise ValueError("Dataset split fractions must sum to 1.0.")
        if not isinstance(self.seed, Integral) or isinstance(self.seed, bool):
            raise TypeError("DatasetSplitSettings.seed must be an integer.")
        if not isinstance(self.policy_version, Integral) or isinstance(
            self.policy_version, bool
        ):
            raise TypeError("DatasetSplitSettings.policy_version must be an integer.")
        if int(self.policy_version) != DATASET_SPLIT_POLICY_VERSION:
            raise ValueError(
                "DatasetSplitSettings.policy_version must equal "
                f"{DATASET_SPLIT_POLICY_VERSION}."
            )

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "train_fraction": float(self.train_fraction),
            "validation_fraction": float(self.validation_fraction),
            "test_fraction": float(self.test_fraction),
            "seed": int(self.seed),
            "policy_version": int(self.policy_version),
        }

def _validate_dataset_policies(settings: "DatasetSettings") -> None:
    if settings.duplicate_policy not in {"error", "skip"}:
        raise ValueError("DatasetSettings.duplicate_policy must be 'error' or 'skip'.")
    if settings.failure_policy not in {"error", "exclude", "include"}:
        raise ValueError(
            "DatasetSettings.failure_policy must be 'error', 'exclude', or 'include'."
        )
    if not isinstance(settings.require_complete_provenance, bool):
        raise TypeError("DatasetSettings.require_complete_provenance must be a bool.")

def _validate_dataset_fields(settings: "DatasetSettings") -> None:
    for feature in settings.features:
        feature.validate()
    for target in settings.targets:
        target.validate()

    feature_names = [feature.name for feature in settings.features]
    target_names = [target.name for target in settings.targets]
    if len(feature_names) != len(set(feature_names)):
        raise ValueError("Dataset feature names must be unique.")
    if len(target_names) != len(set(target_names)):
        raise ValueError("Dataset target names must be unique.")

    overlap = sorted(set(feature_names) & set(target_names))
    if overlap:
        raise ValueError(
            "Dataset feature and target names must not overlap: " + ", ".join(overlap)
        )

def _validate_dataset_grouping(settings: "DatasetSettings") -> None:
    for value in settings.group_by:
        _validate_dataset_source_path(
            value,
            field_name="DatasetSettings.group_by entries",
        )
    if len(settings.group_by) != len(set(settings.group_by)):
        raise ValueError("DatasetSettings.group_by entries must be unique.")
    if settings.split is not None:
        settings.split.validate()

def _validate_dataset_schema_controls(settings: "DatasetSettings") -> None:
    learning_controls = bool(
        settings.features
        or settings.targets
        or settings.group_by
        or settings.split is not None
    )
    if not settings.is_learning_dataset:
        if learning_controls:
            raise ValueError(
                "features, targets, group_by, and split are only supported by "
                "calm.interface_learning.v1."
            )
        return

    if settings.failure_policy == "include":
        raise ValueError(
            "calm.interface_learning.v1 does not include failed samples; "
            "use failure_policy='error' or 'exclude'."
        )
    if not settings.require_complete_provenance:
        raise ValueError(
            "calm.interface_learning.v1 requires require_complete_provenance=True."
        )
    if not settings.features:
        raise ValueError(
            "calm.interface_learning.v1 requires at least one DatasetFeature."
        )
    if not settings.targets:
        raise ValueError(
            "calm.interface_learning.v1 requires at least one DatasetTarget."
        )
    if not settings.group_by:
        raise ValueError(
            "calm.interface_learning.v1 requires group_by to prevent leakage."
        )
    if settings.split is None:
        raise ValueError("calm.interface_learning.v1 requires DatasetSplitSettings.")

@dataclass(frozen=True)
class DatasetSettings:
    """Operational lifecycle and learning contract for a project dataset.

    Homogeneous interface, raw-energy, and thermodynamic schemas remain
    available. ``calm.interface_learning.v1`` joins the authoritative relaxed
    structure, relaxation result, raw energy, and optional thermodynamic result
    under explicit learning declarations.

    Attributes:
        schema_version: Exact public dataset schema. Default:
            ``"calm.interface.v1"``.
        duplicate_policy: Existing-membership behavior: ``"error"`` or
            ``"skip"``. Default: ``"error"``.
        failure_policy: Terminal-source behavior: ``"error"``, ``"exclude"``,
            or ``"include"`` where supported. Default: ``"error"``.
        require_complete_provenance: Require complete authoritative lineage for
            admitted items. Learning datasets require ``True``. Default: ``True``.
        features: Ordered ``DatasetFeature`` declarations. Required and non-empty
            for ``calm.interface_learning.v1``. Default: ``()``.
        targets: Ordered ``DatasetTarget`` declarations. Required and non-empty
            for ``calm.interface_learning.v1``. Default: ``()``.
        group_by: Dotted lineage paths defining leakage-safe groups. Required for
            learning datasets. Default: ``()``.
        split: Deterministic ``DatasetSplitSettings``. Required for learning
            datasets and otherwise omitted. Default: ``None``.
    """

    schema_version: str = "calm.interface.v1"
    duplicate_policy: str = "error"
    failure_policy: str = "error"
    require_complete_provenance: bool = True
    features: tuple[DatasetFeature, ...] = ()
    targets: tuple[DatasetTarget, ...] = ()
    group_by: tuple[str, ...] = ()
    split: DatasetSplitSettings | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "schema_version",
            canonical_dataset_schema(self.schema_version),
        )
        object.__setattr__(
            self,
            "features",
            tuple(DatasetFeature.from_value(value) for value in self.features),
        )
        object.__setattr__(
            self,
            "targets",
            tuple(DatasetTarget.from_value(value) for value in self.targets),
        )
        object.__setattr__(
            self,
            "group_by",
            tuple(str(value) for value in self.group_by),
        )
        if self.split is not None:
            object.__setattr__(
                self,
                "split",
                DatasetSplitSettings.from_value(self.split),
            )

    @property
    def schema(self) -> str:
        return canonical_dataset_schema(self.schema_version)

    @property
    def is_learning_dataset(self) -> bool:
        return self.schema == "calm.interface_learning.v1"

    def validate(self) -> None:
        _ = self.schema
        _validate_dataset_policies(self)
        _validate_dataset_fields(self)
        _validate_dataset_grouping(self)
        _validate_dataset_schema_controls(self)

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        row: dict[str, Any] = {
            "schema_version": self.schema,
            "duplicate_policy": self.duplicate_policy,
            "failure_policy": self.failure_policy,
            "require_complete_provenance": self.require_complete_provenance,
        }
        if self.is_learning_dataset:
            row.update(
                {
                    "features": [value.to_dict() for value in self.features],
                    "targets": [value.to_dict() for value in self.targets],
                    "group_by": list(self.group_by),
                    "split": self.split.to_dict() if self.split is not None else None,
                }
            )
        return row
