"""Independent CIF-frame geometry qualification, not a new public Surface ID."""
import json
import subprocess
import sys
import warnings
from hashlib import sha256
from io import BytesIO, StringIO

import numpy as np
import pytest

pytest.importorskip("ase")
pytest.importorskip("spglib")

from ase.io import read

from design import s04b_unlike_pilot as pilot
from test_oblique_cut_oracle import _assert_same_motif, _enumerated_sites

TOL = 2e-8


@pytest.fixture(scope="module")
def experiment():
    cifs = tuple((pilot.FIXTURES / f"{s[0]}.cif").read_bytes() for s in pilot.SOURCES)
    snapshot, viewer = pilot.build_demo(cifs)
    return json.loads(snapshot), viewer


def _raw(cif):
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="crystal system 'triclinic' is not interpreted for space group Spacegroup")
        return read(BytesIO(cif.encode()), format="cif", fractional_occupancies=True)


def _with_raw_origin(raw, rotation, raw_cell, hkl, choose_gap):
    raw_recip = np.linalg.solve(raw.cell.array, hkl)
    np.testing.assert_allclose(rotation @ raw_recip / np.linalg.norm(raw_recip), [0, 0, 1], atol=TOL, rtol=0)
    np.testing.assert_allclose(rotation @ rotation.T, np.eye(3), atol=TOL, rtol=0)
    assert np.linalg.det(rotation) == pytest.approx(1, abs=TOL)
    d = 1 / np.linalg.norm(raw_recip)
    assert raw_cell[2, 2] == pytest.approx(d, abs=TOL)
    z_phase = ((raw.positions @ (rotation[2] / d)) % 1)
    z_phase[np.abs(z_phase - 1) < TOL] = 0
    heights = np.unique(np.round(z_phase, 10))
    base = float(heights.min())
    offsets = heights - base
    if choose_gap == "A":
        i = 10
    else:
        i = int(np.searchsorted(offsets, 0.25)) - 1
    bracket = offsets[i:i+2]
    phase = float(np.mean(bracket))
    return d, bracket, phase, phase * raw_cell[2] + [0, 0, base * d]


def _cif_index_oracle(raw, rows, rotation, expected_rows):
    intended = expected_rows @ raw.cell.array @ rotation.T
    u = rows[:, :2] @ np.linalg.inv(intended[:, :2])
    np.testing.assert_allclose(u, np.rint(u), atol=TOL, rtol=0)
    assert abs(np.linalg.det(np.rint(u))) == pytest.approx(1, abs=TOL)
    return intended[:, :2]


