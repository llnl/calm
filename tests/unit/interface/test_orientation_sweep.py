"""Public ordered orientation search, independently enumerated and pooled."""

from decimal import Decimal, ROUND_HALF_EVEN
from itertools import product
import json
from unittest.mock import patch

import pytest

import calm


@pytest.fixture
def plt():
    matplotlib = pytest.importorskip("matplotlib")
    matplotlib.use("Agg")
    from matplotlib import pyplot

    return pyplot


X, Y, Z = HKL = [(1, 0, 0), (1, 1, 0), (1, 1, 1)]


@pytest.fixture(scope="module")
def control():
    cu, ni = calm.tutorial_structure("cu"), calm.tutorial_structure("ni")
    settings = calm.SearchSettings(
        max_supercell_index=8, max_candidates=250, max_principal_strain=0.15
    )
    with patch(
        "calm.interface.orientations.generate_surfaces", wraps=calm.generate_surfaces
    ) as generate:
        sweep = calm.search_orientations(
            cu, ni, millers_a=HKL, millers_b=HKL, layers=3, settings=settings
        )
        assert generate.call_count == 6
    assert isinstance(sweep, calm.OrientationSweep)
    return cu, ni, settings, sweep


def test_direct_pair_parity(control):
    cu, ni, settings, sweep = control
    assert list(sweep.searches) == list(product(HKL, repeat=2))
    assert [row["n_retained"] for row in sweep.to_rows()] == [
        21,
        28,
        8,
        26,
        51,
        10,
        13,
        14,
        18,
    ]
    assert all(row["status"] == "complete" for row in sweep.to_rows())
    for (a, b), actual in sweep.searches.items():
        direct = calm.search_interfaces(
            calm.generate_surfaces(cu, miller=a, layers=3).one(),
            calm.generate_surfaces(ni, miller=b, layers=3).one(),
            settings=settings,
        )
        assert actual.search_request_id == direct.search_request_id
        assert actual.n_admitted == direct.n_admitted == direct.n_retained
        assert [
            (c.occurrence_id, c.scientific_id, c.rank, c.is_pareto) for c in actual
        ] == [(c.occurrence_id, c.scientific_id, c.rank, c.is_pareto) for c in direct]
    assert sum(len(s.pareto) for s in sweep.searches.values()) == 24


def _oracle(items):
    points = [
        (
            c.n_atoms_estimate,
            Decimal(str(c.d_cell)).quantize(Decimal("1e-12"), rounding=ROUND_HALF_EVEN),
        )
        for c in items
    ]
    return [
        not any(a <= x and b <= y and (a < x or b < y) for a, b in points)
        for x, y in points
    ]


@pytest.mark.parametrize("selector", [None, (X, Y), [(Y, X), (X, Y), (Z, Z)]])
def test_pooled_front_and_plot(control, selector, plt):
    sweep = control[-1]
    searches = sweep.searches
    pairs = (
        list(searches)
        if selector is None
        else [selector]
        if isinstance(selector, tuple)
        else selector
    )
    items = [c for pair in pairs for c in searches[pair]]
    pool = sweep.candidates(selector)
    assert isinstance(pool, calm.CandidateCollection)
    assert [c.occurrence_id for c in pool] == [c.occurrence_id for c in items]
    expected = _oracle(items)
    front = sweep.pareto(selector)
    assert list(map(id, front)) == [
        id(c) for c, keep in zip(items, expected, strict=True) if keep
    ]
    if selector is None:
        assert (len(items), len(front)) == (189, 6)
        eligible = pool.where(k_b=(None, 5))
        independent = [c for c in items if c.k_b <= 5]
        result = eligible.pareto(scope="collection")
        assert (len(eligible), len(result), len(front.where(k_b=(None, 5)))) == (65, 6, 5)
        assert [c.occurrence_id for c in result] == [
            c.occurrence_id for c, keep in zip(independent, _oracle(independent), strict=True) if keep
        ]
    view = sweep.plot(selector)
    try:
        assert view.displayed == len(items)
        assert [r["pooled_pareto"] for r in view.rows] == expected
        assert [r["is_pareto"] for r in view.rows] == [c.is_pareto for c in items]
        assert [r["pair"] for r in view.rows] == [
            pair for pair in pairs for _ in searches[pair]
        ]
        assert len(view.groups) == len(pairs)
        assert list(map(id, view.data.sources)) == list(map(id, items))
    finally:
        plt.close(view.figure)


