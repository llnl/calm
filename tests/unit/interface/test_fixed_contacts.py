"""Analytical stacking and site evidence for fixed bicrystal comparisons."""

import numpy as np
import pytest

import calm
from calm.interface.building import _contacts
from calm.interface.building._contacts import compare_thickness


def _surface(key, layers, *, hkl=(1, 1, 1), shift=0, vacuum=0):
    return calm.generate_surfaces(
        calm.tutorial_structure(key),
        miller=hkl,
        layers=layers,
        vacuum=vacuum,
    ).one(termination_shift=shift)


def _search(a, b, *, index=1, strain=0.05):
    return calm.search_interfaces(
        a,
        b,
        max_supercell_index=index,
        max_principal_strain=strain,
        max_atoms=200,
        surface_symmetry_mode="identity_only",
    )


@pytest.fixture(scope="module")
def metals():
    return {key: {n: _surface(key, n) for n in (3, 4, 5, 6, 7)} for key in ("cu", "ni")}


def _orientation(a, b, matrix_b):
    candidate, = (
        c for c in _search(a, b)
        if np.array_equal(c.supercell_a, [[1, 1], [0, 1]])
        and np.array_equal(c.supercell_b, matrix_b)
    )
    return candidate


def _anchor(a, b, matrix_b=((-1, 0), (-1, -1))):
    return _orientation(a, b, matrix_b).build(
        gap=2.4,
        periodic_gap=3.1,
        translation=(0.23, 0.67),
        alpha=0.37,
    )


def _offsets(atoms, lower, upper, basis):
    z = atoms.positions[:, 2]
    a, b = [idx[np.argsort(z[idx])] for idx in (lower, upper)]
    xy = np.linalg.solve(basis, atoms.positions[:, :2].T).T
    return xy[b[[0, -1]]] - xy[a[[-1, 0]]]


def _periodic_close(actual, expected):
    d = actual - expected
    np.testing.assert_allclose(d, np.rint(d), rtol=0, atol=2e-8)


@pytest.mark.parametrize("keys", [("cu", "ni"), ("ni", "cu")])
@pytest.mark.parametrize(
    "matrix_b,sign", [(((-1, -1), (0, -1)), -1), (((-1, 0), (-1, -1)), 1)]
)
def test_independent_growth_preserves_both_contacts_only_at_the_same_phase(
    metals, keys, matrix_b, sign
):
    a, b = (metals[k] for k in keys)
    anchor = _anchor(a[3], b[3], matrix_b)
    old = anchor.to_ase()
    xy = old.get_scaled_positions()[:, :2]
    for side, step in ((anchor.side_a_indices, 1), (anchor.side_b_indices, sign)):
        order = side[np.argsort(old.positions[side, 2])]
        _periodic_close(np.diff(xy[order], axis=0), step / 3)
    basis = anchor.cell[:2, :2]
    offsets = _offsets(old, anchor.side_a_indices, anchor.side_b_indices, basis)
    for na, nb in [(6, 3), (3, 6), (6, 6), (4, 3), (3, 4), (4, 5)]:
        result = compare_thickness(anchor, a[na], b[nb])
        built = result.built
        atoms, lower, upper = built.atoms, built.lower_indices, built.upper_indices
        assert (len(lower), len(upper)) == (na, nb)
        assert np.all(atoms.numbers[lower] == old.numbers[anchor.side_a_indices[0]])
        assert np.all(atoms.numbers[upper] == old.numbers[anchor.side_b_indices[0]])
        np.testing.assert_allclose(
            atoms.cell.array[:2, :2].T, basis, atol=1e-12, rtol=0
        )
        np.testing.assert_allclose(atoms.cell[2, :2], 0, atol=1e-12)
        z = atoms.positions[:, 2]
        np.testing.assert_allclose(
            [
                z[upper].min() - z[lower].max(),
                z[lower].min() + atoms.cell[2, 2] - z[upper].max(),
            ],
            [2.4, 3.1],
            atol=1e-10,
            rtol=0,
        )
        # Keep B minus A on both faces. Turning B by 60 degrees
        # reverses its fractional layer advance modulo the common lattice.
        observed = _offsets(atoms, lower, upper, basis)
        _periodic_close(observed[0], offsets[0])
        _periodic_close(observed[1], offsets[1] + ((na - 3) + sign * (nb - 3)) / 3)
        assert result.first.matches
        assert result.boundary.gap_matches
        assert result.boundary.a_matches == (na % 3 == 0)
        assert result.boundary.b_matches == (nb % 3 == 0)
        # At 4/5 equal signed steps cancel in the relative boundary offset.
        # Both motifs still moved with respect to the first contact.
        assert result.preserved == (na % 3 == nb % 3 == 0)


