"""Ownership contract for typed candidate decoding and scientific consumers."""

from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2] / "calm"


def _calls(path: str, function: str) -> set[str]:
    tree = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    owner = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == function)
    return {ast.unparse(node.func) for node in ast.walk(owner) if isinstance(node, ast.Call)}


def test_candidate_snapshot_has_one_typed_recipe_decoder() -> None:
    path = "project/storage/codecs.py"
    assert {
        "SupercellRecipe2D.from_dict", "PairIdentity2D.from_dict",
        "MatchSourceProvenance2D.from_dict", "InterfaceCandidate._create_from_prototype",
        "InterfacePrototype",
    } <= _calls(path, "decode_candidate")
    assert "decode_candidate" in _calls(path, "decode_snapshot")
    assert {"decode_node", "decode_snapshot", "decode_search_result"} <= _calls(
        path, "decode_stored_record"
    )


def test_partial_build_payload_interpreters_remain_retired() -> None:
    assert not (ROOT / "project/application").exists()
    retired = {
        "_rehydrate_interface_prototype", "_prototype_interface_components",
        "_supercell_recipe_from_payload", "_prototype_slabs", "_payload_tuple",
        "_metric_float", "load_interface_prototype",
    }
    for owner in (ROOT / "interface", ROOT / "project/storage"):
        for path in owner.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            assert retired.isdisjoint(
                node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
            ), path


def test_scientific_followups_use_typed_interface_geometry() -> None:
    assert "interface.candidate.build" in _calls("interface/refinement/scan.py", "scan_strain_partition")
    assert "construct_candidate_interface" in _calls("interface/refinement/registry_search.py", "search_registry")
    reference = "interface/energy/standalone.py"
    assert "_rotated_supercell_basis_3d" in _calls(reference, "_validate_geometry_matches_recipe")
    assert "_reference_atoms" in _calls(reference, "evaluate_reference_energies")