def test_coincident_selection_build_and_export(tmp_path, plt):
    # Parallel signed normals reduce to the same plane, with distinct requests.
    sweep = calm.search_orientations(
        calm.tutorial_structure("cu"),
        calm.tutorial_structure("ni"),
        millers_a=[X, (2, 0, 0)],
        millers_b=[X],
        layers=3,
        settings=calm.SearchSettings(max_supercell_index=1),
    )
    assert len(sweep.pareto()) == 2
    view = sweep.plot()
    try:
        view.export(tmp_path / "front.svg")
        assert "Pooled front" in (tmp_path / "front.svg").read_text()
        view.select_point(*view.points[0])
        assert len(view.selected) == 2
        assert view.table[-1]["pair"] == ((2, 0, 0), X)
        assert len({c.occurrence_id for c in view.selected}) == len(view.selected)
        candidate = view.selected[-1]
        record = view.table[-1]
        assert candidate in sweep.searches[record["pair"]].candidates
        model = candidate.build(gap=1.6, periodic_gap=2.0)
        _, path = calm.export(model, tmp_path / "chosen.vasp", metadata="json")
        (saved,) = json.loads(path.read_text())["members"]
        assert (
            saved["occurrence_id"]
            == record["occurrence_id"]
            == model.candidate.occurrence_id
        )
        assert saved["scientific_id"] == model.scientific_id
    finally:
        plt.close(view.figure)


def _small(*, b="ni", millers=(X,), shifts=None, **controls):
    return calm.search_orientations(
        calm.tutorial_structure("cu"),
        calm.tutorial_structure(b),
        millers_a=[X],
        millers_b=millers,
        layers=3,
        shifts_b=shifts,
        settings=calm.SearchSettings(max_supercell_index=5, **controls),
    )


def test_empty_and_retention_are_distinct(plt):
    empty = _small(max_atoms=1)
    assert empty.to_rows() == [
        dict(pair=(X, X), status="empty", n_admitted=0, n_retained=0, error=None)
    ]
    assert len(empty.pareto()) == len(empty.candidates()) == 0
    with pytest.raises(ValueError, match="Empty search"):
        empty.plot()
    for cap in (0, 1):
        limited = _small(max_candidates=cap)
        with pytest.raises(calm.UnsupportedOperationError, match="truncated"):
            limited.candidates()
        (row,) = limited.to_rows()
        assert (
            row["status"] == "truncated"
            and row["n_admitted"] > row["n_retained"] == cap
        )
        with pytest.raises(ValueError, match="truncated") as caught:
            limited.pareto()
        assert isinstance(caught.value, calm.UnsupportedOperationError)
        message = str(caught.value)
        assert f"A {X} / B {X}" in message
        assert f"Retained {cap} of {row['n_admitted']}" in message
        assert f"max_candidates to at least {row['n_admitted']}" in message
        if cap:
            view = limited.plot()
            assert "partial (truncated)" in view.data.title
            plt.close(view.figure)
        else:
            with pytest.raises(calm.UnsupportedOperationError, match="Partial") as stopped:
                limited.plot()
            assert str(stopped.value) == message


def test_termination_and_failure():
    sweep = _small(b="li2o", millers=[X, Y])
    first, second = sweep.to_rows()
    assert first["status"] == "ambiguous" and first["n_retained"] is None
    assert (X, X) not in sweep.searches
    assert second["status"] in {"empty", "complete"}
    sweep.pareto((X, Y))
    with pytest.raises(calm.UnsupportedOperationError, match="ambiguous.*shifts_b"):
        sweep.pareto()
    chosen = _small(b="li2o", shifts={X: 1})
    assert chosen.searches[X, X].surface_b.termination_shift == 1
    failed = _small(b="li2o", shifts={X: 999})
    assert failed.to_rows()[0]["status"] == "failed"
    with pytest.raises(calm.UnsupportedOperationError, match="failed.*to_rows"):
        failed.pareto()


def test_incomplete_is_local_to_selection(plt):
    failure = calm.IncompleteSearchError(
        "unresolved", settings=calm.SearchSettings(), diagnostic={"index_pair": (1, 1)}
    )
    with patch(
        "calm.interface.orientations.search_interfaces",
        side_effect=[_small().searches[X, X], failure],
    ):
        sweep = _small(millers=[X, Y])
    assert "index_pair" in sweep.to_rows()[1]["error"]
    assert sweep.candidates((X, X))
    with pytest.raises(calm.UnsupportedOperationError, match="incomplete"):
        sweep.candidates()
    assert sweep.pareto((X, X))
    with pytest.raises(calm.UnsupportedOperationError, match="incomplete.*diagnostic") as caught:
        sweep.pareto()
    assert f"A {X} / B {Y}" in str(caught.value)
    view = sweep.plot()
    assert "partial (incomplete)" in view.data.title
    plt.close(view.figure)


