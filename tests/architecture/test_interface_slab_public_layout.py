"""Guard the canonical interface, slab, and public package topology."""

from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "calm"


def _python_names(path: Path) -> set[str]:
    return {item.name for item in path.glob("*.py")}


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported.add(node.module)
            imported.update(f"{node.module or ''}.{alias.name}" for alias in node.names)
    return imported


def test_interface_root_contains_only_shared_composition_modules() -> None:
    interface = PACKAGE / "interface"
    assert _python_names(interface) == {
        "__init__.py",
        "_candidate_view.py",
        "_result_validation.py",
        "config.py",
        "derived_interface_contract.py",
        "model.py",
        "orientations.py",
        "pipeline.py",
        "results.py",
        "search.py",
        "settings.py",
        "types.py",
    }
    assert {
        "matching",
        "building",
        "energy",
        "refinement",
    } <= {item.name for item in interface.iterdir() if item.is_dir()}


def test_interface_implementation_owners_are_partitioned() -> None:
    interface = PACKAGE / "interface"
    assert _python_names(interface / "matching") == {
        "__init__.py",
        "_audit_trace.py",
        "_correspondence.py",
        "_orchestrator.py",
        "_pair_identity.py",
        "_surface_orbits.py",
        "_surface_symmetry.py",
        "_types.py",
        "_utils.py",
        "audit.py",
        "conditioning.py",
        "grouping.py",
        "search.py",
        "zur_mcgill.py",
    }
    assert _python_names(interface / "building") == {
        "__init__.py",
        "_contacts.py",
        "_geometry.py",
        "_kernel.py",
    }
    assert _python_names(interface / "energy") == {
        "__init__.py",
        "_kernel.py",
        "contract.py",
        "reference.py",
        "relaxed_reference.py",
        "result_contract.py",
        "standalone.py",
    }
    assert _python_names(interface / "refinement") == {
        "__init__.py",
        "_math.py",
        "analysis.py",
        "contract.py",
        "partition.py",
        "registry.py",
        "registry_search.py",
        "relaxation.py",
        "result_contract.py",
        "scan.py",
        "strain.py",
        "strain_contract.py",
    }


def test_oriented_slab_has_one_source_package() -> None:
    slab = PACKAGE / "slab"
    assert _python_names(slab) == {
        "__init__.py", "_molecular.py", "_molecular_report.py", "_shear.py",
        "record_contract.py", "slab.py", "surface.py",
    }
    # Cut diagnostics consume the shared graph and remain opt-in.
    assert "calm.structure._molecular" in _imported_modules(slab / "_molecular.py")
    assert "calm.slab._molecular" in _imported_modules(slab / "_molecular_report.py")
    tree = ast.parse((slab / "surface.py").read_text(encoding="utf-8"))
    imports = [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
               and node.module == "calm.slab._molecular_report"]
    method, = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
               and node.name == "diagnose_molecular_cut"]
    assert len(imports) == 1 and imports[0] in method.body
    for module in (slab / "__init__.py", slab / "surface.py", slab / "slab.py",
                   PACKAGE / "api.py", PACKAGE / "__init__.py"):
        assert not any(name.split(".")[-1] == "_molecular" for name in _imported_modules(module))
    # Require the owners of the construction/serialization pipeline, not an
    # prohibition on adding helpers. A separate provenance test guards against
    # direct raw-builder imports even when a new helper is added.
    assert {
        "__init__.py", "_coordination.py", "_finite_cut.py", "_lattice.py",
        "_primitive.py", "_thickness.py", "builder.py", "cell_contract.py",
        "model.py", "sidecar.py", "termination_identity.py", "terminations.py",
        "tilt.py", "transforms.py",
    } <= _python_names(slab / "oriented")
    assert _python_names(slab / "oriented").isdisjoint({
        "legacy.py", "oriented_slab.py", "oriented_slab_transforms.py",
    })
    assert not any((slab / "ops").rglob("*.py"))
    assert not (slab / "_json.py").exists()


def test_public_root_is_only_the_composition_boundary() -> None:
    assert _python_names(PACKAGE) == {
        "__init__.py", "_version.py", "api.py", "exceptions.py", "types.py",
    }
    assert not any((PACKAGE / "public").rglob("*.py"))


def test_retired_flat_layout_is_not_imported_by_production() -> None:
    retired = {
        "calm.interface._build_kernel",
        "calm.interface._coupled_matching_orchestrator",
        "calm.interface._energy_kernel",
        "calm.interface._matching_types",
        "calm.interface.energy_contract",
        "calm.interface.interface_energy",
        "calm.interface.registry_search",
        "calm.interface.strain_partition",
        "calm.slab._json",
        "calm.slab.ops",
        "calm.slab.oriented_slab",
        "calm.slab.oriented_slab_transforms",
        "calm.public._collections_base",
        "calm.public._energy_workflows",
        "calm.public.candidate_collections",
        "calm.public.persistent_records",
        "calm.public.repository",
        "calm.public.settings",
    }
    offenders: list[str] = []
    for path in sorted(PACKAGE.rglob("*.py")):
        for imported in _imported_modules(path):
            if imported in retired or any(
                imported.startswith(f"{module}.") for module in retired
            ):
                offenders.append(f"{path.relative_to(ROOT)}: {imported}")
    assert offenders == [], "Retired flat-layout imports found:\n" + "\n".join(offenders)
