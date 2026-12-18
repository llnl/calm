"""Independent geometry and image controls for a frozen construction shear."""

from itertools import product
from dataclasses import replace

import numpy as np
import pytest

import calm
from calm.interface.building._contacts import compare_thickness
from calm.slab import _shear
from calm.slab.oriented import builder
from calm.slab.oriented._thickness import SlabThicknessLimitError
from calm.slab.oriented.termination_identity import StackingOrderExhausted
from tests.slab.carbonate_oracle import ATOL, CUTS
from tests.slab.crystal_inputs import BONDS, SHIFTS, carbonate


def _parent():
    # P1 with step c_xy = -(5a+b)/16 and the original Cartesian ligands.
    source = carbonate()
    source.cell[2, :2] = [-1.489375, -0.3875]
    return source


def _series(source=None, **changes):
    options = dict(miller=(0, 0, 1), termination_shift=1, layers=6,
                   max_n_layers=15, max_shear=0.055)
    return _shear.prepare_shear_series(_parent() if source is None else source,
                                       **{**options, **changes})


def _shortest(cell, steps):
    a, b, c = cell
    vectors = {(m, n): steps * c + m * a + n * b
               for m, n in product(range(-10, 11), repeat=2)}
    pair = min(vectors, key=lambda key: np.linalg.norm(vectors[key][:2]))
    return pair, vectors[pair]


def test_shear_is_applied_to_the_selected_bulk_repeat_before_padding():
    source = _parent()
    parent = calm.generate_surfaces(source, miller=(0, 0, 1), layers=6, vacuum=0).one(
        termination_shift=1
    )
    assert "shear_info" not in parent.transforms
    assert parent.transforms["vacuum_info"]["canonicalization_mode"] == "boundary_reembedding"
    before = parent.to_ase()
    pair, c = _shortest(source.cell.array, 6)
    assert pair == (2, 0)
    np.testing.assert_allclose(c, [1.06375, -2.325, 48], atol=1e-12, rtol=0)
    f = np.eye(3)
    f[:2, 2] = -c[:2] / c[2]
    series = _series(source)
    for padding in (0, 5):
        surface = series.build(vacuum=padding)
        assert surface.scientific_id != parent.scientific_id
        assert surface.termination_pair_identity == parent.termination_pair_identity
        assert surface.thickness == pytest.approx(parent.thickness, abs=ATOL)
        assert surface.generation["parent_stacking_translation_order"] == 16
        assert int(surface.generation["parent_normal_repeat_order"]) > 15
        record = surface.transforms
        assert tuple(record["c_tilt_mn"]) == pair
        info = record["shear_info"]
        assert info["repeat_height_A"] == pytest.approx(48)
        np.testing.assert_allclose(info["repeat_residual_xy_A"], c[:2], atol=1e-12, rtol=0)
        assert info["shear_magnitude"] == pytest.approx(np.linalg.norm(c[:2]) / 48)
        assert info["max_shear"] == 0.055
        actual = np.array(info["F_shear_cart"])
        np.testing.assert_allclose(actual, f, atol=1e-12, rtol=0)
        assert np.linalg.det(actual) == pytest.approx(1, abs=1e-12)
        # Independent of the analytical simple-shear formula.
        strains = np.log(np.linalg.svd(f, compute_uv=False))[::-1]
        np.testing.assert_allclose(info["principal_log_strains"], strains, atol=1e-13, rtol=0)
        np.testing.assert_allclose(record["M_conv_to_slab_cart"], f, atol=1e-12, rtol=0)
        np.testing.assert_allclose(record["M_slab_to_conv_cart"] @ f, np.eye(3), atol=1e-12)
        atoms = surface.to_ase()
        np.testing.assert_allclose(atoms.cell[:2], before.cell[:2], atol=1e-12, rtol=0)
        height = 48 if not padding else parent.thickness + 2 * padding
        np.testing.assert_allclose(atoms.cell[2], [0, 0, height], atol=ATOL, rtol=0)
        np.testing.assert_array_equal(atoms.numbers, before.numbers)
        # Centering translates z only. All other changes must be F or a
        # lateral image of the original selected site.
        delta = atoms.positions - before.positions @ f.T
        delta[:, 2] -= delta[0, 2]
        images = np.rint(delta @ np.linalg.inv(atoms.cell.array))
        images[:, 2] = 0
        np.testing.assert_allclose(delta, images @ atoms.cell.array, atol=ATOL, rtol=0)


