from __future__ import annotations


import pytest

from calm.project.domain.contracts.campaign import canonical_campaign_stages
from calm.project.domain.models import Campaign
from calm.public.inputs.campaigns import CampaignCase, CampaignSettings
from calm.public.records.persistence import ProjectCampaign


def test_campaign_stage_order_is_canonical() -> None:
    assert canonical_campaign_stages(("search", "build", "energy")) == (
        "search",
        "build",
        "energy",
    )
    with pytest.raises(ValueError, match="canonical order"):
        canonical_campaign_stages(("energy", "search"))
    with pytest.raises(ValueError, match="duplicates"):
        canonical_campaign_stages(("search", "search"))


def test_project_campaign_normalization_is_idempotent() -> None:
    raw = Campaign(
        uid_full="campaign:demo",
        id_short="y_demo",
        project_id="project:demo",
        name="demo",
        spec=None,
    )

    first = ProjectCampaign.from_item(raw)
    second = ProjectCampaign.from_item(first)

    assert second == first
    assert first.spec == {}
    assert first.metadata == {"project_id": "project:demo"}



def test_campaign_settings_roundtrip() -> None:
    settings = CampaignSettings(stages=("search",), on_error="record")
    restored = CampaignSettings.from_dict(settings.to_dict())
    assert restored.canonical_stages == ("search",)
    assert restored.on_error == "record"


def test_campaign_case_requires_both_surface_identifiers() -> None:
    with pytest.raises(ValueError, match="both be set"):
        CampaignCase(
            name="case",
            search_name="search",
            surface_a="s_a",
        ).validate()
