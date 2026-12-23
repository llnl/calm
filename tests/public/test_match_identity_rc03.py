"""Bounded exact classification of decorated square nets and search outcomes."""

from dataclasses import replace
from fractions import Fraction
from itertools import combinations, product
from math import gcd

import numpy as np
import pytest
from ase import Atoms

import calm


NORMAL = (0, 0, 1)
PAIR = (NORMAL, NORMAL)
BOUNDS = calm.SearchSettings(
    max_supercell_index=5, max_principal_strain=1e-10, max_atoms=100,
    max_candidates=50,
)


def _surface(side, *, decorated=True, aspect=1.0):
    species = ("CuNiAg" if side == "A" else "PdPtAu") if decorated else ("Cu" if side == "A" else "Pd")
    points = [[.11, .13, .10], [.30, .41, .32], [.56, .77, .61]] if decorated else [[0, 0, 0]]
    atoms = Atoms(species, cell=[4, 4 * aspect, 13], scaled_positions=points, pbc=True)
    return calm.generate_surfaces(atoms, miller=NORMAL, layers=1, cut_phase=.8).one()


@pytest.fixture(scope="module")
def surfaces():
    return _surface("A"), _surface("B")


def _rotations(limit):
    # Q = B map × (A map)^−1. For equal square bases and exact strain zero,
    # Q is a proper rotation. Its denominator divides det(A map) ≤ limit.
    return {
        (Fraction(x, q), Fraction(y, q))
        for q in range(1, limit + 1)
        for x, y in product(range(-q, q + 1), repeat=2)
        if x*x + y*y == q*q
    }


def _key(a, b):
    # Exact adjugate of A, with A/B both integer 2×2 maps.
    (a00, a01), (a10, a11) = a.tolist()
    det = a00*a11 - a01*a10
    pair = b @ np.array([[a11, -a01], [-a10, a00]])
    assert pair[0, 0] == pair[1, 1] and pair[1, 0] == -pair[0, 1]
    return Fraction(int(pair[0, 0]), det), Fraction(int(pair[1, 0]), det)


def _repeat_index(a, b):
    def minor(left, right):
        (x1, y1), (x2, y2) = left, right
        return x1*y2 - x2*y1

    return gcd(*(minor(left, right) for left, right in combinations([*a.tolist(), *b.tolist()], 2)))


def _verify_decorated_group(surface):
    atoms = surface.to_ase()
    assert len(set(atoms.numbers)) == 3
    f = atoms.get_scaled_positions(wrap=False)[:, :2]
    delta = f[1:] - f[0]
    # An operation preserving this species-labelled motif can translate the
    # origin, but all relative site vectors must then agree modulo integers.
    d4 = (np.array([[x, 0], [0, y]])[:, p]
          for x, y in product((-1, 1), repeat=2) for p in ((0, 1), (1, 0)))
    admitted = []
    for operation in d4:
        change = delta @ operation - delta
        if np.allclose(change, np.rint(change), rtol=0, atol=1e-12):
            admitted.append(operation)
    assert len(admitted) == 1
    np.testing.assert_array_equal(admitted[0], np.eye(2))


