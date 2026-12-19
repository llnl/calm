"""Opt-in reporting through the selected public Surface, with raw bulk indices."""

from copy import deepcopy
from io import BytesIO
from itertools import product
import json

from ase.io import read
import numpy as np
import pytest

import calm
from tests.slab.crystal_inputs import CELL, INVERSE, SHEAR, SHIFTS, ZEMANN, carbonate, raw_carbonate

ZERO = (0, 0, 0)
GROUP = [(0, 1, ZERO), (0, 2, ZERO), (3, 0, ZERO)]


@pytest.fixture(scope="module")
def cuts():
    return calm.generate_surfaces(carbonate(), miller=(0, 0, 1), layers=1, vacuum=5)


@pytest.mark.parametrize("shift, endpoints", [
    (0, [(0, 1)]), (2, []), (4, [(2, 0), (3, 0)]),
])
def test_report_on_chosen_cut(cuts, shift, endpoints, tmp_path, monkeypatch):
    surface = cuts.one(termination_shift=shift)
    before = surface.to_ase()
    source = carbonate()
    original = source.positions.copy()
    groups = {"carbonate": GROUP.copy(), "reverse": [(1, 0, ZERO)]}
    monkeypatch.chdir(tmp_path)
    report = surface.diagnose_molecular_cut(source=source, groups=groups, include_poscar_indices=True)
    assert not list(tmp_path.iterdir())
    assert report["surface_id"] == surface.scientific_id
    assert report["miller"] == (0, 0, 1) and report["layers"] == 1
    assert report["termination_shift"] == shift
    assert (report["termination_top"], report["termination_bottom"]) == (
        surface.termination_top, surface.termination_bottom)
    assert report["declared_bonds_intact"] is (not endpoints)
    assert report["counts"] == dict(top=len(endpoints), bottom=len(endpoints))
    rows = report["breaks"]
    assert [(r["top_index"], r["bottom_index"]) for r in rows] == endpoints
    if shift == 0:
        assert rows[0]["declarations"] == (
            dict(group="carbonate", bond_index=0, source=0, target=1, shift=ZERO,
                 source_face="top", target_face="bottom"),
            dict(group="reverse", bond_index=0, source=1, target=0, shift=ZERO,
                 source_face="bottom", target_face="top"),
        )
    if shift == 4:
        assert [row["declarations"][0]["source_face"] for row in rows] == ["bottom", "top"]
    groups["carbonate"].clear()
    assert report["groups"]["carbonate"] == tuple(GROUP)
    np.testing.assert_array_equal(source.positions, original)
    np.testing.assert_array_equal(surface.to_ase().positions, before.positions)
    np.testing.assert_array_equal(surface.to_ase().numbers, before.numbers)
    np.testing.assert_array_equal(surface.to_ase().cell, before.cell)
    path, meta = calm.export(surface, "cut.vasp", metadata="json")
    member, = json.loads(meta.read_text())["members"]
    replay = read(path, format="vasp")
    for row in rows:
        for face in ("top", "bottom"):
            out = row[f"{face}_poscar_index"]
            index = row[f"{face}_index"]
            assert member["output_to_source"][out] == index
            np.testing.assert_allclose(replay.positions[out], before.positions[index], atol=2e-8, rtol=0)


@pytest.mark.parametrize("sign", [1, -1])
def test_public_shear_and_reimaging(sign, tmp_path):
    source = carbonate()
    source.positions += SHIFTS @ CELL + [1.37, -.3, 2.13]
    source.set_cell(SHEAR @ CELL)
    bonds = [(i, j, tuple((SHIFTS[i] - SHIFTS[j]) @ INVERSE)) for i, j, _ in GROUP]
    faces = ("O₂", "C") if sign == 1 else ("C", "O₂")
    surface = calm.generate_surfaces(source, miller=(0, 0, sign), layers=2, vacuum=5).one(
        termination_top=faces[0], termination_bottom=faces[1])
    report = surface.diagnose_molecular_cut(source=source, groups={"CO3": bonds})
    assert report["counts"] == {"top": 2, "bottom": 2}
    a, b = report["breaks"]
    for row, (i, j, shift) in zip((a, b), bonds[1:], strict=True):
        assert "top_poscar_index" not in row
        decl, = row["declarations"]
        assert (decl["source"], decl["target"], decl["shift"]) == (i, j, shift)
    mapped = surface.diagnose_molecular_cut(source=source, groups={"CO3": bonds},
                                            include_poscar_indices=True)
    path, = calm.export(surface, tmp_path / "multilayer.vasp")
    replay = read(path, format="vasp")
    for row in mapped["breaks"]:
        for face in ("top", "bottom"):
            np.testing.assert_allclose(
                replay.positions[row[f"{face}_poscar_index"]],
                surface.to_ase().positions[row[f"{face}_index"]], atol=2e-8, rtol=0)
    assert [row["declarations"][0]["source_face"] for row in (a, b)] == [
        "bottom" if sign == 1 else "top", "top" if sign == 1 else "bottom"]