def test_invalid_scopes(control):
    sweep = control[-1]
    with pytest.raises(KeyError):
        sweep.plot((X, (-1, 0, 0)))
    with pytest.raises(ValueError, match="Duplicate"):
        sweep.pareto([(X, Y), (X, Y)])
    with pytest.raises(ValueError, match="least one"):
        sweep.plot([])
    with pytest.raises(ValueError, match="Duplicate"):
        _small(millers=[X, X])
    with pytest.raises(TypeError):
        sweep.plot((X, (True, 0, 0)))


def test_sizing_and_per_search_reopen(tmp_path):
    args = (calm.tutorial_structure("cu"), calm.tutorial_structure("ni"))
    options = dict(
        millers_a=[X],
        millers_b=[X],
        settings=calm.SearchSettings(max_supercell_index=1),
    )
    for size in ({}, dict(layers=0), dict(thickness=-2), dict(thickness=4, layers=3)):
        with pytest.raises(ValueError):
            calm.search_orientations(*args, **options, **size)
    sweep = calm.search_orientations(*args, **options, thickness=4)
    with pytest.raises(TypeError):
        calm.OrientationSweep({(Y, X): sweep.searches[X, X]})
    with calm.open_project(tmp_path) as project:
        project.save(sweep.searches[X, X], name="pair")
    with calm.open_project(tmp_path) as project:
        assert project.candidates(search="pair").count() == 1
        assert (
            project.load("pair").best.occurrence_id == sweep.pareto()[0].occurrence_id
        )


def test_large_pair_legend_and_empty_contributor(plt, tmp_path):
    parallel = [(n, 0, 0) for n in range(1, 6)]
    sweep = calm.search_orientations(
        calm.tutorial_structure("cu"),
        calm.tutorial_structure("ni"),
        millers_a=parallel,
        millers_b=[*parallel, Y],
        layers=3,
        settings=calm.SearchSettings(max_supercell_index=1),
    )
    assert sum(row["status"] == "empty" for row in sweep.to_rows()) == 5
    assert len(sweep.pareto()) == 25
    view = sweep.plot()
    try:
        assert "30 ordered pairs" in view.data.title
        assert len(view.groups) == 25
        view.figure.canvas.draw()
        legend = view.axes.get_legend().get_window_extent()
        assert legend.y0 >= 0 and legend.x1 <= view.figure.bbox.x1
        view.export(tmp_path / "large.png")
    finally:
        plt.close(view.figure)


@pytest.fixture(scope="module")
def fluoride_oxide():
    return calm.search_orientations(
        calm.tutorial_structure("lif"),
        calm.tutorial_structure("li2o"),
        millers_a=HKL,
        millers_b=HKL,
        layers=4,
        shifts_a={X: 0, Y: 0, Z: 0},
        shifts_b={X: 1, Y: 0, Z: 2},
        settings=calm.SearchSettings(
            max_supercell_index=8,
            max_candidates=1500,
            max_principal_strain=0.15,
            max_atoms=1000,
        ),
    )


