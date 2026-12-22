"""Check source selection and the separate ordering of primitive pair classes."""

import json
from dataclasses import replace
from itertools import permutations
from math import inf, nextafter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import calm
from calm.interface.matching import _orchestrator as coupled


def _collect(classes, ranks, key, index, score, distance, *, atoms=2, size=0.0):
    member = SimpleNamespace(
        k=1, H=np.eye(2, dtype=int), oriented_N=np.eye(2, dtype=int)
    )
    source = SimpleNamespace(
        member_a=member,
        member_b=member,
        factorization=SimpleNamespace(repeat_index=1),
        source_pair=(1, 0, 0, 1, 1, index, 0, 1),
        correspondence=(1, index, 0, 1),
    )
    geometry = SimpleNamespace(
        match_score=score,
        ai_strain=SimpleNamespace(d_cell=distance),
        atom_count=atoms,
        d_size=size,
    )
    coupled._consider_candidate(
        classes,
        ranks,
        geometry=geometry,
        source=source,
        provenance=None,
        pair_canonicalization=SimpleNamespace(key=key),
        pair_identity_policy=None,
        weight=0.5,
    )


_BASE = 0.5
_EDGE = _BASE + 64 * np.finfo(float).eps
_HALF = (
    0.5000000000005  # adjacent floats on opposite sides of a 12-place rounding boundary
)


@pytest.mark.parametrize(
    ("values", "winner"),
    [
        ([nextafter(_EDGE, -inf), _BASE], 0),
        ([_EDGE, _BASE], 0),
        ([_BASE + 1e-6, nextafter(_BASE, inf), _BASE], 1),
        ([nextafter(_EDGE, inf), _BASE], 1),
        ([nextafter(_HALF, inf), nextafter(_HALF, -inf)], 0),
        ([_BASE + 1e-7, _BASE], 1),
        (
            [_BASE + 96 * np.finfo(float).eps, _BASE + 48 * np.finfo(float).eps, _BASE],
            1,
        ),
    ],
)
@pytest.mark.parametrize("metric", ["score", "distance"])
def test_minimum_window_is_independent_of_visit_order(values, winner, metric):
    for order in permutations(range(len(values))):
        classes, ranks = {}, {}
        for i in order:
            score, distance = (
                (values[i], _BASE) if metric == "score" else (_BASE, values[i])
            )
            _collect(classes, ranks, (1,), i, score, distance)
        selected = classes[(1,)].select()
        assert selected.source.correspondence[1] == winner
        assert selected.rank[0 if metric == "score" else 1] == values[winner]
        assert classes[(1,)].source_count == len(values)


def test_distance_anchor_is_computed_only_after_the_score_window():
    # An early low distance ceases to be eligible when the score minimum falls.
    values = [(0.7, 0.1), (_EDGE, 0.5), (_BASE, 0.6)]
    for order in permutations(range(3)):
        classes, ranks = {}, {}
        for i in order:
            _collect(classes, ranks, (1,), i, *values[i])
        assert classes[(1,)].select().source.correspondence[1] == 1


def test_signed_integer_witness_order_and_identical_metric_coalescing():
    for order in permutations((2, -2, -11)):
        classes, ranks = {}, {}
        for i in order:
            _collect(classes, ranks, (1,), i, _BASE, _BASE)
        pending = classes[(1,)]
        assert pending.select().source.correspondence[1] == -11
        assert len(pending.contenders) == 1
        assert pending.source_count == 3


def _expected_keys(metrics):
    """Reduce sets of (score, distance, atoms, size, key) independently."""
    remaining = set(metrics)
    ordered = []
    eps = 64 * np.finfo(float).eps
    while remaining:
        score = min(row[0] for row in remaining)
        band = {row for row in remaining if row[0] - score <= eps}
        remaining -= band
        while band:
            d = min(row[1] for row in band)
            tied = {row for row in band if row[1] - d <= eps * max(1, d)}
            ordered.extend(row[-1] for row in sorted(tied, key=lambda r: (r[2], r[-1])))
            band -= tied
    return ordered


