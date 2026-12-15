"""Architecture guardrails for public campaign workflow ownership."""

from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PROJECT_SOURCE = ROOT / "calm" / "public" / "project.py"
CONTRACT_SOURCE = ROOT / "calm" / "public" / "inputs" / "campaigns.py"


def _class(path: Path, name: str) -> ast.ClassDef:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == name
    )


def test_project_has_no_campaign_stage_adapters() -> None:
    project = _class(PROJECT_SOURCE, "Project")
    method_names = {
        item.name for item in project.body if isinstance(item, ast.FunctionDef)
    }
    assert {
        "_run_build_stage",
        "_run_registry_stage",
        "_run_relaxation_stage",
        "_run_energy_stage",
    }.isdisjoint(method_names)


def test_campaign_contract_module_contains_no_workflow_executor() -> None:
    source = CONTRACT_SOURCE.read_text(encoding="utf-8")
    assert "def execute_campaign(" not in source
    assert "def reused_campaign_result(" not in source
    assert "ProjectCampaignWorkflowService" not in source


def test_campaign_service_is_internal_not_a_top_level_api() -> None:
    api_source = (ROOT / "calm" / "api.py").read_text(encoding="utf-8")
    init_source = (ROOT / "calm" / "__init__.py").read_text(encoding="utf-8")
    assert "ProjectCampaignWorkflowService" not in api_source
    assert "ProjectCampaignWorkflowService" not in init_source
