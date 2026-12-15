from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from calm.project.domain.identity_v2 import (
    dataset_identity_payload,
    dataset_item_identity_payload,
    persisted_entity_uid_v2,
)
from calm.public.errors import DatasetIdentityConflictError
from calm.public.inputs.settings import DatasetSettings


def test_dataset_settings_are_strict_and_identity_bearing() -> None:
    settings = DatasetSettings(
        schema_version="calm.raw_energy.v1",
        duplicate_policy="skip",
        failure_policy="exclude",
    )
    assert settings.to_dict() == {
        "schema_version": "calm.raw_energy.v1",
        "duplicate_policy": "skip",
        "failure_policy": "exclude",
        "require_complete_provenance": True,
    }
    uid1 = persisted_entity_uid_v2(
        "dataset",
        dataset_identity_payload(name="training", settings=settings.to_dict()),
    )
    uid2 = persisted_entity_uid_v2(
        "dataset",
        dataset_identity_payload(name="training", settings=settings.to_dict()),
    )
    assert uid1 == uid2
    assert uid1.startswith("dataset:v2:")
    assert uid1 != persisted_entity_uid_v2(
        "dataset",
        dataset_identity_payload(
            name="training",
            settings=DatasetSettings(schema_version="calm.interface.v1").to_dict(),
        ),
    )
    item_payload = dataset_item_identity_payload(
        dataset_uid_full=uid1,
        source_uid_full="followup:1",
    )
    assert persisted_entity_uid_v2("dataset_item", item_payload) == (
        persisted_entity_uid_v2("dataset_item", item_payload)
    )

    with pytest.raises(ValueError, match="duplicate_policy"):
        DatasetSettings(duplicate_policy="replace").validate()
    with pytest.raises(ValueError, match="failure_policy"):
        DatasetSettings(failure_policy="ignore").validate()
    with pytest.raises(ValueError, match="Unsupported dataset schema"):
        DatasetSettings(schema_version="unknown.v1").validate()
