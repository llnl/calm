"""Retirement guardrails for public aliases and transitional API machinery."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "engineering" / "architecture" / "current-public-contract.json"


def _contract() -> dict:
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_retired_entry_points_have_no_runtime_compatibility_registry() -> None:
    import calm.api as api

    data = _contract()
    retired = {path.removeprefix("calm.") for path in data["retired_top_level_exports"]}
    assert retired.isdisjoint(api.PUBLIC_EXPORTS)
    assert retired.isdisjoint(api._EXPORT_MAP)
    assert not hasattr(api, "COMPAT_TOP_LEVEL_EXPORTS")