def _match(a, b):
    return calm.search_interfaces(
        a, b, max_supercell_index=1, max_principal_strain=0.01,
        max_atoms=200, surface_symmetry_mode="identity_only",
    ).best


def test_growth_freezes_the_derivative_and_preserves_both_contacts(monkeypatch):
    source = _parent()
    series = _series(source)
    base = series.build()
    # Refitting 12 steps would change the residual direction and reference.
    refit = _series(source, layers=12).build()
    assert _shortest(source.cell.array, 12)[0] == (4, 1)
    original = base.to_ase()
    source.positions[:] = 0
    base.to_ase().positions[:] = 0
    base.transforms["shear_info"]["F_shear_cart"][0][2] = 123

    def unexpected(*args, **kwargs):
        pytest.fail("Growth must not re-optimize or shear the derivative again.")

    monkeypatch.setattr(_shear, "_orthogonalize_c_by_shear", unexpected)
    monkeypatch.setattr(builder, "build_oriented_slab", unexpected)
    monkeypatch.setattr(_shear, "_analyze_terminations", unexpected)
    grown = series.build(repeats=2)
    record = grown.transforms
    np.testing.assert_array_equal(record["c_tilt_mn"], [4, 0])
    np.testing.assert_array_equal(record["P_supercell_row"], np.diag([1, 1, 12]))
    np.testing.assert_array_equal(
        record["S_conv_to_surface_col"],
        base.transforms["S_conv_to_surface_col"] @ np.diag([1, 1, 2]),
    )
    info, initial = record["shear_info"], base.transforms["shear_info"]
    for field in ("alpha", "beta", "c_xy_norm_before", "c_xy_norm_after"):
        assert info[field] == 2 * initial[field]
    for field in ("F_shear_cart", "principal_log_strains", "repeat_height_A",
                  "repeat_residual_xy_A", "shear_magnitude"):
        np.testing.assert_array_equal(info[field], initial[field])
    assert record["shear_info"]["repeat_layers"] == 6
    assert record["layers"] == 12 and grown.n_atoms == 72
    cell = record["L_c_tilt_row"] @ np.array(record["P_supercell_row"]) @ _parent().cell.array
    lattice = np.array(record["shear_info"]["U_shear_lattice"])
    np.testing.assert_allclose(lattice.T @ cell, grown.to_ase().cell.array, atol=ATOL, rtol=0)
    np.testing.assert_allclose(grown.to_ase().positions,
                               np.vstack([original.positions, original.positions + [0, 0, 48]]),
                               atol=ATOL, rtol=0)
    assert series.build().scientific_id == base.scientific_id
    assert grown.scientific_id != refit.scientific_id
    assert _match(grown, base).prototype_group_key != _match(refit, base).prototype_group_key
    anchor = _match(base, base).build(gap=2.4, periodic_gap=3.1, translation=(0.23, 0.67))
    assert compare_thickness(anchor, grown, base).preserved
    assert compare_thickness(anchor, base, series.build(repeats=2, vacuum=5)).preserved
    with pytest.raises(ValueError, match="construction deformation"):
        compare_thickness(anchor, refit, base)


