from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "calm" / "project" / "snapshot_project.py"
REUSE = PROJECT.with_name("reuse.py")
TUTORIAL = ROOT / "examples" / "recipes" / "scan_partition.py"


def _arguments(node: ast.AST, action: str) -> list[list[str]]:
    return [
        [ast.unparse(arg) for arg in call.args]
        for call in ast.walk(node)
        if isinstance(call, ast.Call) and ast.unparse(call.func) == action
    ]


def test_project_and_tutorial_pass_typed_interfaces_to_standalone_operations() -> None:
    tree = ast.parse(PROJECT.read_text(encoding="utf-8"))
    project = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                   and node.name == "SnapshotProject")
    methods = {node.name: node for node in project.body if isinstance(node, ast.FunctionDef)}
    assert _arguments(methods["load"], "codecs.decode_stored_record")
    assert _arguments(methods["calculate"], "calculate") == [
        ["self", "interface", "operation", "settings", "reuse", "retention", "name", "accept_unverified"]
    ]
    reuse = ast.parse(REUSE.read_text(encoding="utf-8"))
    calculate = next(node for node in reuse.body if isinstance(node, ast.FunctionDef) and node.name == "calculate")
    assert _arguments(calculate, "function") == [["interface"]]
    assert _arguments(calculate, "_request") == [["project", "interface", "operation", "settings", "level"]]
    request = next(node for node in reuse.body if isinstance(node, ast.FunctionDef) and node.name == "_request")
    operations = next(node.value for node in request.body if isinstance(node, ast.Assign)
                      and ast.unparse(node.targets[0]) == "operations")
    assert {
        key.value: ast.unparse(value.elts[0])
        for key, value in zip(operations.keys, operations.values, strict=True)
    } == {
        "evaluate_energy": "relaxation.evaluate_energy",
        "relax_interface": "relaxation.relax_interface",
        "scan_strain_partition": "scan.scan_strain_partition",
        "search_registry": "registry_search.search_registry",
        "optimize_bulk": "optimization.optimize_bulk",
    }

    tutorial = ast.parse(TUTORIAL.read_text(encoding="utf-8"))
    assignments = {
        ast.unparse(node.targets[0]): ast.unparse(node.value)
        for node in ast.walk(tutorial) if isinstance(node, ast.Assign)
    }
    assert assignments["refined"] == "registry.require_best_interface()"
    assert assignments["relaxed"] == "relaxation.require_converged()"
    for action, argument in (
        ("scan_strain_partition", "interface"),
        ("search_registry", "strain.require_best_interface()"),
        ("relax_interface", "refined"),
        ("evaluate_energy", "relaxed"),
    ):
        assert _arguments(tutorial, f"calm.{action}") == [[argument]]
