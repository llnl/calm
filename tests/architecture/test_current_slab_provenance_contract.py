from __future__ import annotations

import ast
from importlib.util import resolve_name
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _source(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_current_atoms_info_provenance_has_one_key_and_schema_owner() -> None:
    schema = _source("calm/slab/oriented/transforms.py")
    wrapper = _source("calm/slab/slab.py")

    assert 'ORIENTED_SLAB_TRANSFORMS_INFO_KEY = "calm_oriented_slab_transforms"' in schema
    assert "calm_oriented_slab_transforms_json" not in wrapper
    assert "backend=\"legacy\"" not in wrapper
    assert "ORIENTED_SLAB_TRANSFORMS_BACKEND" not in wrapper
    assert "ORIENTED_SLAB_TRANSFORMS_SCHEMA_VERSION" not in wrapper


def test_current_transform_parser_rejects_retired_alias_vocabulary() -> None:
    schema = _source("calm/slab/oriented/transforms.py")

    for key in (
        '"schema_version"',
        '"miller"',
        '"miller_index"',
        '"U_slab_from_conv"',
        '"U_conv_to_slab"',
        '"transforms"',
        '"backend"',
    ):
        assert key in schema
    assert "Historical oriented-slab transform keys are unsupported" in schema
    assert "_original_version" not in schema


def test_current_frame_mapping_does_not_infer_historical_rotation_or_shear() -> None:
    source = _source("calm/interface/refinement/analysis.py")
    function = source.split(
        "def slab_to_conventional_cartesian_map_from_payload", 1
    )[1].split("def _mapped_direction_arrays", 1)[0]

    assert "from_transforms_payload" in function
    assert 'current["M_slab_to_conv_cart"]' in function
    assert 'current["M_conv_to_slab_cart"]' in function
    assert "shear_info" not in function
    assert "R_conv_to_slab" not in function
    assert 'transforms.get("U")' not in function


def test_only_oriented_model_imports_the_raw_slab_constructor() -> None:
    """Physics helpers may use the builder module, but not bypass its model."""
    raw_module = "calm.slab.oriented.builder"
    name = "build_oriented_slab"
    offenders = []
    for path in (ROOT / "calm" / "slab").rglob("*.py"):
        relative = path.relative_to(ROOT)
        if relative.as_posix() == "calm/slab/oriented/model.py":
            continue
        package = ".".join(relative.parts[:-1])
        nodes = tuple(ast.walk(ast.parse(path.read_text(encoding="utf-8"))))
        imports = {}
        for node in nodes:
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if node.level:
                    module = resolve_name("." * node.level + module, package)
                for alias in node.names:
                    imported = f"{module}.{alias.name}"
                    if module == raw_module and alias.name in (name, "*"):
                        offenders.append(f"{relative}:{node.lineno}")
                    imports[alias.asname or alias.name] = imported
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    head = alias.name.split(".")[0]
                    imports[alias.asname or head] = alias.name if alias.asname else head
        for node in nodes:
            if isinstance(node, ast.Attribute) and node.attr == name:
                head, *tail = ast.unparse(node.value).split(".")
                if ".".join([imports.get(head, head), *tail]) == raw_module:
                    offenders.append(f"{relative}:{node.lineno}")
    assert not offenders, "Raw slab constructor bypasses the model: " + ", ".join(offenders)


@pytest.mark.parametrize("target_width", [None, 2.0])
def test_oriented_slab_wrapper_stamps_canonical_transforms(monkeypatch, target_width) -> None:
    pytest.importorskip("ase")
    pytest.importorskip("spglib")
    import numpy as np
    from ase.build import bulk as ase_bulk

    from calm.bulk.bulk import Bulk
    from calm.slab.oriented import model
    from calm.slab.slab import Slab, SlabSpec, get_oriented_slab_transforms_json

    source = Bulk(ase_bulk("Cu", "fcc", a=3.6, cubic=True))
    build = model.build_oriented_slab
    built = []

    def tracked(*args, **kwargs):
        result = build(*args, **kwargs)
        built.append(result.slab)
        return result

    monkeypatch.setattr(model, "build_oriented_slab", tracked)
    slab = Slab(source, SlabSpec(miller=(-1, 1, 1), n_layers=2, target_width=target_width))
    assert built
    canonical = built[-1]
    assert get_oriented_slab_transforms_json(slab.atoms) == (
        get_oriented_slab_transforms_json(canonical)
    )
    assert slab.atoms.get_chemical_formula() == canonical.get_chemical_formula()
    np.testing.assert_allclose(slab.atoms.cell.array, canonical.cell.array, atol=2e-8, rtol=0)
    np.testing.assert_allclose(
        np.sort(slab.atoms.positions[:, 2]), np.sort(canonical.positions[:, 2]),
        atol=2e-8, rtol=0,
    )
    _assert_signed_current_payload(slab.atoms, source, (-1, 1, 1), slab.Nlay)
    if target_width is not None:
        assert slab.slab_width >= target_width


def test_selected_and_enumerated_cuts_use_the_same_finite_route(monkeypatch) -> None:
    pytest.importorskip("ase")
    pytest.importorskip("spglib")
    import numpy as np
    from ase.build import bulk as ase_bulk

    import calm
    from calm.bulk.bulk import Bulk
    from calm.slab.oriented import _finite_cut, model
    from calm.slab.oriented.terminations import build_slab_with_termination
    from calm.slab.slab import get_oriented_slab_transforms_json

    material = calm.Material.from_ase(ase_bulk("Cu", "fcc", a=3.6, cubic=True))
    source = Bulk(material.to_ase())
    hkl = (-1, 1, 1)
    build = model.build_oriented_slab
    shift = _finite_cut._shift_periodic_cut
    verify = _finite_cut._verify_cut_images
    builds, seams, verified = [], [], []

    def tracked_build(*args, **kwargs):
        result = build(*args, **kwargs)
        builds.append((kwargs["layers"], result.block))
        return result

    def tracked_seam(block, cut_fractional, *, repeat_count):
        assert any(count == repeat_count and block is candidate for count, candidate in builds)
        seams.append((repeat_count, cut_fractional))
        return shift(block, cut_fractional, repeat_count=repeat_count)

    def tracked_verify(one, repeated, shifted, cut, *, repeat_count):
        verify(one, repeated, shifted, cut, repeat_count=repeat_count)
        verified.append((repeat_count, cut))

    monkeypatch.setattr(model, "build_oriented_slab", tracked_build)
    monkeypatch.setattr(_finite_cut, "_shift_periodic_cut", tracked_seam)
    monkeypatch.setattr(_finite_cut, "_verify_cut_images", tracked_verify)
    surface = calm.generate_surfaces(material, miller=hkl, layers=2, vacuum=2.0)[0]
    assert seams and seams == verified
    assert all(count == 2 for count, _ in seams)
    cut = seams[0]
    builds.clear()
    seams.clear()
    verified.clear()
    selected, _ = build_slab_with_termination(
        source, hkl, 2, termination_shift=surface.termination_shift, vacuum=2.0,
    )
    assert seams == verified == [cut]
    enumerated = surface.to_ase()
    assert np.array_equal(selected.numbers, enumerated.numbers)
    np.testing.assert_allclose(selected.cell.array, enumerated.cell.array, atol=2e-8, rtol=0)
    np.testing.assert_allclose(selected.positions, enumerated.positions, atol=2e-8, rtol=0)
    assert get_oriented_slab_transforms_json(selected) == (
        get_oriented_slab_transforms_json(enumerated)
    )
    _assert_signed_current_payload(enumerated, source, hkl, 2)


def _assert_signed_current_payload(atoms, source, hkl, layers):
    import numpy as np

    from calm.slab.oriented.transforms import (
        ORIENTED_SLAB_TRANSFORMS_INFO_KEY, from_transforms_payload,
    )
    from calm.slab.slab import get_oriented_slab_transforms_json, parse_oriented_slab_transforms_json

    payload = atoms.info[ORIENTED_SLAB_TRANSFORMS_INFO_KEY]
    assert tuple(payload["hkl"]) == hkl and payload["layers"] == layers
    serialized = get_oriented_slab_transforms_json(atoms.copy())
    assert parse_oriented_slab_transforms_json(serialized) == payload
    assert from_transforms_payload(payload).json == serialized
    rotation = np.asarray(payload["R_conv_to_slab"])
    normal = np.linalg.solve(source.conv.cell.array, hkl)
    np.testing.assert_allclose(rotation @ (normal / np.linalg.norm(normal)), (0, 0, 1), atol=2e-8)
    assert np.linalg.det(rotation) == pytest.approx(1.0)
    assert np.linalg.det(atoms.cell.array) > 0
