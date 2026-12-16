from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "calm" / "project" / "snapshot_project.py"


def test_managed_atomistic_followups_pass_typed_snapshots_to_standalone_operations() -> None:
    tree = ast.parse(PROJECT.read_text(encoding="utf-8"))
    project = next(node for node in tree.body if isinstance(node, ast.ClassDef)
                   and node.name == "SnapshotProject")
    methods = {node.name: node for node in project.body if isinstance(node, ast.FunctionDef)}
    def calls(name):
        return [node for node in ast.walk(methods[name]) if isinstance(node, ast.Call)]

    assert any(ast.unparse(call.func) == "codecs.decode_stored_record" for call in calls("load"))
    for method, action, argument in (
        ("_execute_refinement_stage", "scan_strain_partition", "current"),
        ("_execute_refinement_stage", "search_registry", "current"),
        ("_execute_relaxation_stage", "relax_interface", "interface"),
        ("_execute_energy_stage", "evaluate_energy", "interface"),
    ):
        selected = [call for call in calls(method) if ast.unparse(call.func) == action]
        assert [ast.unparse(call.args[0]) for call in selected] == [argument]