@pytest.mark.parametrize("miller", [(1, 1, 1), (-2, -2, -2)])
def test_two_step_fcc_repeat_when_three_steps_do_not_fit(miller):
    # A deliberate large-shear stress case, not a recommended physical cap.
    cu = calm.tutorial_structure("cu")
    surface = _series(cu, miller=miller, layers=2, max_n_layers=2,
                      max_shear=0.36, termination_shift=0).build()
    a = cu.cell[0, 0]
    transforms = surface.transforms
    shear = transforms["shear_info"]
    # ABC implies a shortest offset of a/sqrt(6) and height 2a/sqrt(3).
    assert shear["repeat_height_A"] == pytest.approx(2 * a / np.sqrt(3))
    assert shear["c_xy_norm_before"] == pytest.approx(a / np.sqrt(6))
    assert shear["shear_magnitude"] == pytest.approx(1 / np.sqrt(8))
    rotation = np.asarray(transforms["R_conv_to_slab"])
    normal = np.sign(miller) / np.sqrt(3)
    np.testing.assert_allclose(rotation @ normal, [0, 0, 1], atol=1e-12)
    primitive = surface.material.primitive_atoms().cell.array
    indices = (np.array(transforms["L_c_tilt_row"])
               @ np.array(transforms["U_inplane_col"]).T @ transforms["P_supercell_row"])
    expected = indices @ primitive @ np.array(transforms["M_conv_to_slab_cart"]).T
    np.testing.assert_allclose(surface.to_ase().cell.array, expected, atol=ATOL, rtol=0)


@pytest.mark.parametrize("field", ["P_supercell_row", "S_conv_to_surface_col"])
def test_growth_cannot_overflow_integer_provenance(field):
    base = _series()._transforms
    matrix = getattr(base, field).copy()
    matrix[2, 2] = np.iinfo(np.int64).max
    with pytest.raises(ValueError, match="signed integer range"):
        _shear._repeat_transforms(replace(base, **{field: matrix}), 2)


def test_shear_rejects_a_nonminimal_integer_representative():
    base = _series()._transforms
    # An internally consistent but longer choice of c from the same lattice.
    tilt = base.L_c_tilt_row.copy()
    tilt[2, 0] -= 1
    alternative = replace(base, L_c_tilt_row=tilt, c_tilt_mn=(1, 0))
    cell = _parent().cell.array
    longer = tilt @ base.P_supercell_row @ cell @ base.R_conv_to_slab.T
    with pytest.raises(ValueError, match="shortest lateral residual"):
        _shear._certify_residual(cell, alternative, longer)


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("phase", [0, 1, 4])
@pytest.mark.parametrize("repeats,padding", [(1, 0), (2, 1e-6), (2, 5)])
def test_declared_image_vectors_and_both_faces_at_signed_cuts(sign, phase, repeats, padding):
    parent = _parent()
    source = parent.copy()
    source.positions += SHIFTS @ source.cell.array
    bonds = [(0, i, tuple(SHIFTS[0] - SHIFTS[i])) for i in (1, 2, 3)]
    shift = phase if sign == 1 else {0: 3, 1: 2, 4: 4}[phase]
    surface = _series(source, miller=(0, 0, sign), termination_shift=shift).build(
        repeats=repeats, vacuum=padding
    )
    cut, top, bottom = CUTS[phase]
    assert (surface.termination_top, surface.termination_bottom) == (
        (top, bottom) if sign == 1 else (bottom, top)
    )
    atoms = surface.to_ase()
    # Restore the half-open normal interval if ASE wrapped a tiny padding.
    xyz = atoms.positions.copy()
    xyz[:, 2] %= atoms.cell[2, 2]
    # Label each site by clipping the original unwrapped motif. A reversal
    # changes the order of images and swaps the two faces.
    indices = {}
    for i, pos in enumerate(parent.positions):
        start = int(np.ceil((cut - pos[2]) / 8))
        rows = np.arange(i, len(atoms), len(parent))
        order = rows[np.argsort(sign * xyz[rows, 2])]
        for k, row in enumerate(order, start):
            indices[i, k] = row
            assert atoms.numbers[row] == parent.numbers[i]
    f = np.eye(3)
    f[:2, 2] = -np.array([1.06375, -2.325]) / 48
    frame = np.diag([1, sign, sign]) @ f
    np.testing.assert_allclose(surface.transforms["M_conv_to_slab_cart"], frame, atol=1e-12)
    expected = set()
    for (site, k), carbon in indices.items():
        if site != 0:
            continue
        for j, bond in enumerate(BONDS, 1):
            if (j, k) in indices:
                delta = xyz[indices[j, k]] - xyz[carbon] - frame @ bond
                image = np.rint(delta @ np.linalg.inv(atoms.cell.array))
                assert image[2] == 0
                np.testing.assert_allclose(delta, image @ atoms.cell.array, atol=ATOL, rtol=0)
            else:
                jump = surface.layers if bond[2] < 0 else -surface.layers
                partner = indices[j, k + jump]
                ends = (carbon, partner) if sign * bond[2] > 0 else (partner, carbon)
                expected.add((*ends, j))
    assert len(expected) == {0: 1, 1: 0, 4: 2}[phase]
    report = surface.diagnose_molecular_cut(source=source, groups={"CO3": bonds})
    assert report["counts"] == {"top": len(expected), "bottom": len(expected)}
    assert {(row["top_index"], row["bottom_index"], row["declarations"][0]["target"])
            for row in report["breaks"]} == expected


