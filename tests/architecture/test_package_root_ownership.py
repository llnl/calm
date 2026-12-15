"""Ownership guardrails for the internal package-root relocation."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "calm"


def _source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _function(relative: str, name: str) -> ast.FunctionDef:
    tree = ast.parse(_source(relative))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"{name} not found in {relative}")


def test_package_root_contains_only_composition_and_public_boundary_modules() -> None:
    root_modules = {
        path.name
        for path in PACKAGE_ROOT.glob("*.py")
    }
    assert root_modules == {
        "__init__.py",
        "_version.py",
        "api.py",
        "exceptions.py",
        "types.py",
    }


def test_retired_root_module_paths_are_absent_from_current_python_sources() -> None:
    retired = {
        "calm._bulk_standardization_contract",
        "calm._campaign_contract",
        "calm._conditioning_contract",
        "calm._dataset_contract",
        "calm._derived_interface_contract",
        "calm._energy_contract",
        "calm._energy_result_contract",
        "calm._json_contract",
        "calm._refinement_contract",
        "calm._refinement_result_contract",
        "calm._relaxation_contract",
        "calm._relaxed_reference_contract",
        "calm._slab_record_contract",
        "calm._strain_state_contract",
        "calm._surface_symmetry_group",
        "calm._surface_symmetry_resolver",
        "calm._zur_mcgill_contract",
        "calm.ase_adapter",
        "calm.io",
        "calm.reporting",
        "calm.structure_characterization",
    }
    sources = [
        path.read_text(encoding="utf-8")
        for path in (ROOT / "calm").rglob("*.py")
    ]
    joined = "\n".join(sources)
    for module in retired:
        assert module not in joined


def test_current_json_contract_is_the_shared_strict_serializer() -> None:
    campaign = _source("calm/project/domain/contracts/campaign.py")
    dataset = _source("calm/project/domain/contracts/dataset.py")
    payloads = _source("calm/project/storage/store.py")
    owner = _source("calm/serialization/json.py")

    for consumer in (campaign, dataset, payloads):
        assert "calm.serialization.json" in consumer
        assert "default=str" not in consumer
    assert "allow_nan=False" in owner
    assert "sort_keys=True" in owner
    assert "unsupported" in owner
    assert "def canonical_json(" not in campaign
    assert "def canonical_json(" not in dataset


def test_retained_legacy_campaign_validator_uses_strict_json() -> None:
    campaign = _source("calm/project/domain/contracts/campaign.py")

    assert "json_native(spec)" in campaign
    assert "CAMPAIGN_SPEC_VERSION = 3" in campaign


def test_dataset_contract_is_exact_current_schema_and_split_v2_only() -> None:
    contract = _source("calm/project/domain/contracts/dataset.py")
    settings = _source("calm/public/inputs/settings.py")
    datasets = _source("calm/project/snapshot_dataset_export.py")

    for retired in (
        "_SCHEMA_ALIASES",
        "DATASET_SPLIT_LEGACY_POLICY_VERSION",
        "DATASET_SPLIT_V1_COMPARISON_POLICY",
        "DATASET_SPLIT_LEGACY_STATUS",
        "DATASET_SPLIT_COMPLETE_V1_STATUS",
        "legacy_split_contract",
    ):
        assert retired not in contract
        assert retired not in settings
        assert retired not in datasets

    assert "DATASET_SPLIT_POLICY_VERSION = 2" in contract
    assert 'DATASET_SPLIT_COMPLETE_STATUS = "complete_v2"' in contract
    assert "must declare policy_version=2" in contract
    assert "Dataset split mappings must declare policy_version=2" in settings
    assert "dataset_split_contract()" in datasets
    assert "dataset_split_contract(split_policy_version)" not in datasets


def test_zur_mcgill_contract_remains_explicitly_diagnostic_only() -> None:
    source = _source("calm/interface/matching/zur_mcgill.py")
    assert "ZUR_MCGILL_DIAGNOSTIC_ONLY = True" in source
    assert '"diagnostic_only": ZUR_MCGILL_DIAGNOSTIC_ONLY' in source
    assert "legacy" not in source.lower()