def test_cross_class_order_preserves_unrounded_selected_metrics(monkeypatch):
    state = coupled._CoupledMatchSearchState(audit=None)
    args = state.classes_by_key, state.representative_ranks
    _collect(*args, (1,), 1, nextafter(_BASE, -inf), _BASE)
    _collect(*args, (1,), 0, nextafter(_BASE, inf), _BASE)
    _collect(*args, (2,), 0, _BASE, _BASE)
    monkeypatch.setattr(
        coupled._PendingMatchClass, "materialize", lambda self, winner: winner
    )
    selected = coupled._finalize_coupled_match_search(state)
    assert [entry.pair_canonicalization.key for entry in selected] == [(1,), (2,)]
    assert selected[0].geometry.match_score == nextafter(_BASE, inf)
    assert selected[1].geometry.match_score == _BASE


@pytest.mark.parametrize("inject", [False, True], ids=["native", "perturbed"])
def test_search_preserves_source_choices_under_observed_score_perturbations(
    monkeypatch,
    inject,
):
    a = calm.generate_surfaces(
        calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    b = calm.generate_surfaces(
        calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_bottom="O", termination_shift=1)
    # Target exact classes independently of their historical ranks.
    alternatives = {
        (-9, -7, -3, -1, 8, 6, 0, 1): (
            [[-2, -3], [2, -3], [1, 3], [-2, 2]],
            0.6287513611620998,
            0.6287513611621003,
        ),
        (-10, -10, 1, 0, -8, -8, 0, 1): (
            [[1, 1], [0, 10], [-1, 0], [0, -8]],
            0.6984234000869702,
            0.6984234000869703,
        ),
    }
    seen = set()
    original = coupled._consider_candidate

    def perturb(*args, geometry, pair_canonicalization, **kwargs):
        key = pair_canonicalization.key
        if key in alternatives:
            matrix, low, high = alternatives[key]
            favored = geometry.build_matrix.tolist() == matrix
            seen.add((key, favored))
            geometry = replace(geometry, match_score=low if favored else high)
        return original(
            *args,
            geometry=geometry,
            pair_canonicalization=pair_canonicalization,
            **kwargs,
        )

    if inject:
        monkeypatch.setattr(coupled, "_consider_candidate", perturb)
    result = calm.search_interfaces(
        a,
        b,
        max_principal_strain=0.15,
        max_atoms=1000,
        max_supercell_index=12,
        max_candidates=60,
    )
    rows = result.admitted_population_witness
    by_key = {tuple(row["primitive_pair_key"]): row for row in rows}
    if inject:
        assert len(seen) == 4
    fixture = (
        Path(__file__).resolve().parents[1] / "fixtures/material/m00a_b01_matching.json"
    )
    expected = json.loads(fixture.read_text(encoding="utf-8"))["search"][
        "retained_candidates"
    ]
    baseline = {tuple(c["pair_identity"]["primitive_pair_key"]): c for c in expected}
    assert by_key.keys() == baseline.keys()
    for key, row in by_key.items():
        reference = baseline[key]
        assert row["n_atoms_interface"] == reference["n_atoms_estimate"]
        assert row["is_pareto"] == reference["is_pareto"]
        assert row["pareto_d_cell_key"] == reference["pareto_d_cell_key"]
        assert row["pareto_rank"] == reference["pareto_rank"]
    assert len(by_key) == len(rows) == 60
    assert result.n_accepted_correspondences == 1392
    assert list(by_key) == _expected_keys(
        (r["score"], r["d_cell"], r["n_atoms_interface"], r["d_size"], key)
        for key, r in by_key.items()
    )
    assert sum(row["is_pareto"] for row in rows) == 2
    first, second = (by_key[key] for key in alternatives)
    assert first["build_N_B"] == [[-1, 3], [-2, -2]]
    assert second["build_N_A"] == [[1, -1], [0, 10]]
    assert [c.rank for c in result.top(60)] == list(range(60))
    if not inject:
        assert result.verify_identity()
        for row in (first, second):
            candidate = result[row["rank"]]
            built = candidate.build()
            evidence = built.atoms.info["calm:interface_construction"]
            assert evidence["occurrence_id"] == candidate.occurrence_id
            assert np.array_equal(evidence["supercell_a_N_tot"], row["build_N_A"])
            assert np.array_equal(evidence["supercell_b_N_tot"], row["build_N_B"])


def test_distance_budget_scales_from_minimum_above_one():
    edge = 2.0 + 128 * np.finfo(float).eps
    for distance, expected in [(edge, 0), (nextafter(edge, inf), 1)]:
        classes, ranks = {}, {}
        _collect(classes, ranks, (1,), 0, _BASE, distance)
        _collect(classes, ranks, (1,), 1, _BASE, 2.0)
        assert classes[(1,)].select().source.correspondence[1] == expected


def test_asymmetric_selection_matches_batch_minima_and_reversed_traversal(monkeypatch):
    a = calm.generate_surfaces(
        calm.tutorial_structure("lif"), miller=(1, 1, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    b = calm.generate_surfaces(
        calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_bottom="O", termination_shift=1)
    consider = coupled._consider_candidate
    visits = []
    groups = {}

    def collect(*args, **kwargs):
        visits.append(kwargs)
        source = kwargs["source"]
        geometry = kwargs["geometry"]
        pair = kwargs["pair_canonicalization"].key
        witness = (
            (source.member_a.k, source.member_b.k),
            source.factorization.repeat_index,
            tuple(source.member_a.H.flat),
            tuple(source.member_b.H.flat),
            tuple(source.member_a.oriented_N.flat),
            tuple(source.member_b.oriented_N.flat),
            source.correspondence,
        )
        groups.setdefault(pair, []).append(
            (geometry.match_score, geometry.ai_strain.d_cell, witness)
        )
        return consider(*args, **kwargs)

    monkeypatch.setattr(coupled, "_consider_candidate", collect)
    result = calm.search_interfaces(
        a,
        b,
        max_principal_strain=0.15,
        max_atoms=1000,
        max_supercell_index=12,
        max_candidates=500,
    )
    assert len(groups) == len(result) == 148
    assert result.verify_identity()
    state = coupled._CoupledMatchSearchState(audit=None)
    for kwargs in reversed(visits):
        consider(state.classes_by_key, state.representative_ranks, **kwargs)
    budget = 64 * np.finfo(float).eps
    for key, values in groups.items():
        best = min(score for score, _, _ in values)
        near = [row for row in values if row[0] - best <= budget]
        distance = min(row[1] for row in near)
        expected = min(
            w for _, d, w in near if d - distance <= budget * max(1, distance)
        )
        assert state.classes_by_key[key].select().witness == expected
    reverse = coupled._finalize_coupled_match_search(state)
    for item, row in zip(reverse, result.admitted_population_witness, strict=True):
        assert item.pair_key == tuple(row["primitive_pair_key"])
        assert item.representative.match_score == row["score"]
        assert item.representative.ai_strain.d_cell == row["d_cell"]
        assert item.representative.build_N_A.tolist() == row["build_N_A"]
        assert item.representative.build_N_B.tolist() == row["build_N_B"]


def _square_slab(n_atoms, stretch=1.0):
    cell = np.diag([stretch, 1.0 / stretch, 10.0])
    return SimpleNamespace(
        n_atoms=n_atoms, atoms=SimpleNamespace(cell=SimpleNamespace(array=cell))
    )


@pytest.mark.parametrize("delta", [0.0, np.spacing(0.5)])
def test_exchange_atom_count_precedes_witness_for_exact_and_near_ties(delta):
    for order in permutations((0, 1)):
        classes, ranks = {}, {}
        for i in order:
            _collect(
                classes,
                ranks,
                (1,),
                i,
                0.5 + i * delta,
                0.5 + i * delta,
                atoms=8 - i,
                size=np.log((8 - i) / 3),
            )
        selected = classes[(1,)].select()
        assert selected.geometry.atom_count == 7
        assert selected.source.correspondence[1] == 1
        assert selected.rank[:2] == (0.5 + delta, 0.5 + delta)


def test_native_exchange_preserves_selected_source_and_anchored_order(monkeypatch):
    groups = {}
    consider = coupled._consider_candidate

    def record(*args, **kwargs):
        s = kwargs["source"]
        g = kwargs["geometry"]
        witness = (
            (s.member_a.k, s.member_b.k),
            s.factorization.repeat_index,
            tuple(s.member_a.H.flat),
            tuple(s.member_b.H.flat),
            tuple(s.member_a.oriented_N.flat),
            tuple(s.member_b.oriented_N.flat),
            s.correspondence,
        )
        key = kwargs["pair_canonicalization"].key
        groups.setdefault(key, []).append((g, witness, s))
        return consider(*args, **kwargs)

    monkeypatch.setattr(coupled, "_consider_candidate", record)
    classes = coupled.enumerate_coupled_match_classes_core(
        _square_slab(1),
        _square_slab(2),
        k_max=3,
        eps_principal_max=0.71,
        w_match=1.0,
        identify_material_exchange=True,
        surface_symmetry_mode="identity_only",
    )
    assert len(classes) == len(groups) == 227
    by_key = {item.pair_key: item for item in classes}
    assert by_key[(-3, -2, 0, -1, 2, 1, 0, 1)].representative.atom_count == 7
    budget = 64 * np.finfo(float).eps
    expected_order = []
    for key, entries in groups.items():
        best = min(g.match_score for g, _, _ in entries)
        eligible = [e for e in entries if e[0].match_score - best <= budget]
        d = min(g.ai_strain.d_cell for g, _, _ in eligible)
        g, _, source = min(
            (e for e in eligible if e[0].ai_strain.d_cell - d <= budget * max(1, d)),
            key=lambda e: (e[0].atom_count, e[1]),
        )
        expected_order.append(
            (g.match_score, g.ai_strain.d_cell, g.atom_count, g.d_size, key)
        )
        item = by_key[key]
        assert item.source_count == len(entries)
        rep = item.representative
        assert (
            rep.match_score,
            rep.ai_strain.d_cell,
            rep.atom_count,
            rep.d_size,
        ) == expected_order[-1][:4]
        assert np.array_equal(rep.build_N_A, g.build_matrix[:2])
        assert np.array_equal(rep.build_N_B, g.build_matrix[2:])
        assert np.array_equal(rep.build_R_A, g.build_r_a)
        assert np.array_equal(rep.build_R_B, g.build_r_b)
        assert np.array_equal(
            rep.ai_strain.principal_strains, g.ai_strain.principal_strains
        )
        assert (
            tuple(rep.source_provenance.source_pair_matrix.flat) == source.source_pair
        )
        assert (
            tuple(rep.source_provenance.correspondence_U_B.flat)
            == source.correspondence
        )
    assert [item.pair_key for item in classes] == _expected_keys(expected_order)


@pytest.mark.parametrize("metric", ["match_score", "d_cell", "d_size"])
@pytest.mark.parametrize("bad", [inf, -inf, float("nan")])
def test_nonfinite_rank_rejected_before_aggregation(metric, bad):
    classes, ranks = {}, {}
    # A noncompetitive invalid source must not disappear outside the window.
    _collect(classes, ranks, (1,), 1, 0.1, 0.1)
    before = ranks.copy()
    with pytest.raises(
        ValueError, match=f"^{metric} must be a finite nonnegative real$"
    ):
        _collect(
            classes,
            ranks,
            (1,),
            0,
            bad if metric == "match_score" else 0.9,
            bad if metric == "d_cell" else 0.1,
            size=bad if metric == "d_size" else 0.0,
        )
    assert ranks == before and classes[(1,)].source_count == 1


def test_tiny_positive_limit_reports_overflow_and_respects_endpoint_weights():
    def search(limit, weight):
        return coupled.enumerate_coupled_match_classes_core(
            _square_slab(1),
            _square_slab(1, 1 + 5e-15),
            k_max=1,
            eps_principal_max=limit,
            w_match=weight,
            surface_symmetry_mode="identity_only",
        )

    tiny = nextafter(0.0, 1.0)
    with pytest.raises(
        ValueError, match="^match_score must be a finite nonnegative real$"
    ):
        search(tiny, 1.0)
    for limit, weight in [(tiny, 0.0), (0.0, 1.0), (1e-300, 1.0)]:
        items = search(limit, weight)
        assert len(items) == 4
        assert all(np.isfinite(item.representative.match_score) for item in items)
        if not limit or not weight:
            assert all(item.representative.match_score == 0.0 for item in items)