def test_only_registered_cuts_with_an_impractical_exact_repeat_are_eligible():
    cu = calm.tutorial_structure("cu")
    for count, cap, exact in [(3, 3, 3), (4, 6, 6)]:
        with pytest.raises(ValueError, match=f"exact parent repeat at {exact} steps"):
            _series(cu, miller=(1, 1, 1), termination_shift=0, layers=count, max_n_layers=cap)
    with pytest.raises(ValueError, match="canonical termination"):
        _series(termination_shift=7)
    exhausted = _parent()
    exhausted.cell[2, 0] += 0.013
    with pytest.raises(StackingOrderExhausted):
        _series(exhausted)
    with pytest.raises(SlabThicknessLimitError, match="max_n_layers"):
        _series(max_n_layers=5)
    with pytest.raises(SlabThicknessLimitError, match="max_n_layers"):
        _series().build(repeats=3)


def test_inclusive_limit_uses_shear_not_principal_strain(monkeypatch):
    gamma = _series().build().transforms["shear_info"]["shear_magnitude"]
    _series(max_shear=gamma)

    def unexpected(*args, **kwargs):
        pytest.fail("The shear limit must be checked before applying the deformation.")

    monkeypatch.setattr(_shear, "_orthogonalize_c_by_shear", unexpected)
    for limit in (0, 0.03, np.nextafter(gamma, 0)):
        with pytest.raises(ValueError, match="max_shear"):
            _series(max_shear=limit)


@pytest.mark.parametrize("setting", [
    {"max_shear": -1}, {"max_shear": np.nan}, {"max_shear": np.inf}, {"max_shear": True},
    {"max_n_layers": None}, {"max_n_layers": 6.5}, {"layers": 0}, {"termination_shift": False},
])
def test_invalid_controls_fail_closed(setting):
    with pytest.raises(ValueError):
        _series(**setting)


@pytest.mark.parametrize("fault", ["site", "lattice", "map"])
def test_wrong_selected_images_or_shear_evidence_fail_closed(monkeypatch, fault):
    shear = _shear._orthogonalize_c_by_shear

    def corrupted(*args, **kwargs):
        block, info = shear(*args, **kwargs)
        if fault == "site":
            block.positions[2] += block.cell[2]
        elif fault == "lattice":
            block.cell[1, 1] += 0.02
        else:
            info["F_shear_cart"][0, 2] *= -1
        return block, info

    monkeypatch.setattr(_shear, "_orthogonalize_c_by_shear", corrupted)
    with pytest.raises(ValueError, match="construction shear"):
        _series()
