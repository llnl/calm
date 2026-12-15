from __future__ import annotations

import csv
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace

import pytest

from calm.public.inputs.settings import (
    DatasetFeature,
    DatasetSettings,
    DatasetSplitSettings,
    DatasetTarget,
)


def _settings(*, seed: int = 7) -> DatasetSettings:
    return DatasetSettings(
        schema_version="calm.interface_learning.v1",
        duplicate_policy="skip",
        features=(
            DatasetFeature(
                "area_A2",
                "thermodynamic.normalization_area_A2",
                units="angstrom^2",
            ),
            DatasetFeature("relax_steps", "relaxation.n_steps", dtype="int"),
            DatasetFeature(
                "max_force_eV_per_A",
                "relaxation.max_force_eV_per_A",
                units="eV/angstrom",
            ),
        ),
        targets=(
            DatasetTarget(
                "interface_energy_J_per_m2",
                "thermodynamic.value_J_per_m2",
                units="J/m^2",
            ),
        ),
        group_by=("lineage.prototype",),
        split=DatasetSplitSettings(seed=seed),
    )


def test_learning_settings_are_typed_identity_bearing_and_legacy_safe() -> None:
    legacy = DatasetSettings(schema_version="calm.raw_energy.v1")
    assert legacy.to_dict() == {
        "schema_version": "calm.raw_energy.v1",
        "duplicate_policy": "error",
        "failure_policy": "error",
        "require_complete_provenance": True,
    }

    settings = _settings()
    payload = settings.to_dict()
    assert payload["schema_version"] == "calm.interface_learning.v1"
    assert payload["features"][0]["name"] == "area_A2"
    assert payload["targets"][0]["source"] == "thermodynamic.value_J_per_m2"
    assert payload["group_by"] == ["lineage.prototype"]
    assert payload["split"]["seed"] == 7
    assert payload["split"]["policy_version"] == 2
    assert DatasetSettings(**payload) == settings

    with pytest.raises(ValueError, match="at least one DatasetFeature"):
        DatasetSettings(
            schema_version="calm.interface_learning.v1",
            targets=(DatasetTarget("y", "raw_energy.energy_eV"),),
            group_by=("lineage.prototype",),
            split=DatasetSplitSettings(),
        ).validate()
    with pytest.raises(ValueError, match="sum to 1.0"):
        DatasetSplitSettings(0.7, 0.2, 0.2).validate()
    with pytest.raises(ValueError, match="only supported"):
        DatasetSettings(
            schema_version="calm.raw_energy.v1",
            features=(DatasetFeature("x", "raw_energy.energy_eV"),),
        ).validate()
    with pytest.raises(ValueError, match="rooted at one of"):
        DatasetFeature("x", "payload.energy").validate()
    with pytest.raises(ValueError, match="public lineage alias"):
        DatasetFeature("x", "lineage.prototype_uid_full").validate()
    with pytest.raises(ValueError, match="entries must be unique"):
        replace(
            settings,
            group_by=("lineage.prototype", "lineage.prototype"),
        ).validate()
    with pytest.raises(ValueError, match="does not include failed samples"):
        replace(settings, failure_policy="include").validate()
    with pytest.raises(ValueError, match="require_complete_provenance=True"):
        replace(settings, require_complete_provenance=False).validate()
