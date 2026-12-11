"""Standalone Surface snapshot and M00b geometry parity tests."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from ase import Atoms

from calm.bulk.material import Material
from calm.slab.surface import Surface, SurfaceCollection, generate_surfaces
from calm.structure.tutorials import tutorial_structure


FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "material"
    / "m00b_surfaces.json"
)


def _expected_surfaces():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data["generation"], data["surfaces"]


def test_all_m00b_slabs_match_full_geometry_identity_and_vacuum_convention() -> None:
    generation, expected_surfaces = _expected_surfaces()
    actual = []
    for key in ("lif", "li2o"):
        material = Material.from_ase(tutorial_structure(key))
        surfaces = generate_surfaces(
            material,
            miller=tuple(generation["miller"]),
            layers=generation["layers"],
            vacuum=generation["requested_vacuum_per_side_A"],
        )
        assert isinstance(surfaces, SurfaceCollection)
        actual.extend(surfaces)

    assert len(actual) == len(expected_surfaces) == 3
    for surface, expected in zip(actual, expected_surfaces, strict=True):
        atoms = surface.to_ase()
        geometry = expected["geometry"]
        assert surface.material.formula == (
            "LiF" if expected["material"] == "lif" else "Li2O"
        )
        assert surface.miller == tuple(expected["miller"])
        assert surface.termination_shift == expected["termination_shift"]
        assert surface.termination_top == expected["termination_top"]
        assert surface.termination_bottom == expected["termination_bottom"]
        assert surface.termination_identity == expected["termination_identity"]
        assert surface.termination_top_identity == expected["termination_top_identity"]
        assert surface.termination_bottom_identity == expected["termination_bottom_identity"]
        assert surface.termination_pair_identity == expected["termination_pair_identity"]
        np.testing.assert_array_equal(atoms.numbers, geometry["atomic_numbers"])
        np.testing.assert_array_equal(atoms.cell.array, geometry["cell_ASE_rows_A"])
        np.testing.assert_array_equal(atoms.positions, geometry["cartesian_positions_A"])
        np.testing.assert_array_equal(atoms.pbc, geometry["pbc"])
        assert atoms.pbc.tolist() == [True, True, True]
        assert surface.layers == expected["layers"]
        assert surface.area == pytest.approx(expected["area_A2"], abs=1e-13)
        assert surface.thickness == pytest.approx(expected["thickness_A"], abs=1e-13)
        assert surface.vacuum_per_side == expected["vacuum_per_side_A"]
        assert surface.vacuum == expected["total_vacuum_A"]
        assert surface.vacuum == pytest.approx(2.0 * surface.vacuum_per_side)
        assert surface.scientific_id == expected["scientific_id"]
        assert surface.transforms == expected["transform"]
        expected_basis = np.asarray(atoms.cell.array[:2, :2].T, dtype=float)
        np.testing.assert_array_equal(surface.basis, expected_basis)
        normal = np.cross(atoms.cell.array[0], atoms.cell.array[1])
        normal /= np.linalg.norm(normal)
        np.testing.assert_array_equal(surface.normal, normal)
        assert surface.scientific_id == expected["scientific_id"]


def test_generation_is_deterministic_and_raw_ase_matches_material() -> None:
    atoms = tutorial_structure("li2o")
    first = generate_surfaces(atoms, miller=(1, 0, 0), layers=4, vacuum=15.0)
    second = generate_surfaces(
        Material.from_ase(atoms), miller=(1, 0, 0), layers=4, vacuum=15.0
    )
    assert [item.scientific_id for item in first] == [
        item.scientific_id for item in second
    ]
    assert [item.termination_shift for item in first] == [0, 1]
    assert [item.termination_shift for item in second] == [0, 1]


def test_surface_input_and_export_are_detached_including_nested_info() -> None:
    atoms = tutorial_structure("lif")
    original_positions = atoms.positions.copy()
    surfaces = generate_surfaces(atoms, miller=(1, 0, 0), layers=4, vacuum=15.0)
    surface = surfaces[0]
    identity = surface.scientific_id
    atoms.positions[0, 0] += 1.0

    exported = surface.to_ase()
    original = exported.positions.copy()
    exported.positions[0, 0] += 2.0
    exported.info["calm_oriented_slab_transforms"]["vacuum_info"]["vacuum_per_side"] = 999
    fresh = surface.to_ase()
    np.testing.assert_array_equal(fresh.positions, original)
    assert fresh.info["calm_oriented_slab_transforms"]["vacuum_info"]["vacuum_per_side"] == 15.0
    assert surface.scientific_id == identity
    assert not np.array_equal(atoms.positions, original_positions)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"miller": (0, 0, 0), "layers": 4},
        {"miller": (1, 0, 0), "layers": 0},
        {"miller": (1, 0, 0), "thickness": 5.0, "layers": 4},
        {"miller": (1, 0, 0)},
        {"miller": (1.0, 0, 0), "layers": 4},
        {"miller": (1, 0, 0), "layers": 4, "vacuum": -1.0},
        {"miller": (1, 0, 0), "layers": 4, "vacuum": float("nan")},
    ],
)
def test_invalid_generation_inputs_fail_closed(kwargs: dict) -> None:
    with pytest.raises((TypeError, ValueError)):
        generate_surfaces(tutorial_structure("lif"), **kwargs)


def test_target_thickness_reuses_baseline_layer_retry_and_per_side_vacuum() -> None:
    surfaces = generate_surfaces(
        tutorial_structure("lif"), miller=(1, 0, 0), thickness=6.0, vacuum=0.0
    )
    assert len(surfaces) == 1
    assert surfaces[0].layers == 4
    assert surfaces[0].thickness >= 6.0 - 1e-4
    assert surfaces[0].generation["size_mode"] == "thickness"
    assert surfaces[0].generation["target_thickness_A"] == 6.0
    assert surfaces[0].generation["width_tolerance_A"] == 1e-4
    assert surfaces[0].generation["max_n_layers"] == 10
    assert surfaces[0].vacuum_per_side == 0.0
    assert surfaces[0].vacuum == pytest.approx(2.0417135738397736, abs=1e-12)

    small_padding = generate_surfaces(
        tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=1e-6
    )[0]
    assert small_padding.thickness == pytest.approx(6.125140721519321, abs=1e-12)
    assert small_padding.wrapped_atom_span < small_padding.thickness
    assert small_padding.vacuum == pytest.approx(2e-6, abs=1e-10)


def test_target_thickness_uses_conventional_miller_frame_and_baseline_cap() -> None:
    # In the conventional FCC LiF cell, d_111 is less than 24 Å and its planner
    # requires more than ten repeats. The unchanged baseline planner must fail
    # at its existing cap instead of silently expanding that policy.
    with pytest.raises(ValueError, match="max_n_layers=10"):
        generate_surfaces(
            tutorial_structure("lif"),
            miller=(1, 1, 1),
            thickness=24.0,
            vacuum=10.0,
        )


def test_target_thickness_conventional_frame_plans_on_standardized_cell() -> None:
    source = Atoms(
        numbers=[14],
        positions=[[0, 0, 0]],
        cell=[[12, 0, 0], [0, 5, 0], [0, 0, 3]],
        pbc=True,
    )
    material = Material.from_ase(source)
    conventional = material.conventional_atoms()
    # The input has an unusually long third row, while the canonical
    # conventional setting reorders the rows to lengths 3,5,12. The Miller-c
    # width estimate must use the conventional cell, not the raw input row.
    result = generate_surfaces(
        material, miller=(0, 0, 1), thickness=8.0, vacuum=10.0
    )
    assert result
    assert all(surface.generation["size_mode"] == "thickness" for surface in result)
    assert all(surface.layers == 2 for surface in result)
    assert np.isclose(np.linalg.norm(conventional.cell.array[2]), 12.0)
    assert np.isclose(np.linalg.norm(source.cell.array[2]), 3.0)


def test_surface_identity_has_independently_reviewed_m00b_golden() -> None:
    generation, expected = _expected_surfaces()
    lif = generate_surfaces(
        Material.from_ase(tutorial_structure("lif")),
        miller=tuple(generation["miller"]),
        layers=generation["layers"],
        vacuum=generation["requested_vacuum_per_side_A"],
    )[0]
    assert lif.scientific_id == (
        "science:surface:v1:"
        "d60c9f9c08ef7a76e0d910be3949ca39426377affbaff2bda47dfa317030845e"
    )


def test_negative_unreduced_miller_retains_kernel_resolved_orientation() -> None:
    surface = generate_surfaces(
        tutorial_structure("lif"), miller=(-2, 0, 0), layers=4, vacuum=15.0
    )[0]
    assert surface.miller == (-1, 0, 0)
    assert surface.generation["requested_miller"] == [-2, 0, 0]
    assert surface.transforms["hkl"] == [-1, 0, 0]


def test_surface_owner_is_project_independent() -> None:
    surface = generate_surfaces(
        Material.from_ase(tutorial_structure("lif")),
        miller=(1, 0, 0),
        layers=4,
        vacuum=15.0,
    )[0]
    assert isinstance(surface, Surface)
    assert surface.material.formula == "LiF"
    assert len(surface.to_ase()) == 8
