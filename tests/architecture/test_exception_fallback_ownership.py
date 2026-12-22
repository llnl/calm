"""Guardrails for failure paths that may affect scientific or persisted meaning."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _tree(relative_path: str) -> ast.Module:
    return ast.parse((ROOT / relative_path).read_text(encoding="utf-8"))


def _function(relative_path: str, name: str, *, class_name: str | None = None):
    body = _tree(relative_path).body
    if class_name is not None:
        body = next(
            node.body
            for node in body
            if isinstance(node, ast.ClassDef) and node.name == class_name
        )
    return next(
        node
        for node in body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    )


def _broad_handlers(node: ast.AST) -> list[ast.ExceptHandler]:
    handlers = []
    for item in ast.walk(node):
        if not isinstance(item, ast.ExceptHandler):
            continue
        if item.type is None:
            handlers.append(item)
        elif isinstance(item.type, ast.Name) and item.type.id in {
            "Exception",
            "BaseException",
        }:
            handlers.append(item)
    return handlers


def test_reference_frame_fallback_is_explicitly_opt_in() -> None:
    config = _tree("calm/interface/config.py")
    energy = next(
        node
        for node in config.body
        if isinstance(node, ast.ClassDef) and node.name == "EnergyConfig"
    )
    assignment = next(
        node
        for node in energy.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "strict_reference_frame"
    )
    assert isinstance(assignment.value, ast.Constant)
    assert assignment.value.value is True