@pytest.mark.parametrize(
    "selector,population,members,vertices",
    [
        ((X, X), 13, 2, 2),
        ([(X, X), (X, Y), (Y, X)], 53, 6, 6),
        (None, 165, 11, 7),
    ],
)
def test_connected_vertices(
    fluoride_oxide, plt, selector, population, members, vertices
):
    from collections import Counter

    sweep = fluoride_oxide
    pairs = (
        list(sweep.searches)
        if selector is None
        else selector
        if isinstance(selector, list)
        else [selector]
    )
    searches = sweep.searches
    candidates = [c for pair in pairs for c in searches[pair]]
    expected = _oracle(candidates)
    assert (len(candidates), sum(expected)) == (population, members)
    coords = {}
    for c, keep in zip(candidates, expected, strict=True):
        if keep:
            key = (
                c.n_atoms,
                Decimal(str(c.d_cell)).quantize(
                    Decimal("1e-12"), rounding=ROUND_HALF_EVEN
                ),
            )
            coords[key] = min(c.d_cell, coords.get(key, c.d_cell))
    assert len(coords) == vertices
    fig, ax = plt.subplots()
    view = sweep.plot(selector, ax=ax)
    try:
        assert view.axes is ax
        assert (ax.get_xlabel(), ax.get_ylabel()) == ("Atom count", "Cell mismatch d_cell (dimensionless)")
        assert [r["in_front"] for r in view.rows] == expected
        assert [r["pooled_pareto"] for r in view.rows] == expected
        assert [r["is_pareto"] for r in view.rows] == [c.is_pareto for c in candidates]
        assert Counter(
            tuple(pos) for artist in ax.collections for pos in artist.get_offsets()
        ) == Counter((c.n_atoms, c.d_cell) for c in candidates)
        (line,) = ax.lines
        assert (line.get_marker(), line.get_linestyle()) == ("o", "-")
        assert list(map(tuple, line.get_xydata())) == [
            (k[0], coords[k]) for k in sorted(coords)
        ]
    finally:
        plt.close(fig)


def test_pooled_click_selects_tied_occurrences(fluoride_oxide, plt, tmp_path):
    from matplotlib.backend_bases import MouseEvent

    sweep = fluoride_oxide
    view = sweep.plot().enable_selection()
    try:
        canvas = view.figure.canvas
        canvas.draw()
        point = next(point for point in view.points if point[0] == 20)
        x, y = view.axes.transData.transform(point)
        canvas.callbacks.process(
            "button_press_event",
            MouseEvent("button_press_event", canvas, x, y, button=1),
        )
        assert len({r["pair"] for r in view.table}) == 3
        tied = [c for c in sweep.pareto() if c.n_atoms == 20]
        assert len(tied) == len(view.selected) == 4
        assert [c.occurrence_id for c in view.selected] == [
            c.occurrence_id for c in tied
        ]
        (chosen,) = [
            c
            for c, r in zip(view.selected, view.table, strict=True)
            if r["pair"] == (Z, Z) and c.supercell_b.tolist() == [[-1, -1], [0, -1]]
        ]
        assert view.select_point(*point) == tuple(
            c for c in tied if c.d_cell == point[1]
        )
        model = chosen.build(alpha=0.5, gap=1.5, translation=(0, 0))
        with calm.open_project(tmp_path / "study") as project:
            project.save(model, name="selected")
        with calm.open_project(tmp_path / "study", read_only=True) as project:
            saved = project.load("selected")
        assert saved.n_atoms == chosen.n_atoms == 20
        _, companion = calm.export(saved, tmp_path / "chosen.vasp", metadata="json")
        (member,) = json.loads(companion.read_text())["members"]
        assert (
            member["occurrence_id"]
            == saved.candidate.occurrence_id
            == chosen.occurrence_id
        )
        assert member["scientific_id"] == model.scientific_id
    finally:
        plt.close(view.figure)


def test_collection_scope_and_tradeoff_axes(fluoride_oxide, plt):
    sweep = fluoride_oxide
    search = sweep.searches[X, X]
    mixed = calm.CandidateCollection([search[0], sweep.searches[Y, X][0]])
    with pytest.raises(ValueError, match="one search"):
        mixed.plot("pareto")
    with pytest.raises(ValueError, match="tradeoff"):
        search.plot("pareto", y="score")
    with pytest.raises(ValueError, match="pareto"):
        search.plot("tradeoff", scope="collection")
    rest = search.where(is_pareto=False)
    views = [
        rest.plot("pareto"),
        rest.plot("pareto", scope="collection"),
        search.plot("tradeoff", x="n_atoms", y="score"),
        mixed.plot("pareto", scope="collection"),
        calm.CandidateCollection().plot("pareto", scope="collection"),
    ]
    try:
        local, subset, custom, combined, empty = views
        assert not local.axes.lines and not empty.axes.lines
        assert subset.axes.lines and combined.axes.lines
        assert [r["in_front"] for r in subset.rows] == _oracle(rest)
        assert not any(r["is_pareto"] for r in subset.rows)
        assert not custom.axes.lines
        assert list(map(tuple, custom.points)) == [(c.n_atoms, c.score) for c in search]
    finally:
        for view in views:
            plt.close(view.figure)


