from __future__ import annotations


import pytest

from calm.project.domain.contracts.campaign import canonical_campaign_stages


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
