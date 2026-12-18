"""Independent geometry and standalone replay of the one S04A pilot case."""

import json
import subprocess
import sys
from hashlib import sha256
from io import StringIO
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("ase")
pytest.importorskip("spglib")

from ase.io import read

import calm
from calm.interface._oblique_pilot import (
    _PilotEvidenceError,
    _reopen_pilot,
    _run_pilot,
    _save_pilot,
)
from calm.slab.oriented.termination_identity import StackingOrderExhausted
from test_oblique_cut_oracle import (
    ALBITE,
    TOL_A,
    _assert_same_motif,
    _bulk,
    _enumerated_sites,
    _independent_frame,
)

_HKL = (1, 1, 1)
_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def pilot():
    return _run_pilot(ALBITE.read_bytes(), named_gap="albite-111-gap-10")


def test_pilot_matches_direct_parent_images_and_ordered_contact_geometry(pilot):
    data = json.loads(pilot.snapshot)
    _, bulk = _bulk("albite")
    assert tuple(data["source"]["conventional_miller_signed"]) == _HKL
    r = np.array(data["source"]["oriented_rotation"])
    block = data["oblique_source_cut"]
    raw_cell = np.array(block["cell_rows_A"])
    parent, d, m = _independent_frame(bulk, _HKL, r, raw_cell, 1)
    assert tuple(data["source"]["primitive_miller_signed"]) == tuple(m)
    assert np.linalg.norm(raw_cell[2, :2]) == pytest.approx(6.633971526, abs=1e-8)
    assert data["selected_gap"]["normal_closure_claimed"] is False
    assert data["selected_gap"]["exact_stored_advance_order"] > 96
    assert data["selected_gap"]["directed_face_order"] == [-1, 1]
    assert data["selected_gap"]["resolved_gap_count"] == 26

    # Independently project the primitive atoms onto the signed conventional
    # normal and clip 3D bulk lattice images in the resulting Cartesian prism.
    normal = r[2, :]
    height = bulk.prim.positions @ normal
    reduced = np.remainder(height, d)
    reduced[np.isclose(reduced, d, atol=TOL_A, rtol=0)] = 0
    base = float(reduced.min())
    num, den = data["selected_gap"]["cut_fractional"]
    phase = num / den
    assert phase == pytest.approx(0.28748, rel=0, abs=1e-9)
    origin = phase * raw_cell[2] + [0, 0, base]
    ref_numbers, ref = _enumerated_sites(parent, r, raw_cell[:2], d, origin)
    assert len(ref_numbers) == 26
    _assert_same_motif(
        np.array(block["numbers"]),
        np.array(block["positions_A"]),
        ref_numbers,
        ref,
        raw_cell[:2],
    )

    finite = data["finite_boundary_slab"]
    info = data["boundary_transform"]["vacuum_info"]
    assert info["canonicalization_mode"] == "boundary_reembedding"
    assert info["canonicalization_applies_physical_strain"] is False
    np.testing.assert_array_equal(finite["cell_rows_A"][:2], raw_cell[:2])
    np.testing.assert_allclose(finite["cell_rows_A"][2][:2], [0, 0], rtol=0, atol=0)
    centered_ref = ref.copy()
    centered_ref[:, 2] += 2.0 - ref[:, 2].min()
    _assert_same_motif(
        np.array(finite["numbers"]),
        np.array(finite["positions_A"]),
        ref_numbers,
        centered_ref,
        raw_cell[:2],
    )

    matching = data["matching"]
    assert matching["implementation"] == "primitive_coupled_pair_v2"
    assert len(matching["all_pair_keys"]) == 2
    assert matching["selected_pair_key"] == [0, 1, 1, 0, 0, 1, 1, 0]
    assert matching["selected_pair_key"] != matching["all_pair_keys"][0]
    for key in ("N_A3", "N_B3"):
        np.testing.assert_array_equal(matching[key], np.eye(3))
    for key in ("F_A3", "F_B3"):
        np.testing.assert_allclose(
            np.linalg.svd(matching[key], compute_uv=False), 1, atol=TOL_A
        )

    built = data["interface"]
    cell = np.array(built["cell_rows_A"])
    numbers = np.array(built["numbers"])
    positions = np.array(built["positions_A"])
    assert built["pbc"] == [True, True, True]
    assert len(positions) == 52
    assert np.linalg.norm(np.cross(*cell[:2])) == pytest.approx(
        np.linalg.norm(np.cross(*raw_cell[:2])), rel=0, abs=TOL_A
    )
    ref_depth = ref[:, 2] - ref[:, 2].min()
    height = float(ref_depth.max())
    assert cell[2, 2] == pytest.approx(2 * height + 1.7 + 3.3, rel=0, abs=TOL_A)
    placement = data["placement"]
    ia, ib = np.array(placement["A_indices"]), np.array(placement["B_indices"])
    np.testing.assert_array_equal(np.r_[ia, ib], np.arange(52))
    expected_a = np.column_stack((ref[:, :2], ref_depth))
    expected_b = expected_a + [0.25, 0.125, height + 1.7]
    _assert_same_motif(numbers[ia], positions[ia], ref_numbers, expected_a, cell[:2])
    _assert_same_motif(numbers[ib], positions[ib], ref_numbers, expected_b, cell[:2])
    contacts = placement["ordered_contacts"]
    assert [
        (c["before_face"], c["after_face"], c["after_periodic_image_z"])
        for c in contacts
    ] == [
        ("A.top", "B.bottom", 0),
        ("B.top", "A.bottom", 1),
    ]
    assert [c["normal_gap_A"] for c in contacts] == pytest.approx([1.7, 3.3], abs=TOL_A)
    for c, lower, upper in ((contacts[0], ia, ib), (contacts[1], ib, ia)):
        assert c["top_species"] == ["Si"] and c["bottom_species"] == ["Na"]
        assert c["top_indices"] == [int(lower[np.argmax(positions[lower, 2])])]
        assert c["bottom_indices"] == [int(upper[np.argmin(positions[upper, 2])])]

    exported = read(StringIO(pilot.viewer.decode("utf-8")), format="extxyz")
    np.testing.assert_array_equal(exported.numbers, numbers)
    np.testing.assert_allclose(exported.positions, positions, rtol=0, atol=5.01e-9)
    np.testing.assert_allclose(exported.cell.array, cell, rtol=0, atol=5.01e-9)
    assert exported.arrays["calm_side"].tolist() == ["A"] * 26 + ["B"] * 26
    assert sha256(pilot.viewer).hexdigest() == data["viewer"]["sha256"]