def test_transport_from_an_off_phase_anchor_changes_the_registry_numbers(metals):
    a, b = metals["cu"], metals["ni"]
    anchor = _anchor(a[4], b[3])
    old_atoms = anchor.to_ase()
    reference = _offsets(
        old_atoms, anchor.side_a_indices, anchor.side_b_indices, anchor.cell[:2, :2]
    )
    result = compare_thickness(anchor, a[7], b[3])
    assert result.preserved
    assert not np.allclose(result.translation, anchor.translation)
    # A separate public build with the same selected maps cross-checks
    # that the returned translation reproduces both physical contacts.
    candidate = _orientation(a[7], b[3], anchor.candidate.supercell_b)
    np.testing.assert_array_equal(candidate.supercell_a, result.supercell_a)
    np.testing.assert_array_equal(candidate.supercell_b, result.supercell_b)
    for q in (anchor.translation, result.translation):
        built = candidate.build(
            alpha=anchor.alpha, gap=2.4, periodic_gap=3.1, translation=q
        )
        offsets = _offsets(
            built.to_ase(),
            built.side_a_indices,
            built.side_b_indices,
            built.cell[:2, :2],
        )
        if q == anchor.translation:
            assert np.all(np.abs(np.sin(np.pi * (offsets - reference))) > 0.01)
        else:
            _periodic_close(offsets, reference)
    np.testing.assert_array_equal(anchor.to_ase().positions, old_atoms.positions)


@pytest.mark.parametrize("n", [4, 7])
def test_common_shear_of_coordinates_cannot_amplify_registry_roundoff(metals, n):
    a, b = metals["cu"], metals["ni"]
    anchor = _anchor(a[3 if n == 4 else 4], b[3])
    w = np.array([[1, 9], [0, 1]])
    plain = compare_thickness(anchor, a[n], b[3])
    changed = compare_thickness(anchor, a[n], b[3], common_change=w)
    assert changed.first.matches and changed.boundary.b_matches
    assert changed.boundary.a_matches == (n == 7)
    _periodic_close(w @ changed.translation, plain.translation)
    np.testing.assert_array_equal(changed.supercell_a, anchor.candidate.supercell_a @ w)
    np.testing.assert_array_equal(changed.supercell_b, anchor.candidate.supercell_b @ w)
    np.testing.assert_allclose(
        changed.built.atoms.cell[:2], w.T @ anchor.to_ase().cell[:2], atol=1e-12, rtol=0
    )


def test_noncommuting_primitive_and_common_basis_changes():
    old = np.array([[2.0, 1.0], [0.0, 3.0], [0.0, 0.0]])
    rotation = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    v = np.array([[1, 2], [0, 1]])
    w = np.array([[1, 0], [1, 1]])
    source_map = np.array([[2, 1], [1, 2]])
    new = rotation.T @ old @ v
    transported = _contacts._transport_map(old, new, rotation, source_map, w)
    np.testing.assert_array_equal(
        transported, np.array([[1, -2], [0, 1]]) @ source_map @ w
    )
    np.testing.assert_allclose(rotation @ new @ transported, old @ source_map @ w)
    with pytest.raises(ValueError, match="primitive surface lattice"):
        _contacts._transport_map(old, new / 2, rotation, source_map, w)


@pytest.fixture(scope="module")
def ionic_match():
    a, b = _surface("li2o", 3), _surface("lif", 3)
    search = _search(a, b, index=4, strain=0.19)
    chosen = next(
        c for c in search.candidates if (c.k_a, c.k_b) == (3, 4) and c.buildable
    )
    return chosen.build(alpha=0.37, gap=2.2, translation=(0.83, 0.35))


