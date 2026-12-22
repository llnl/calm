"""Repository guardrails for prepared registry evaluation."""

from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BUILD_KERNEL = ROOT / "calm" / "interface" / "building" / "_kernel.py"
REGISTRY_SEARCH = ROOT / "calm" / "interface" / "refinement" / "registry_search.py"


def test_prepared_interface_owns_translation_independent_geometry() -> None:
    source = BUILD_KERNEL.read_text(encoding="utf-8")

    assert "class PreparedInterfaceStructure" in source
    assert "def prepare_interface_atoms(" in source
    assert "def build_prepared_interface_atoms(" in source
    assert "template_atoms" in source
    assert "prepared.upper_indices" in source
    assert "array.setflags(write=False)" in source


def test_registry_resolves_calculator_once_and_uses_sample_area_without_storage() -> None:
    tree = ast.parse(REGISTRY_SEARCH.read_text(encoding="utf-8"))
    search = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                  and node.name == "search_registry")
    context = next(node for node in search.body if isinstance(node, ast.With)
                   and any(isinstance(item.context_expr, ast.Call)
                           and ast.unparse(item.context_expr.func) == "resolve_calculator"
                           for item in node.items))
    objective = next(node for node in context.body if isinstance(node, ast.FunctionDef)
                     and node.name == "objective")
    kernel = next(node for node in ast.walk(context) if isinstance(node, ast.Call)
                  and ast.unparse(node.func) == "monte_carlo_registry_search")
    assert objective.lineno < kernel.lineno
    assert ast.unparse(kernel.args[0]) == "objective"
    calls = [ast.unparse(node.func) for node in ast.walk(search) if isinstance(node, ast.Call)]
    assert calls.count("resolve_calculator") == 1
    objective_source = ast.unparse(objective)
    assert "sample_area = float(sample.area_A2)" in objective_source
    assert "atoms.calc =" not in objective_source
    attachments = [node for node in ast.walk(objective) if isinstance(node, ast.Call)
                   and ast.unparse(node.func) == "attach_calculator"]
    assert [ast.unparse(node) for node in attachments] == ["attach_calculator(atoms, resolved.calculator)"]
    assert any(isinstance(node, ast.Expr) and node.value is attachments[0] for node in objective.body)
    evaluation = next(node for node in objective.body if isinstance(node, ast.Try)
                      and "atoms.get_potential_energy()" in ast.unparse(node.body))
    assert attachments[0].lineno < evaluation.lineno
    # Provider failures are translated at the evaluation boundary. Internal
    # errors must propagate instead of becoming rejected proposals.
    assert isinstance(evaluation.body[0], ast.With)
    assert ast.unparse(evaluation.body[0].items[0].context_expr.func) == "calculator_execution"
    handler, = evaluation.handlers
    assert ast.unparse(handler.type) == "CalculatorExecutionError"
    failures = [ast.unparse(stmt) for stmt in handler.body]
    clear = failures.index("clear_calculator_cache(resolved.calculator)")
    record = next(i for i, stmt in enumerate(failures) if stmt.startswith("evaluated.append("))
    assert clear < record
    assert "value = energy / sample_area" in objective_source
    imports = [ast.unparse(node) for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert not any("calm.project" in statement for statement in imports)