def test_clean_process_reopens_both_artifacts_byte_for_byte(pilot, tmp_path):
    target = tmp_path / "pilot"
    _save_pilot(target, pilot)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from pathlib import Path; from sys import argv; from hashlib import sha256; "
                "from calm.interface._oblique_pilot import _reopen_pilot;"
                "e=_reopen_pilot(Path(argv[1]));"
                "print(sha256(e.snapshot).hexdigest(), sha256(e.viewer).hexdigest())"
            ),
            str(target),
        ],
        cwd=_ROOT,
        capture_output=True,
        check=True,
        text=True,
    )
    assert result.stdout.split() == [
        sha256(pilot.snapshot).hexdigest(),
        sha256(pilot.viewer).hexdigest(),
    ]
    assert (target / "oblique-pilot.json").read_bytes() == pilot.snapshot
    assert (target / "interface.extxyz").read_bytes() == pilot.viewer
    with pytest.raises(FileExistsError):
        _save_pilot(target, pilot)


@pytest.mark.parametrize(
    "case", ["unknown-version", "swapped-contacts", "forged-viewer", "extra-field"]
)
def test_fresh_replay_rejects_drift_even_when_a_checksum_is_edited(
    pilot, tmp_path, case
):
    target = tmp_path / "pilot"
    _save_pilot(target, pilot)
    snapshot = target / "oblique-pilot.json"
    payload = json.loads(snapshot.read_bytes())
    if case == "unknown-version":
        payload["version"] = 2
    elif case == "swapped-contacts":
        payload["placement"]["ordered_contacts"].reverse()
    elif case == "extra-field":
        payload["extra"] = "not in the versioned schema"
    else:
        viewer = target / "interface.extxyz"
        edited = viewer.read_bytes() + b"\n"
        viewer.write_bytes(edited)
        payload["viewer"]["sha256"] = sha256(edited).hexdigest()
    snapshot.write_bytes(
        (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode(
            "utf-8"
        )
    )
    with pytest.raises(
        _PilotEvidenceError, match="pilot envelope|regenerated evidence"
    ):
        _reopen_pilot(target)
    if case == "forged-viewer":
        snapshot.write_bytes(pilot.snapshot)
        with pytest.raises(_PilotEvidenceError, match="Viewer export differs"):
            _reopen_pilot(target)


def test_pilot_cannot_change_v2_routing_and_admits_no_unverified_source(
    pilot, tmp_path
):
    raw, _ = _bulk("albite")
    with pytest.raises(StackingOrderExhausted, match="max_order=96"):
        calm.generate_surfaces(
            calm.Material.from_ase(raw, property_policy="original_only"),
            miller=_HKL,
            layers=2,
        )
    with pytest.raises(_PilotEvidenceError, match="exact qualified low-albite"):
        _run_pilot(ALBITE.read_bytes() + b"\n")
    with pytest.raises(_PilotEvidenceError, match="Unsupported named gap"):
        _run_pilot(ALBITE.read_bytes(), named_gap="gap-11")

    project_path = tmp_path / "preview.calm"
    _save_pilot(project_path, pilot)
    manifest_before = {p.name: p.read_bytes() for p in project_path.iterdir()}
    with pytest.raises((FileNotFoundError, ValueError)):
        calm.open_project(project_path, read_only=True)
    assert {p.name: p.read_bytes() for p in project_path.iterdir()} == manifest_before