def test_public_centered_carbonate():
    source = read(BytesIO(ZEMANN), format="cif", fractional_occupancies=True)
    # Axial O1 partners are in the same cell. O2 relative fractional
    # vectors are ±(.145,0,.07) with y = -.124 and +.124 respectively.
    groups = {
        "one": [(16, 8, (0, -1, 0)), (16, 9, (-1, -1, 0)), (16, 20, ZERO)],
        "two": [(18, 12, (-1, 1, 0)), (18, 13, (0, 1, 0)), (18, 22, ZERO)],
        "translated": [(17, 10, ZERO), (17, 11, ZERO), (17, 21, ZERO)],
    }
    surface = calm.generate_surfaces(source, miller=(0, 1, 0), layers=1, vacuum=5).one(
        termination_shift=3)
    report = surface.diagnose_molecular_cut(source=source, groups=groups)
    assert report["counts"] == dict(top=4, bottom=4)
    assert {(b["top_index"], b["bottom_index"]) for b in report["breaks"]} == {
        (4, 8), (5, 8), (9, 6), (9, 7)}
    assert [{d["group"] for d in b["declarations"]} for b in report["breaks"]] == [
        {"one", "translated"}, {"one", "translated"}, {"two"}, {"two"}]
    expected = {
        ("one", 16, 8): (4, 8, 1), ("one", 16, 9): (5, 8, -1),
        ("translated", 17, 10): (4, 8, 1), ("translated", 17, 11): (5, 8, -1),
        ("two", 18, 12): (9, 6, -1), ("two", 18, 13): (9, 7, 1),
    }
    for row in report["breaks"]:
        for d in row["declarations"]:
            i, j = d["source"], d["target"]
            top, bottom, sign = expected.pop((d["group"], i, j))
            assert (row["top_index"], row["bottom_index"]) == (top, bottom)
            vector = source.positions[j] + d["shift"] @ source.cell.array - source.positions[i]
            np.testing.assert_allclose(vector @ np.linalg.inv(source.cell.array),
                                       [.145*sign, .124 if i == 18 else -.124, .07*sign],
                                       rtol=0, atol=1e-12)
    assert not expected
    with pytest.raises(ValueError, match="folds distinct sites"):
        surface.diagnose_molecular_cut(
            source=source, groups={"merged": groups["one"] + [(16, 17, ZERO)] + groups["translated"]})


def test_source_mapping_tracks_standardization_residual():
    source = read(BytesIO(ZEMANN), format="cif")
    # One of two centering-equivalent oxygens moves by 1e-6 Å.
    # At least one must move by >= half that to share a primitive site.
    source.positions[8, 0] += 1e-6
    surface = calm.generate_surfaces(source, miller=(0, 1, 0), layers=1).one(termination_shift=3)
    report = surface.diagnose_molecular_cut(source=source, groups={"one": [(16, 8, (0, -1, 0))]})
    assert report["counts"] == dict(top=1, bottom=1)
    assert report["source_mapping"]["symprec_A"] == surface.material.standardization["symprec"]
    primitive = surface.material.primitive_atoms()
    translations = np.array(list(product(range(-2, 3), repeat=3))) @ primitive.cell.array
    # This conventional CIF already uses the standardized axes and origin.
    # Enumerate images independently of CALM's fractional site lookup.
    residuals = []
    for atom in source:
        sites = primitive.positions[primitive.numbers == atom.number]
        delta = sites[:, None] + translations - atom.position
        residuals.append(np.linalg.norm(delta, axis=2).min())
    assert 5e-7 - 1e-12 <= max(residuals) <= 1e-6
    assert report["source_mapping"]["max_site_residual_A"] == pytest.approx(max(residuals), abs=1e-12)