def test_multisite_images_on_an_oblique_matched_cell(ionic_match):
    anchor = ionic_match
    w = np.array([[1, 2], [1, 3]])
    result = compare_thickness(
        anchor,
        _surface("li2o", 6, vacuum=1e-6),
        _surface("lif", 6, vacuum=5),
        common_change=w,
    )
    assert result.preserved
    built = result.built
    assert (len(built.lower_indices), len(built.upper_indices)) == (54, 48)
    np.testing.assert_array_equal(result.supercell_a, anchor.candidate.supercell_a @ w)
    np.testing.assert_array_equal(result.supercell_b, anchor.candidate.supercell_b @ w)
    for side, f in (
        (built.deformation_accounting.lower, "F_A"),
        (built.deformation_accounting.upper, "F_B"),
    ):
        np.testing.assert_array_equal(side.F_interface, anchor.strain_state[f])
    # Analytical anti-fluorite layers, including every lateral copy.
    z = built.atoms.positions[built.lower_indices, 2]
    d = calm.tutorial_structure("li2o").cell[0, 0] / np.sqrt(3)
    heights = d * (np.arange(6)[:, None] + np.array([0, 0.5, 0.75])).ravel()
    np.testing.assert_allclose(np.sort(z), np.repeat(heights, 3), atol=1e-9, rtol=0)
    labels = built.atoms.numbers[built.lower_indices][np.argsort(z)]
    np.testing.assert_array_equal(labels, np.tile(np.repeat([3, 3, 8], 3), 6))


@pytest.mark.parametrize(
    "fault", ["species", "depth", "lateral", "duplicate", "gap", "height"]
)
def test_subsurface_and_image_faults_change_the_correct_contact(
    ionic_match, monkeypatch, fault
):
    original = _contacts.build_interface_atoms

    def faulty(*args, **kwargs):
        result = original(*args, **kwargs)
        atoms = result.atoms
        rows = result.lower_indices
        # Three equivalent lateral copies of each plane. Change a
        # subsurface site on the A-bottom side only.
        indices = rows[np.argsort(atoms.positions[rows, 2])][3:6]
        i, j = indices[:2]
        if fault == "species":
            atoms.numbers[i] = 8
        elif fault == "depth":
            atoms.positions[i, 2] += 0.02
        elif fault == "lateral":
            atoms.positions[i, :2] += 0.1
        elif fault == "duplicate":
            atoms.positions[i] = atoms.positions[j]
        elif fault == "height":
            # The builder's cached height stays unchanged.
            atoms.cell[2, 2] += 0.1
        else:
            atoms.positions[result.upper_indices, 2] += 0.1
        return result

    monkeypatch.setattr(_contacts, "build_interface_atoms", faulty)
    result = compare_thickness(ionic_match, _surface("li2o", 6), ionic_match.surface_b)
    assert not result.preserved
    if fault == "height":
        assert result.first.matches and not result.boundary.gap_matches
        assert result.boundary.gap_A == pytest.approx(ionic_match.periodic_gap + 0.1)
    elif fault == "gap":
        assert not result.first.gap_matches and not result.boundary.gap_matches
    else:
        assert result.first.matches and result.boundary.gap_matches
        assert not result.boundary.a_matches and result.boundary.b_matches


def test_changed_cut_signed_normal_and_side_order_are_not_growth(ionic_match):
    a, b = ionic_match.surface_a, ionic_match.surface_b
    for lower, upper in [
        (b, a),
        (_surface("li2o", 6, shift=1), b),
        (_surface("li2o", 6, hkl=(-1, -1, -1)), b),
    ]:
        with pytest.raises(ValueError, match="ordered material"):
            compare_thickness(ionic_match, lower, upper)


@pytest.mark.parametrize(
    "invalid", [np.diag([-1, 1]), np.diag([1, 2]), np.eye(2) * 1.5]
)
def test_nonphysical_or_inexact_basis_change_is_rejected(metals, invalid):
    a, b = metals["cu"][3], metals["ni"][3]
    with pytest.raises((TypeError, ValueError), match="determinant|exact integers"):
        compare_thickness(_anchor(a, b), a, b, common_change=invalid)


@pytest.mark.parametrize(
    "fault,message",
    [
        ("tilt", "third vector"),
        ("basis", "matched basis"),
        ("pbc", "periodic directions"),
        ("order", "side membership"),
    ],
)
def test_final_geometry_and_order_must_agree_with_the_maps(
    metals, monkeypatch, fault, message
):
    a, b = metals["cu"][3], metals["ni"][3]
    anchor = _anchor(a, b)
    build = _contacts.build_interface_atoms

    def inconsistent(*args, **kwargs):
        result = build(*args, **kwargs)
        if fault == "tilt":
            result.atoms.cell[2, 0] += 0.1
        elif fault == "basis":
            result.atoms.cell[0, 0] += 0.1
        elif fault == "pbc":
            result.atoms.pbc[2] = False
        else:
            result.lower_indices[1] = result.lower_indices[0]
        return result

    monkeypatch.setattr(_contacts, "build_interface_atoms", inconsistent)
    with pytest.raises(ValueError, match=message):
        compare_thickness(anchor, a, b)
