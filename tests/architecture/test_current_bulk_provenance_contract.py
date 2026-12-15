"""Ownership guardrails for exact-current persisted bulk provenance."""

from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _function_calls(relative: str, function_name: str) -> set[str]:
    tree = ast.parse(_source(relative))
    function = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == function_name
    )
    calls: set[str] = set()
    for node in ast.walk(function):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name):
            calls.add(node.func.id)
        elif isinstance(node.func, ast.Attribute):
            calls.add(node.func.attr)
    return calls


def test_bulk_record_contract_owns_persisted_provenance_validation() -> None:
    source = _source("calm/project/domain/contracts/bulk_record.py")

    for required_state in (
        "atoms_conventional",
        "atoms_primitive",
        "standardization",
        "provenance_info_key",
    ):
        assert required_state in source
    assert "validate_bulk_canonicalization_relations" in source
    assert "Metadata-only bulks remain valid current project state" in source