def test_invalid_declaration_names_group_bond_and_winding(cuts):
    surface = cuts.one(termination_shift=2)
    with pytest.raises(ValueError, match="carbonate.*bond 1.*zero-based"):
        surface.diagnose_molecular_cut(source=carbonate(),
                                       groups={"carbonate": [GROUP[0], (0, -1, ZERO)]})
    with pytest.raises(ValueError, match="chain.*nonzero winding.*signed"):
        surface.diagnose_molecular_cut(source=carbonate(), groups={"chain": [(0, 0, (0, 0, 1))]})
    with pytest.raises(ValueError, match="across groups.*nonzero winding"):
        surface.diagnose_molecular_cut(source=carbonate(), groups={
            "first": [(2, 3, ZERO)], "a": [(0, 1, ZERO)], "b": [(1, 0, (1, 0, 0))],
        })


@pytest.mark.parametrize("fault", ["order", "cell", "image", "pbc", "stale", "mixed"])
def test_unbound_source_cannot_give_zero(cuts, fault):
    surface = cuts.one(termination_shift=2)
    source = carbonate()
    if fault == "order":
        source = source[[0, 1, 3, 2, 4, 5]]
    elif fault == "cell":
        source.cell[0, 0] += .1
    elif fault == "image":
        source.positions[2] += CELL[2]
    elif fault == "pbc":
        source.pbc[2] = False
    elif fault == "stale":
        source.positions[1, 0] += .01
    else:
        source = raw_carbonate("mixed")
        surface = calm.generate_surfaces(raw_carbonate("ordered"), miller=(0, 0, 1),
                                         layers=1).one(termination_shift=2)
    with pytest.raises(ValueError, match="occupancy" if fault == "mixed" else "source"):
        surface.diagnose_molecular_cut(source=source, groups={"carbonate": GROUP})


@pytest.mark.parametrize("groups", [
    {}, {"": GROUP}, {"empty": []}, {"missing": [(0, 1)]}, {"invalid": [(0, -1, ZERO)]},
    {"invalid": [(0, 6, ZERO)]}, {"bool": [(False, 1, ZERO)]}, {"float": [(0, 1, (0., 0, 0))]},
    {"network": [(0, 0, (1, 0, 0))]}, {"cycle": [(0, 1, ZERO), (1, 0, (0, 0, 1))]},
    {"a": [(0, 1, ZERO)], "b": [(1, 0, (1, 0, 0))]},
    {"disconnected": [(0, 1, ZERO), (2, 3, ZERO)]},
])
def test_no_false_zero_for_missing_invalid_or_percolating_evidence(cuts, groups):
    with pytest.raises((TypeError, ValueError)):
        cuts.one(termination_shift=2).diagnose_molecular_cut(source=carbonate(), groups=deepcopy(groups))


def test_generation_keeps_molecular_diagnostics_opt_in():
    import subprocess
    import sys
    from pathlib import Path

    program = """
import sys
from pathlib import Path
import calm
assert Path(calm.__file__).resolve().parent == Path.cwd() / "calm"
modules = {"calm.slab._molecular", "calm.slab._molecular_report", "calm.structure._molecular"}
assert modules.isdisjoint(sys.modules)
from tests.slab.crystal_inputs import carbonate
source = carbonate()
slab = calm.generate_surfaces(source, miller=(0, 0, 1), layers=1, vacuum=5).one(termination_shift=0)
assert modules.isdisjoint(sys.modules)
report = slab.diagnose_molecular_cut(source=source, groups={"CO": [(0, 1, (0, 0, 0))]})
assert report["counts"] == {"top": 1, "bottom": 1}
assert modules.issubset(sys.modules)
"""
    subprocess.run([sys.executable, "-c", program], cwd=Path(__file__).resolve().parents[2],
                   check=True, timeout=45)
