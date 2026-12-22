"""Executable examples use the supported API, not project internals or legacy views."""

import ast
from pathlib import Path

import calm
from calm import types


def test_canonical_examples_use_only_supported_calm_imports():
    examples = Path(__file__).resolve().parents[2] / "examples"
    scripts = [script for group in ("in_memory", "with_project", "recipes", "research")
               for script in sorted((examples / group).glob("*.py"))
               if script.name != "compare_deduplication_methods.py"]
    for script in scripts:
        tree = ast.parse(script.read_text(encoding="utf-8"), filename=str(script))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "calm":
                assert node.module in {"calm", "calm.types"}, script
                allowed = calm.__all__ if node.module == "calm" else types.__all__
                assert all(alias.name in allowed for alias in node.names), script
            elif isinstance(node, ast.Import):
                assert all(not alias.name.startswith("calm.") or alias.name == "calm.types"
                           for alias in node.names), script
            elif isinstance(node, ast.Attribute):
                assert node.attr not in {"_workspace", "uid_full", "available_views", "select_top",
                                         "buildability_summary", "write_reproducibility_manifest"}, script
