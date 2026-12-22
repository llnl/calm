"""Standalone Interface construction against the frozen M00a build evidence."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from calm.interface.search import search_interfaces
from calm.interface.settings import SearchSettings
from calm.structure.tutorials import tutorial_structure
from calm.slab.surface import generate_surfaces


FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/interface/m00a_b01_built_interface.json"


@pytest.fixture(scope="module")
def candidates():
    a = generate_surfaces(
        tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    b = generate_surfaces(
        tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_bottom="O", termination_shift=1)
    result = search_interfaces(
        a,
        b,
        settings=SearchSettings(
            max_principal_strain=0.15,
            max_atoms=1000,
            max_supercell_index=12,
            max_candidates=500,
            mismatch_weight=0.5,
            cond_max=1_000_000.0,
        ),
    )
    return result


def _baseline():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["baseline_interface"]


def test_m00a_selected_candidate_build_matches_frozen_geometry(candidates):
    expected = _baseline()
    candidate = candidates[expected["candidate_rank"]]
    assert candidate.pair_identity == expected["candidate_pair_identity"]
    assert candidate.supercell_a.tolist() == expected["supercell_a_N_tot"]
    assert candidate.supercell_b.tolist() == expected["supercell_b_N_tot"]

    settings = dict(expected["settings"])
    # Frozen M00a records the historical external-vacuum geometry. Keep the
    # record unchanged and construct an equivalent new bicrystal fixture using
    # its former outer-vacuum length as the second contact distance.
    settings["periodic_gap"] = settings.pop("vacuum")
    built = candidate.build(**settings)
    atoms = built.to_ase()
    assert built.n_atoms == expected["n_atoms"] == 88
    assert atoms.numbers.tolist() == expected["numbers"]
    assert atoms.pbc.tolist() == expected["pbc"] == [True, True, True]
    np.testing.assert_allclose(atoms.cell.array[:2], expected["cell_ASE_rows_A"][:2], atol=1e-12, rtol=0)
    normal = np.cross(atoms.cell.array[0], atoms.cell.array[1])
    normal /= np.linalg.norm(normal)
    actual_fractional_z = atoms.positions @ normal
    baseline_fractional_z = (
        np.asarray(expected["cartesian_positions_A"], dtype=float) @ normal
    )
    a_indices = np.asarray(expected["side_a_indices"], dtype=int)
    b_indices = np.asarray(expected["side_b_indices"], dtype=int)
    actual_extent_a = np.ptp(actual_fractional_z[a_indices])
    actual_extent_b = np.ptp(actual_fractional_z[b_indices])
    baseline_extent_a = np.ptp(baseline_fractional_z[a_indices])
    baseline_extent_b = np.ptp(baseline_fractional_z[b_indices])
    assert actual_extent_a == pytest.approx(baseline_extent_a, abs=1e-12)
    assert actual_extent_b == pytest.approx(baseline_extent_b, abs=1e-12)
    in_plane_fractional = atoms.positions @ np.linalg.inv(atoms.cell.array)
    expected_fractional = (
        np.asarray(expected["cartesian_positions_A"], dtype=float)
        @ np.linalg.inv(np.asarray(expected["cell_ASE_rows_A"], dtype=float))
    )
    # The frozen record may pick a different periodic image at a cell face.
    # Compare each ordered site's in-plane displacement on the torus.
    delta_xy = in_plane_fractional[:, :2] - expected_fractional[:, :2]
    np.testing.assert_allclose(delta_xy - np.rint(delta_xy), 0.0, atol=1e-12, rtol=0)
    assert atoms.cell.lengths()[2] == pytest.approx(
        sum(np.ptp(atoms.positions[index, 2]) for index in (built.side_a_indices, built.side_b_indices)) + settings["gap"] + settings["periodic_gap"]
    )
    assert built.area_A2 == pytest.approx(expected["area_A2"], abs=1e-12)
    assert built.formula == expected["formula"]
    assert built.side_a_indices.tolist() == expected["side_a_indices"]
    assert built.side_b_indices.tolist() == expected["side_b_indices"]
    np.testing.assert_array_equal(
        atoms.info["calm:interface_construction"]["supercell_a_N_tot"],
        expected["supercell_a_N_tot"],
    )

    deformation = atoms.info["calm:slab_deformation_accounting"]
    for side in ("lower", "upper"):
        for matrix in ("F_construction_slab", "F_interface_slab", "F_total_slab"):
            np.testing.assert_allclose(
                deformation[side][matrix],
                expected["deformation_accounting"][side][matrix],
                atol=1e-12,
                rtol=0,
            )


def test_membership_is_ordered_exact_and_disjoint(candidates):
    built = candidates[0].build()
    atoms = built.to_ase()
    a_idx, b_idx = built.side_a_indices, built.side_b_indices
    assert len(a_idx) == 40 and len(b_idx) == 48
    assert np.intersect1d(a_idx, b_idx).size == 0
    assert sorted(np.concatenate((a_idx, b_idx)).tolist()) == list(range(88))
    assert np.count_nonzero(atoms.numbers[a_idx] == 3) == 20
    assert np.count_nonzero(atoms.numbers[a_idx] == 9) == 20
    assert np.count_nonzero(atoms.numbers[b_idx] == 3) == 32
    assert np.count_nonzero(atoms.numbers[b_idx] == 8) == 16
    assert built.side_a_indices.flags.writeable
    assert built.side_b_indices.flags.writeable


@pytest.mark.parametrize("alpha,unstretched_side", [(0.0, "a"), (1.0, "b")])
def test_alpha_endpoints_preserve_partition_meaning(candidates, alpha, unstretched_side):
    built = candidates[0].build(alpha=alpha)
    strain = built.strain_state
    np.testing.assert_allclose(strain["F_A"] if unstretched_side == "a" else strain["F_B"], np.eye(3), atol=1e-12)
    np.testing.assert_allclose(
        strain["F_A"] @ candidates[0]._matching_slab_a_atoms.cell.array.T
        if unstretched_side == "a"
        else strain["F_B"] @ candidates[0]._matching_slab_b_atoms.cell.array.T,
        (candidates[0]._matching_slab_a_atoms.cell.array.T if unstretched_side == "a" else candidates[0]._matching_slab_b_atoms.cell.array.T),
        atol=1e-12,
    )


def test_explicit_non_pareto_candidate_builds_its_exact_maps(candidates):
    candidate = candidates[2]
    assert not candidate.is_pareto
    maps = (candidate.supercell_a.copy(), candidate.supercell_b.copy())
    built = candidate.build(alpha=0.5, gap=2.0, periodic_gap=18.0)
    metadata = built.to_ase().info["calm:interface_construction"]
    np.testing.assert_array_equal(metadata["supercell_a_N_tot"], maps[0])
    np.testing.assert_array_equal(metadata["supercell_b_N_tot"], maps[1])
    assert built.candidate is candidate


def test_common_cell_contact_gaps_and_periodic_translation(candidates):
    candidate = candidates[0]
    baseline = candidate.build(gap=1.5)
    unequal = candidate.build(gap=1.5, periodic_gap=2.5)
    more_gap = candidate.build(gap=2.5)
    translated = candidate.build(translation=(1.25, -0.25))
    base_atoms = baseline.to_ase()
    assert unequal.to_ase().cell.lengths()[2] - base_atoms.cell.lengths()[2] == pytest.approx(1.0)
    assert more_gap.to_ase().cell.lengths()[2] - base_atoms.cell.lengths()[2] == pytest.approx(2.0)
    np.testing.assert_allclose(translated.to_ase().cell.array, base_atoms.cell.array, atol=1e-12)
    assert translated.translation == pytest.approx((0.25, 0.75))
    assert baseline.stage == "built"
    built_atoms = baseline.to_ase()
    heights = [
        np.ptp(built_atoms.positions[baseline.side_a_indices, 2]),
        np.ptp(built_atoms.positions[baseline.side_b_indices, 2]),
    ]
    observed_gap = built_atoms.positions[baseline.side_b_indices, 2].min() - built_atoms.positions[baseline.side_a_indices, 2].max()
    assert observed_gap == pytest.approx(1.5, abs=1e-10)
    assert built_atoms.cell.lengths()[2] - sum(heights) - observed_gap == pytest.approx(1.5, abs=1e-10)
    assert unequal.periodic_gap == pytest.approx(2.5)
    assert np.all(built_atoms.pbc)
    translation = candidate.build(translation=(0.125, 0.25))
    delta = translation.to_ase().positions[translation.side_b_indices] - baseline.to_ase().positions[baseline.side_b_indices]
    fractional_delta = delta[:, :2] @ np.linalg.inv(base_atoms.cell.array[:2, :2])
    fractional_delta %= 1.0
    np.testing.assert_allclose(
        fractional_delta,
        np.broadcast_to((0.125, 0.25), fractional_delta.shape),
        atol=1e-10,
    )


@pytest.mark.parametrize(
    "settings",
    [
        {"alpha": -0.1},
        {"alpha": 1.1},
        {"gap": -1.0},
        {"vacuum": float("nan")},
        {"translation": (0.0, float("inf"))},
        {"translation": (0.0,)},
    ],
)
def test_build_rejects_invalid_controls(candidates, settings):
    with pytest.raises((TypeError, ValueError)):
        candidates[0].build(**settings)


def test_interface_and_ase_export_are_detached_and_persistence_free(candidates):
    interface = candidates[0].build()
    export = interface.to_ase()
    original_position = interface.to_ase().positions[0].copy()
    export.positions[0] += 10.0
    export.info.clear()
    np.testing.assert_array_equal(interface.to_ase().positions[0], original_position)
    assert interface.to_ase().info
    with pytest.raises(AttributeError, match="immutable"):
        interface._scientific_id = "changed"
    cell = interface.cell
    cell[:] = 0.0
    assert not np.allclose(interface.cell, 0.0)
    settings = interface.settings
    assert settings.alpha == 0.5
    assert interface.scientific_id.startswith("science:interface:v1:")
    assert interface.to_dict()["candidate_id"] == candidates[0].scientific_id
    assert "project" not in repr(interface).lower()


def test_legacy_build_interface_remains_operational(candidates):
    from calm.interface.config import InterfaceBuildConfig
    from calm.interface.pipeline import build_interface, compute_strain_state

    candidate = candidates[0]
    prototype = candidate.group_prototype
    result = build_interface(
        prototype,
        compute_strain_state(prototype),
        InterfaceBuildConfig(z_padding=1.5, vacuum_padding=15.0),
    )
    assert result.n_atoms == 88
    assert result.to_ase().cell.lengths()[2] > 0
    assert result.area == pytest.approx(result.area())
    assert result.prototype_uid == prototype.prototype_uid
    assert result.strained_uid == result.atoms.info["calm:strained_uid"]
    source_slab_position = result.slab_a.atoms.positions[0].copy()
    prototype.slab_a.atoms.positions[0] += 3.0
    np.testing.assert_array_equal(result.slab_a.atoms.positions[0], source_slab_position)
    old_area = result.area()
    area_value = result.area
    result.atoms.cell[0] *= 2.0
    assert float(result.area) == pytest.approx(2.0 * old_area)
    assert result.area() == pytest.approx(2.0 * old_area)
    assert area_value() == pytest.approx(2.0 * old_area)
    assert result.area_A2 == pytest.approx(2.0 * old_area)