def test_strain_affine_split_and_independent_direct_repeat(experiment):
    data, viewer = experiment
    final = data["interface"]
    cell = np.array(final["cell_rows_A"])
    numbers, positions = np.array(final["numbers"]), np.array(final["positions_A"])
    assert final["pbc"] == [True] * 3
    assert len(numbers) == 156
    assembly, matching = data["assembly"], data["matching"]
    ia, ib = [np.array(assembly[f"indices_{s}"]) for s in "AB"]
    np.testing.assert_array_equal(np.r_[ia, ib], np.arange(156))
    assert len(ia) == 52 and len(ib) == 104
    spans, metrics = [], []
    for side, idx, hkl, intended_rows in (
        ("A", ia, (2, 0, 1), np.array([[1, 0, -2], [0, 1, 0]])),
        ("B", ib, (1, 0, 1), np.array([[1, 0, -1], [0, 1, 0]])),
    ):
        src = data[f"source_{side}"]
        raw = _raw(src["cif"])
        assert src["signed_miller_CIF"] == list(hkl)
        assert all(list(x.values()) == [1.0] for x in raw.info.get("occupancy", {}).values())
        r = np.array(src["rotation_from_CIF_to_slab"])
        raw_cell = np.array(src["oblique"]["cell_rows_A"])
        assert np.linalg.norm(raw_cell[2, :2]) > 1
        assert not src["normal_closure_claimed"]
        depth, bracket, phase, origin = _with_raw_origin(raw, r, raw_cell, hkl, side)
        np.testing.assert_allclose(src["cut_bracket_fractional"], bracket, atol=TOL, rtol=0)
        assert src["cut_fractional"] == pytest.approx(phase, abs=TOL)
        n, p = _enumerated_sites(raw, r, raw_cell[:2], depth, origin)
        _assert_same_motif(np.array(src["oblique"]["numbers"]), np.array(src["oblique"]["positions_A"]), n, p, raw_cell[:2])

        # Clip a second prism directly in the *original* CIF lattice with
        # the integer correspondence, not ASE supercell construction.
        index_map = np.asarray(matching[f"N_{side}"])
        planar_rows = (index_map.T @ raw_cell)[:2]
        reference_cell = _cif_index_oracle(raw, planar_rows, r, intended_rows)
        metrics.append(reference_cell @ reference_cell.T)
        ref_n, ref_p = _enumerated_sites(raw, r, planar_rows, depth, origin)
        span = float(np.ptp(ref_p[:, 2]))
        spans.append(span)
        ref_p[:, 2] -= ref_p[:, 2].min()
        if side == "B":
            ref_p[:, :2] += [0.25, 0.125]
            ref_p[:, 2] += spans[0] + 1.7
        _assert_same_motif(numbers[idx], positions[idx], ref_n, ref_p, cell[:2])
        R = np.array(matching[f"R_{side}"])
        F = np.array(matching[f"F_{side}"])
        np.testing.assert_allclose((F @ R @ planar_rows.T).T, cell[:2], atol=TOL, rtol=0)
        assert np.linalg.det(R) == pytest.approx(1, abs=TOL)
        np.testing.assert_allclose(F[2], [0, 0, 1], atol=TOL, rtol=0)
        np.testing.assert_allclose(F[:, 2], [0, 0, 1], atol=TOL, rtol=0)
        assert src["span_A"] == pytest.approx(span, abs=TOL)

    g_a, g_b = metrics
    mismatch = np.sort(0.5 * np.log(np.linalg.eigvals(np.linalg.solve(g_a, g_b))))
    np.testing.assert_allclose(matching["raw_log_mismatch"], mismatch, atol=TOL, rtol=0)
    assert 0.02 < np.max(np.abs(mismatch)) < 0.04
    for side, sign in (("A", 1), ("B", -1)):
        F = np.array(matching[f"F_{side}"])[:2, :2]
        got = np.sort(np.log(np.linalg.svd(F, compute_uv=False)))
        np.testing.assert_allclose(got, np.sort(sign * mismatch / 2), atol=TOL, rtol=0)
    area = np.linalg.norm(np.cross(*cell[:2]))
    assert area == pytest.approx((np.linalg.det(g_a) * np.linalg.det(g_b)) ** 0.25, abs=TOL)

    za, zb = positions[ia, 2], positions[ib, 2]
    np.testing.assert_allclose([zb.min() - za.max(), za.min() + cell[2, 2] - zb.max()], [1.7, 3.3], atol=TOL, rtol=0)
    assert cell[2, 2] == pytest.approx(sum(spans) + 5, abs=TOL)
    ab, ba = assembly["ordered_contacts"]
    assert (ab["before_face"], ab["after_face"], ab["after_periodic_image_z"]) == ("A.top", "B.bottom", 0)
    assert (ba["before_face"], ba["after_face"], ba["after_periodic_image_z"]) == ("B.top", "A.bottom", 1)
    for contact, lower, upper in ((ab, ia, ib), (ba, ib, ia)):
        z = positions[:, 2]
        np.testing.assert_array_equal(contact["top_indices"], lower[abs(z[lower] - z[lower].max()) < TOL])
        np.testing.assert_array_equal(contact["bottom_indices"], upper[abs(z[upper] - z[upper].min()) < TOL])
    assert (ab["top_species"], ab["bottom_species"], ba["top_species"], ba["bottom_species"]) == (["Si", "Si"], ["O"], ["O"], ["Na", "Na"])
    view = read(StringIO(viewer.decode()), format="extxyz")
    np.testing.assert_array_equal(view.numbers, numbers)
    np.testing.assert_allclose(view.positions, positions, rtol=0, atol=5.01e-9)
    assert view.arrays["calm_side"].tolist() == ["A"] * 52 + ["B"] * 104
    assert sha256(viewer).hexdigest() == data["viewer_sha256"]


def test_fresh_process_replay_and_changed_source_is_refused(tmp_path):
    folder = tmp_path / "preview"
    args = [sys.executable, "-m", "design.s04b_unlike_pilot", str(folder)]
    subprocess.run(args, check=True, cwd=pilot.FIXTURES.parents[3])
    subprocess.run([*args, "--reopen"], check=True, cwd=pilot.FIXTURES.parents[3])
    snapshot = folder / pilot.SNAPSHOT
    original = snapshot.read_bytes()
    data = json.loads(original)
    data["source_B"]["cif"] += "\n"
    snapshot.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Unexpected anorthite CIF digest"):
        pilot.reopen(folder)
    snapshot.write_bytes(original)
    viewer = folder / pilot.VIEWER
    viewer.write_bytes(viewer.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="differs from exact replay"):
        pilot.reopen(folder)