@pytest.mark.parametrize("limit", [1, 2, 5])
def test_exact_signed_classes_and_repeat_provenance(surfaces, limit):
    for surface in surfaces:
        np.testing.assert_allclose(surface.basis, 4 * np.eye(2), rtol=0, atol=1e-12)
        _verify_decorated_group(surface)
    search = calm.search_interfaces(*surfaces, settings=replace(BOUNDS, max_supercell_index=limit))
    search.require_complete()
    expected = _rotations(limit)
    assert search.n_admitted == len(expected) == search.n_retained
    assert {_key(c.supercell_a, c.supercell_b) for c in search} == expected
    assert len({c.occurrence_id for c in search}) == len(expected)
    assert len(search.pareto) == 4
    for c in search:
        a, b = c.supercell_a, c.supercell_b
        key = _key(a, b)
        integer_rotation = all(f.denominator == 1 for f in key)
        # The denominator-five signed rotations induce exactly one nonzero
        # congruence mod 5 on A vectors, so their primitive index is five.
        index = 1 if integer_rotation else 5
        assert c.n_atoms == 6 * index and c.d_cell == pytest.approx(0, abs=1e-12)
        assert c.is_pareto == integer_rotation
        assert _repeat_index(a, b) == 1
        gauge = np.array([[1, -2], [0, 1]])
        repeat = np.diag([2, 1])
        assert _key(a @ gauge, b @ gauge) == _key(a @ repeat, b @ repeat) == key
        assert _repeat_index(a @ gauge, b @ gauge) == 1
        assert _repeat_index(a @ repeat, b @ repeat) == 2
        prov = c.source_provenance
        assert prov["source_index_pairs"] == ([[i, i] for i in range(1, limit + 1)]
                                               if integer_rotation else [[5, 5]])
        assert prov["repeat_indices"] == (list(range(1, limit + 1)) if integer_rotation else [1])
        # Each index k has sum_{d|k} d square sublattices. A quarter-turn
        # sends each to a unique partner. A denominator-five class has one
        # source pair in this bound.
        descriptions = sum(d for d in range(1, limit + 1) for k in range(d, limit + 1, d))
        assert prov["source_count"] == (descriptions if integer_rotation else 1)
        model = c.build(alpha=0.0, gap=2.1, periodic_gap=2.3)
        assert model.n_atoms == 6 * index and model.area_A2 == pytest.approx(16 * index, abs=1e-10)
        assert model.candidate.occurrence_id == c.occurrence_id
        original = surfaces[1].to_ase()
        atoms = model.to_ase()
        side_a, side_b = atoms[model.side_a_indices], atoms[model.side_b_indices]
        za, zb = side_a.positions[:, 2], side_b.positions[:, 2]
        np.testing.assert_allclose([min(zb) - max(za), atoms.cell[2, 2] + min(za) - max(zb)],
                                   [2.1, 2.3], rtol=0, atol=1e-10)
        assert sorted(side_b.numbers) == sorted(np.tile(original.numbers, index))
        # B is placed by Q⁻¹ in A's net. Undo that placement and compare
        # every repeated site to the original species in B's native net.
        original_sites = dict(zip(original.numbers, original.positions[:, :2], strict=True))
        ordered_sites = np.array([original_sites[number] for number in side_b.numbers])
        dx = (side_b.positions[:, :2] - side_b.positions[0, :2]) @ c.rotation_a
        u, v = map(float, key)
        images = (dx @ [[u, v], [-v, u]] - (ordered_sites - ordered_sites[0])) / 4
        np.testing.assert_allclose(images, np.rint(images), rtol=0, atol=1e-10)


def test_unadorned_square_symmetry_is_a_positive_collapse_control():
    a, b = (_surface(side, decorated=False) for side in ("A", "B"))
    all_maps = calm.search_interfaces(a, b, settings=replace(BOUNDS, surface_symmetry_mode="identity_only"))
    assert {_key(c.supercell_a, c.supercell_b) for c in all_maps} == _rotations(5)
    reduced = calm.search_interfaces(a, b, settings=BOUNDS).require_complete()
    # Multiplication by quarter-turns and conjugation by reflection collapse
    # the four integer rotations to one orbit and the eight others to one.
    assert sorted(c.n_atoms for c in reduced) == [2, 10]
    assert len(reduced.pareto) == 1


def _exact_rows(search):
    return [(c.occurrence_id, c.rank, c.supercell_a.tolist(), c.supercell_b.tolist()) for c in search]