def test_require_complete_and_best_preserve_occurrences_and_explain_empty_plots(plt):
    sweep = _small()
    assert sweep.require_complete() is sweep
    result = sweep.searches[X, X]
    assert result.require_complete() is result
    assert result.require_best() is result.best is result[0]
    empty = _small(max_atoms=1).require_complete().searches[X, X].require_complete()
    assert empty.best is None
    with pytest.raises(calm.UnsupportedOperationError, match="No matches.*size limits"):
        empty.require_best()
    capped = _small(max_candidates=0)
    with pytest.raises(calm.WorkflowError, match="truncated"):
        capped.require_complete()
    retained = capped.searches[X, X]
    assert retained.best is None
    for source, message in ((empty, "No matches"), (retained, "Retained 0 of")):
        view = source.plot("pareto")
        assert any(message in text.get_text() for text in view.axes.texts)
        plt.close(view.figure)
    for cap in (0, 1):
        limited = _small(max_candidates=cap).searches[X, X]
        assert len(limited) == cap
        for operation in (limited.require_complete, limited.require_best):
            with pytest.raises(calm.UnsupportedOperationError, match=f"at least {limited.n_admitted}"):
                operation()


@pytest.mark.parametrize("error", [
    RuntimeError("missing enumeration audit"),
    ValueError("too large for finite enumeration"),
    calm.ProjectPersistenceError("failed write"),
])
def test_sweep_propagates_unexpected_errors_even_if_the_message_resembles_a_limit(error):
    with patch("calm.interface.search.find_prototypes", side_effect=error):
        with pytest.raises(type(error)) as caught:
            _small()
    assert caught.value is error


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("side", ["A", "B"])
def test_stacking_limit_is_local_to_the_affected_cut(tmp_path, reverse, side):
    from ase.build import bulk
    from calm.slab.oriented.termination_identity import StackingOrderExhausted

    zn = bulk("ZnO", "wurtzite", a=3.25, c=5.2, u=.38)
    ga = bulk("GaN", "wurtzite", a=3.19, c=5.18, u=.377)
    p, r = (0, 0, 1), (1, 0, 1)
    with pytest.raises(StackingOrderExhausted, match="max_order=96"):
        calm.generate_surfaces(zn, miller=r, layers=2)
    materials = (zn, ga) if side == "A" else (ga, zn)
    cuts = [r, p] if reverse else [p, r]
    a, b = (cuts, [p]) if side == "A" else ([p], cuts)
    options = dict(millers_a=a, millers_b=b, shifts_a=dict.fromkeys(a, 0), shifts_b=dict.fromkeys(b, 0))
    settings = calm.SearchSettings(
        max_supercell_index=4, max_candidates=None, max_principal_strain=.18, max_atoms=75,
    )

    def check(sweep):
        rows = sweep.to_rows()
        assert [row["pair"] for row in rows] == list(product(a, b))
        failed = rows[0 if reverse else 1]
        assert failed["status"] == "failed" and f"{side}: StackingOrderExhausted" in failed["error"]
        assert str(r) in failed["error"]
        with pytest.raises(calm.UnsupportedOperationError, match="Partial"):
            sweep.candidates()
        assert len(sweep.candidates([(p, p)])) == 7

    check(calm.search_orientations(*materials, layers=2, settings=settings, **options))
    path = tmp_path / "study"
    with calm.open_project(path) as project:
        study = project.orientations("zn", *materials, layers=2, settings=settings)
        check(study.extend(**options))
        assert project.names() == (study.search_name((p, p)),)
    with calm.open_project(path, create=False) as project:
        with patch("calm.interface.orientations.search_interfaces", side_effect=AssertionError):
            resumed = project.orientations("zn").extend(**options)
            check(resumed)
            assert resumed.reused_pairs == ((p, p),)
    if side == "A" and not reverse:
        q = (1, 0, 0)
        with calm.open_project(path, create=False) as project:
            extended = project.orientations("zn").extend(
                millers_a=cuts, millers_b=[p, q], shifts_a={p: 0, r: 0}, shifts_b={p: 0, q: 0},
            )
            assert extended.reused_pairs == ((p, p),)
            assert len(extended.candidates([(p, p)])) == 7
            for row in extended.to_rows()[2:]:
                assert row["status"] == "failed" and "A: StackingOrderExhausted" in row["error"]
    with patch("calm.interface.orientations.generate_surfaces", side_effect=ValueError("unrelated")):
        with pytest.raises(ValueError, match="unrelated"):
            calm.search_orientations(*materials, layers=2, settings=settings, **options)
