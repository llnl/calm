from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CODECS = ROOT / "calm" / "project" / "storage" / "codecs.py"


def test_snapshot_interface_atoms_use_exact_structure_decoder() -> None:
    tree = ast.parse(CODECS.read_text(encoding="utf-8"))

    method = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "decode_interface"
    )

    calls = [node for node in ast.walk(method) if isinstance(node, ast.Call)]
    assert [ast.unparse(call.args[0]) for call in calls
            if ast.unparse(call.func) == "_structure_decode"] == ["snapshot.payload['structure']"]
    factory = next(call for call in calls if ast.unparse(call.func) == "Interface._from_built")
    assert {kw.arg: ast.unparse(kw.value) for kw in factory.keywords}["atoms"] == "atoms"
    assert not {"construct_candidate_interface", "candidate.build"} & {
        ast.unparse(call.func) for call in calls
    }