def test_public_status_selection_and_managed_recovery(tmp_path, surfaces, monkeypatch):
    a, b = surfaces
    wide = _surface("B", aspect=1.1)
    # Area ratio 11/10 cannot be compensated with either index ≤ 5.
    cap0 = replace(BOUNDS, max_candidates=0)
    incomplete = replace(cap0, max_principal_strain=1000., max_supercell_index=1)
    cases = [
        ("full", b, BOUNDS, "complete", 12, 12),
        ("cap1", b, replace(BOUNDS, max_candidates=1), "truncated", 12, 1),
        ("cap0", b, cap0, "truncated", 12, 0),
        ("empty", wide, cap0, "empty", 0, 0),
        ("retry", b, incomplete, "incomplete", None, None),
    ]
    with calm.open_project(tmp_path / "audit") as project:
        for label, right, settings, status, admitted, retained in cases:
            study = project.orientations(label, settings=settings)
            if status == "incomplete":
                with pytest.raises(calm.IncompleteSearchError) as err:
                    calm.search_interfaces(a, right, settings=settings)
                assert err.value.settings == settings and err.value.diagnostic["error"]
            else:
                result = calm.search_interfaces(a, right, settings=settings)
                assert result.complete and result.truncated == (status == "truncated")
                assert (result.n_admitted, result.n_retained) == (admitted, retained)
                if status == "truncated":
                    with pytest.raises(calm.UnsupportedOperationError, match="truncated"):
                        result.require_complete()
                elif status == "empty":
                    assert result.require_complete() is result and not result.pareto
                    with pytest.raises(calm.UnsupportedOperationError, match="No matches"):
                        result.require_best()
            sweep = study.extend(surface_pairs=[(a, right)])
            row, = sweep.to_rows()
            assert (row["status"], row["n_admitted"], row["n_retained"]) == (status, admitted, retained)
            if status in ("incomplete", "truncated"):
                assert study.search_name(PAIR) not in project.names()
                with pytest.raises(calm.UnsupportedOperationError, match=status):
                    sweep.candidates()
                if status == "incomplete":
                    assert err.value.diagnostic["error"] in row["error"]
            else:
                saved = project.load(study.search_name(PAIR)).require_complete()
                assert _exact_rows(saved) == _exact_rows(result)
                assert len(sweep.candidates().pareto(scope="collection")) == (4 if admitted else 0)
        name = project.orientations("full").search_name(PAIR)
        full = project.load(name)
        entries = project.candidates(search=name, occurrences=True).page()
        assert {entry.ordinal for entry in entries} == set(range(12))
        for entry in entries:
            assert entry.details["occurrence_id"] == full[entry.ordinal].occurrence_id
        choose = [entries[-1], entries[1], entries[-1]]
        wanted = _exact_rows([project.load(item) for item in choose])
        project.create_selection("ordered", choose)
    with calm.open_project(tmp_path / "audit", create=False) as project:
        # An unresolved search wrote no binding; the corrected request can
        # reuse the same study name. The complete empty pair reopens as such.
        retry = project.orientations("retry", settings=BOUNDS).extend(surface_pairs=[(a, b)])
        assert retry.to_rows()[0]["status"] == "complete"
        assert len(retry.candidates()) == 12
        import calm.interface.orientations as execution

        def forbid(*args, **kwargs):
            pytest.fail("Matching ran while reopening a completed search")

        monkeypatch.setattr(execution, "search_interfaces", forbid)
        for label, right in (("full", b), ("empty", wide), ("retry", b)):
            study = project.orientations(label)
            restored = study.extend(surface_pairs=[(a, right)])
            assert restored.reused_pairs == (PAIR,)
        selection = project.load("ordered")
        assert _exact_rows(selection.load_all()) == wanted
        pooled = project.compare_searches([name])
        assert len(pooled.pareto()) == 4
        sigma5 = pooled.where(n_atoms=(30, 30))
        assert len(sigma5.pareto()) == 8
        assert all(c.n_atoms == 30 and not c.is_pareto for c in sigma5.pareto())
