"""Reopen and extend individual search snapshots through the public project API."""

import csv
from dataclasses import replace
from itertools import product
from unittest.mock import patch

import pytest

import calm
from tests.unit.interface.test_orientation_sweep import _oracle

pytest.importorskip("sqlalchemy")

X, Y, Z = (1, 0, 0), (1, 1, 0), (1, 1, 1)
PAIRS = list(product((X, Y), (Y, Z)))
BOUNDS = calm.SearchSettings(
    max_supercell_index=6, max_atoms=48, max_principal_strain=0.05, max_candidates=None
)
A, B = [[1, 0], [0, 4]], [[-1, 0], [0, -3]]


def bulks():
    return calm.tutorial_structure("cu"), calm.tutorial_structure("ni")


def ids(items):
    return [m.occurrence_id for m in items]


@pytest.fixture(scope="module")
def fresh():
    return calm.search_orientations(*bulks(), layers=4, settings=BOUNDS, pairs=PAIRS)


def test_extend_reopen_compare_without_matching(tmp_path, fresh):
    with calm.open_project(tmp_path / "project") as p:
        study = p.orientations("cu-ni", *bulks(), layers=4, settings=BOUNDS)
        with patch(
            "calm.interface.orientations.search_interfaces",
            wraps=calm.search_interfaces,
        ) as run:
            first = study.extend(millers_a=[X], millers_b=[Y, Z])
            assert run.call_count == 2 and not first.reused_pairs
        name = study.search_name(PAIRS[0])
        source = p.load(name)
        assert (
            source.requested_settings.max_candidates is None
            and source.settings.max_candidates == 25
        )
        chosen = source.candidates.one(supercell_a=A, supercell_b=B)
        assert (
            chosen.rank == 1
            and source.by_occurrence_id(chosen.occurrence_id) is source[1]
        )
        assert len(source.top(1, by="d_cell", include_ties=True)) == 2
        assert not source.where(n_atoms=(None, 1)).top(
            1, by="d_cell", include_ties=True
        )
        with pytest.raises(calm.AmbiguousSelectionError):
            source.candidates.one(n_atoms=28)
        with pytest.raises(LookupError):
            source.by_occurrence_id("absent")
        rows = p.candidates(search=name, occurrences=True)
        q = rows.where("supercell_a", "==", chosen.supercell_a).where(
            "supercell_b", "==", B
        )
        p.save(q, name="diagonal")
        pick = p.load("diagonal").one()
        p.create_selection("pick", [pick])
    with calm.open_project(tmp_path / "project", create=False) as p:
        study = p.orientations("cu-ni")
        with patch(
            "calm.interface.orientations.search_interfaces",
            wraps=calm.search_interfaces,
        ) as run:
            extension = study.extend(PAIRS[2:])
            assert run.call_count == 2 and [
                r["status"] for r in extension.to_rows()
            ] == ["complete", "empty"]
        with patch(
            "calm.interface.search.find_prototypes",
            side_effect=AssertionError("reran matcher"),
        ):
            repeated = study.extend(PAIRS[::-1])
            assert repeated.reused_pairs == tuple(reversed(PAIRS))
            assert "4 reused" in repeated.summary()
            picked = p.load("pick").one()
            assert picked.occurrence_id == chosen.occurrence_id
            assert picked.build().scientific_id == chosen.build().scientific_id
            for n, total, size, member in [
                (1, 2, 2, True),
                (2, 3, 3, True),
                (4, 5, 2, False),
            ]:
                pool = [m for pair in PAIRS[:n] for m in fresh.searches[pair]]
                expected = [
                    m for m, flag in zip(pool, _oracle(pool), strict=True) if flag
                ]
                comparison = study.compare(PAIRS[:n])
                assert ids(comparison.candidates) == ids(pool) and len(pool) == total
                assert (
                    ids(comparison.pareto()) == ids(expected) and len(expected) == size
                )
                assert comparison.is_pareto(picked) is member
                assert ids(p.compare_searches(comparison.names).pareto()) == ids(
                    expected
                )
            assert not study.compare([PAIRS[-1]]).pareto()
            with pytest.raises(LookupError):
                study.compare([PAIRS[-1]]).is_pareto(picked)
            duplicate = p.compare_searches([name, name])
            assert ids(duplicate.pareto()) == ids(source) * 2
            with pytest.raises(KeyError, match="missing"):
                p.compare_searches([name, "missing"])
    duplicate.write_table(tmp_path / "comparison.csv")
    with (tmp_path / "comparison.csv").open() as table:
        rows = list(csv.DictReader(table))
    assert [r["rank"] for r in rows] == ["0", "1"] * 2
    assert all(r["search"] == name and r["pooled_pareto"] == "True" for r in rows)


def test_sparse_order_and_requested_cut_plot(tmp_path):
    plt = pytest.importorskip("matplotlib.pyplot")
    pairs = [((-2, 0, 0), Y), ((-1, 0, 0), Y)]
    with calm.open_project(tmp_path) as p:
        study = p.orientations("signed", *bulks(), layers=4, settings=BOUNDS)
        with pytest.raises(ValueError, match="Duplicate"):
            study.extend(pairs * 2)
        with pytest.raises(ValueError, match="explicit pairs"):
            study.extend(pairs, millers_a=[X], millers_b=[Y])
        sweep = study.extend(pairs)
        assert list(sweep.searches) == pairs
    with calm.open_project(tmp_path, read_only=True) as p:
        comparison = p.orientations("signed").compare(pairs)
    plot = comparison.plot()
    try:
        assert [r["pair"] for r in plot.rows] == [
            pair for pair in pairs for _ in sweep.searches[pair]
        ]
        assert [r["search"] for r in plot.rows] == [
            study.search_name(r["pair"]) for r in plot.rows
        ]
        assert [r["occurrence_id"] for r in plot.rows] == ids(comparison.candidates)
    finally:
        plt.close(plot.figure)


def test_no_creation_and_incompatible_preparation(tmp_path, fresh):
    path = tmp_path / "new" / "study"
    with pytest.raises(FileNotFoundError):
        calm.open_project(path, create=False)
    assert not list(tmp_path.iterdir())
    with calm.open_project(path) as p:
        with pytest.raises(KeyError, match="pick, built"):
            p.require("pick", "built")
        p.save(fresh.searches[PAIRS[0]], name="100-110")
        cu, ni = bulks()
        cu.info["source"] = "another calculation"
        other = calm.Material.from_ase(cu, property_policy="original_only")
        assert (
            other.scientific_id
            == fresh.searches[PAIRS[0]].surface_a.material.scientific_id
        )
        with patch(
            "calm.interface.orientations.search_interfaces",
            side_effect=AssertionError("ran matcher"),
        ):
            for kwargs in (
                dict(layers=3),
                dict(thickness=3.0),
                dict(material_a=ni),
                dict(material_a=other),
                dict(settings=replace(BOUNDS, max_atoms=49)),
            ):
                with pytest.raises(ValueError, match="Incompatible"):
                    p.orientations("", **kwargs).extend(PAIRS)
            with pytest.raises(ValueError, match="shift"):
                p.orientations("").extend(PAIRS, shifts_a={X: 1})
            assert p.names() == ("100-110",)
            p.apply_cleanup(p.preview_cleanup(names=["100-110"]))
            with pytest.raises(calm.ProjectPersistenceError, match="retired"):
                p.orientations("", *bulks(), layers=4, settings=BOUNDS).extend(PAIRS)


def test_partial_and_truncated_scopes(tmp_path):
    with calm.open_project(tmp_path) as p:
        study = p.orientations(
            "", *bulks(), layers=4, settings=replace(BOUNDS, max_candidates=1)
        )
        partial = study.extend(PAIRS[:2])
        assert [r["status"] for r in partial.to_rows()] == ["truncated", "complete"]
        assert p.names() == ("100-111",)
        with pytest.raises(KeyError):
            study.compare(PAIRS[:2])
        with patch(
            "calm.interface.orientations.search_interfaces",
            wraps=calm.search_interfaces,
        ) as run:
            assert study.extend(PAIRS[:2]).reused_pairs == (PAIRS[1],)
            assert run.call_count == 1
        p.save(partial.searches[PAIRS[0]], name="100-110")
        complete = study.compare([PAIRS[1]])
        assert len(complete.pareto()) == len(complete.where(n_atoms=(None, 48)).pareto()) == 1
        with pytest.raises(calm.UnsupportedOperationError, match="truncated"):
            study.compare(PAIRS[:2])
        with pytest.raises(calm.UnsupportedOperationError, match="truncated"):
            p.compare_searches(["100-111", "100-110"])


def test_metric_parity_streaming_and_nonfront_shortlist(tmp_path, monkeypatch):
    from calm.project.storage import codecs

    search = calm.search_orientations(
        *bulks(),
        pairs=[(X, Y)],
        layers=3,
        settings=calm.SearchSettings(
            max_supercell_index=8, max_candidates=250, max_principal_strain=0.15
        ),
    ).searches[X, Y]
    with calm.open_project(tmp_path) as p:
        p.save(search, name="source")
        q = p.candidates(search="source", occurrences=True)
        with monkeypatch.context() as m:
            m.setattr(
                codecs,
                "decode_stored_record",
                lambda *a, **k: pytest.fail("loaded full candidate"),
            )
            for field in (
                "n_atoms",
                "n_atoms_estimate",
                "k_a",
                "k_b",
                "d_area",
                "d_size",
                "d_cell",
                "d_gamma_deg",
                "d_shape",
                "rel_da",
                "rel_db",
                "strain_norm",
                "max_principal_strain",
                "supercell_a",
                "supercell_b",
            ):
                value = getattr(search[2], field)
                assert q.where(field, "==", value).count() == len(
                    search.where(**{field: value})
                )
            for bad in ([[1, 0], [0, False]], [[1.0, 0], [0, 1]], [1, 2]):
                with pytest.raises(ValueError):
                    q.where("supercell_a", "==", bad).count()
                with pytest.raises(ValueError):
                    search.where(supercell_a=bad)
            with pytest.raises(calm.AmbiguousSelectionError):
                q.one()
            with pytest.raises(LookupError):
                q.where("n_atoms", "<=", 1).one()
            filtered = (
                q.where("n_atoms", "<=", 45)
                .where("buildable", "==", True)
                .order_by("d_cell")
            )
            percent = filtered.where("max_principal_strain", "<=", 14, unit="%")
            decimal = filtered.where("strain", "<=", 0.14)
            pages = list(percent.iter_pages(limit=3))
            assert len(pages) > 1 and not pages[-1].has_more
            rows = [r for page in pages for r in page]
            expected = search.where(
                n_atoms=(None, 45), max_principal_strain=(None, 0.14), buildable=True
            ).top(len(search), by="d_cell")
            assert [r.details["occurrence_id"] for r in rows] == ids(expected)
            assert [r.content_id for r in rows] == [
                r.content_id for r in decimal.page(limit=200)
            ]
        index = next(i for i, item in enumerate(expected) if not item.is_pareto)
        member = rows[index]
        chosen = p.load(member)
        assert chosen.rank == expected[index].rank and not chosen.is_pareto
        p.create_selection("list", [member, rows[0], member])
    with calm.open_project(tmp_path, read_only=True) as p:
        selection = p.load("list")
        with pytest.raises(calm.AmbiguousSelectionError, match="load_all"):
            selection.one()
        assert ids(selection.load_all()) == ids([chosen, expected[0], chosen])


def test_damaged_recipe_cannot_silently_filter_a_match(tmp_path, fresh):
    import sqlite3
    from contextlib import closing

    with calm.open_project(tmp_path) as p:
        p.save(fresh.searches[PAIRS[0]], name="source")
    with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db:
        db.execute("UPDATE snapshot_blocks SET data=x'00' WHERE kind='recipe'")
        db.commit()
    with calm.open_project(tmp_path, read_only=True) as p:
        with pytest.raises(calm.ProjectPersistenceError, match="query inputs"):
            p.candidates(search="source").where("n_atoms", "<=", 32).count()


@pytest.mark.parametrize("pair,count", [(PAIRS[0], 2), (PAIRS[-1], 0)])
def test_interruption_commits_even_empty_before_next_pair(tmp_path, pair, count):
    requested = [pair, PAIRS[1]]
    with calm.open_project(tmp_path) as p:
        study = p.orientations("resume", *bulks(), layers=4, settings=BOUNDS)
        calls = []

        def interrupt_second(a, b, **kwargs):
            calls.append(a)
            if len(calls) == 2:
                raise KeyboardInterrupt
            return calm.search_interfaces(a, b, **kwargs)

        with patch("calm.interface.orientations.search_interfaces", side_effect=interrupt_second):
            with pytest.raises(KeyboardInterrupt):
                study.extend(requested)
    with calm.open_project(tmp_path, create=False) as p:
        assert p.names() == (study.search_name(pair),)
        assert len(p.load(study.search_name(pair))) == count
        with patch("calm.interface.orientations.search_interfaces", wraps=calm.search_interfaces) as matcher:
            result = p.orientations("resume").extend(requested)
        assert result.reused_pairs == (pair,) and matcher.call_count == 1


def test_padded_ionic_study(tmp_path):
    a, b = [calm.tutorial_structure(key) for key in ("lif", "li2o")]
    left = [calm.generate_surfaces(a, miller=h, layers=3, vacuum=10).one(termination_top=t)
            for h, t in zip((X, Y, Z), ("LiF", "LiF", "Li"), strict=True)]
    right = [calm.generate_surfaces(b, miller=h, layers=3, vacuum=10).one(termination_bottom=t)
             for h, t in zip((X, Y, Z), ("O", "Li₂O", "O"), strict=True)]
    pairs = list(product(left, right))
    bounds = calm.SearchSettings(max_supercell_index=2, max_candidates=250, max_principal_strain=0.20)
    standalone = calm.search_orientations(surface_pairs=pairs, settings=bounds)
    assert [r["n_retained"] for r in standalone.to_rows()] == [1, 0, 1, 0, 1, 0, 0, 1, 2]
    with calm.open_project(tmp_path) as p:
        result = p.orientations("ionic", settings=bounds).extend(surface_pairs=pairs)
        for (one,two), single, saved in zip(pairs, standalone.searches.values(), result.searches.values(), strict=True):
            direct = calm.search_interfaces(one,two,settings=bounds)
            assert ids(direct) == ids(single) == ids(saved)
            assert single.scientific_id == saved.scientific_id == direct.scientific_id
    with calm.open_project(tmp_path, create=False) as p:
        with patch("calm.interface.orientations.search_interfaces", side_effect=AssertionError("matched")):
            study = p.orientations("ionic")
            assert len(study.extend(surface_pairs=pairs).reused_pairs) == 9
            different = calm.generate_surfaces(a, miller=X, layers=3, vacuum=9).one()
            with pytest.raises(ValueError, match="Incompatible"):
                study.extend(surface_pairs=[(different,right[0])])


def test_strain_norm_round_trip_across_nine_pairs(tmp_path):
    settings = calm.SearchSettings(
        max_supercell_index=8, max_candidates=250, max_principal_strain=0.15
    )
    pairs = list(product((X, Y, Z), repeat=2))
    with calm.open_project(tmp_path) as project:
        study = project.orientations("cu-ni", *bulks(), layers=3, settings=settings)
        study.extend(pairs)
        names = [study.search_name(pair) for pair in pairs]
        entries = [
            entry for name in names
            for entry in project.candidates(search=name, occurrences=True).order_by("rank").page(limit=200)
        ]
        assert len(entries) == 189
        project.create_selection("repeats", entries + entries[:15])

    with calm.open_project(tmp_path, create=False) as project:
        front = project.compare_searches(names).pareto()
        assert len(front) == 6
        choices = front.where(n_atoms=(None, 30)).top(1, by="d_cell", include_ties=True)
        assert len(choices) == 4 and all(c.n_atoms == 6 for c in choices)
        columns = ["occurrence_id", "strain_norm"]
        frozen = project.load("repeats").to_rows(columns=columns)
        assert len(frozen) == 204 and frozen[189:] == frozen[:15]
        offset = 0
        for name in names:
            q = project.candidates(search=name, occurrences=True).order_by("rank")
            rows = q.to_rows(columns=columns)
            assert frozen[offset:offset + len(rows)] == rows
            offset += len(rows)
            for row in rows:
                exact = q.where("occurrence_id", "==", row["occurrence_id"])
                value = row["strain_norm"]
                assert project.load(exact.one()).strain_norm == value
                assert exact.where("strain_norm", "==", value).count() == 1
                assert exact.where("strain_norm", "<=", value).count() == 1
        assert offset == 189


def test_detached_plot_freezes_exact_named_positions(tmp_path, fresh):
    pytest.importorskip("matplotlib")
    from matplotlib import pyplot as plt
    from matplotlib.backend_bases import MouseEvent

    path = tmp_path / "study"
    with calm.open_project(path) as project:
        project.save(fresh.searches[PAIRS[1]], name="retire")
        for name in ("100-110", "alias"):
            project.save(fresh.searches[PAIRS[0]], name=name)
        project.save(fresh.searches[PAIRS[-1]], name="110-111")
        study = project.orientations("").compare([PAIRS[0], PAIRS[-1]])
        repeated = project.compare_searches(["100-110", "alias", "100-110"])
        assert "6 matches" in repr(repeated) and len(repr(repeated)) < 160
        retired = project.compare_searches(["retire"])
    with patch("calm.interface.orientations.search_interfaces", side_effect=AssertionError):
        view = repeated.plot()
        marker = study.plot().enable_selection()
        assert "empty: 110-111" in marker.data.title
        stale = retired.plot()
        try:
            with calm.open_project(path, create=False) as project:
                with pytest.raises(ValueError):
                    view.save_selection(project, "empty")
                view.select_point(*view.points[0])
                assert view.selected_indices == (0, 2, 4)
                view.save_selection(project, "exact")
                view.enable_selection()
                canvas = view.figure.canvas
                canvas.draw()
                x, y = view.axes.transData.transform(view.points[0])
                canvas.callbacks.process("button_press_event", MouseEvent("button_press_event", canvas, x, y, button=1))
                assert view.selected_indices == (0, 1)
                view.save_selection(project, "repeated-click")
                view.select_rectangle(0, 0, 40, 1)
                assert view.selected_indices == tuple(range(6))
                view.rows[0]["search"] = "fake"
                with pytest.raises(TypeError):
                    project.create_selection("bare", view.selected)
                view.save_selection(project, "box")
                canvas = marker.figure.canvas
                canvas.draw()
                x, y = marker.axes.transData.transform(marker.points[0])
                canvas.callbacks.process("button_press_event", MouseEvent("button_press_event", canvas, x, y, button=1))
                assert marker.selected_indices == (0, 1)
                marker.save_selection(project, "ties")
                stale.select_point(*stale.points[0])
                project.apply_cleanup(project.preview_cleanup(names=["retire"]))
                with pytest.raises((KeyError, calm.ProjectPersistenceError)):
                    stale.save_selection(project, "stale")
                assert {"empty", "bare", "stale"}.isdisjoint(project.names())
            with calm.open_project(tmp_path / "other") as other:
                with pytest.raises(ValueError):
                    view.save_selection(other, "foreign")
                assert not other.names()
            with calm.open_project(path, read_only=True) as project:
                assert ids(project.load("ties").load_all()) == ids(marker.selected)
                assert ids(project.load("repeated-click").load_all()) == ids(marker.selected)
                models = [candidate.build() for candidate in marker.selected]
                models += [models[0], models[0].candidate.build(gap=2.5)]
                calm.export(models, tmp_path / "models", metadata="json")
                assert calm.verify_export(tmp_path / "models", source=models)
                with pytest.raises(ValueError, match="index 0"):
                    calm.verify_export(tmp_path / "models", source=[models[1], *models[1:]])
                assert ids(project.load("exact").load_all()) == ids(view.selected[::2])
                saved = project.load("box")
                assert [(e.search, e.ordinal) for e in saved.page()] == [
                    (name, i) for name in repeated.names for i in (0, 1)
                ]
                for a, b in zip(saved.load_all(), view.selected, strict=True):
                    assert a.supercell_a.tolist() == b.supercell_a.tolist()
                    assert a.supercell_b.tolist() == b.supercell_b.tolist()
                    assert a.build().scientific_id == b.build().scientific_id
        finally:
            for plot in (view, marker, stale):
                plt.close(plot.figure)


def test_filtered_comparison_reopens_exact_alias_positions(tmp_path):
    from matplotlib import pyplot as plt

    path = tmp_path / "nine"
    pairs = list(product((X, Y, Z), repeat=2))
    settings = calm.SearchSettings(
        max_supercell_index=8, max_atoms=1000, max_candidates=250, max_principal_strain=.15,
    )
    with calm.open_project(path) as project:
        study = project.orientations("", *bulks(), layers=3, settings=settings)
        study.extend(pairs)
        names = [study.search_name(pair) for pair in pairs]
        project.save(project.load(names[1]), name="alias")
        repeated = names + ["alias", names[1]]
        source_ids = {
            (name, entry.ordinal): entry.exact_id()
            for name in dict.fromkeys(repeated)
            for entry in project.candidates(search=name, occurrences=True).page(limit=200)
        }
        original = study.compare(pairs)
        pool = project.compare_searches(repeated)
        expected = [
            (name, i, candidate)
            for name in repeated for i, candidate in enumerate(project.load(name))
            if candidate.k_b <= 5
        ]
        project.create_selection("fixed", [project.candidates(search=names[0]).page()[0]])
        before = project.names()
        fixed_id = project.lineage("fixed").root_content_id

    with patch("calm.interface.orientations.search_interfaces", side_effect=AssertionError):
        eligible = original.where(k_b=(None, 5))
        assert len(original.candidates) == 189
        assert len(original.pareto().where(k_b=(None, 5))) == 5
        assert len(eligible.candidates) == 65 and len(eligible.pareto()) == 6
        expected_front = [c for c, keep in zip(eligible.candidates, _oracle(eligible.candidates), strict=True) if keep]
        assert ids(eligible.pareto()) == ids(expected_front)
        with pytest.raises(ValueError, match="Unknown"):
            eligible.where(unknown=2)
        with pytest.raises(ValueError, match="filter"):
            eligible.where(k_b=500).plot()
        subset = pool.where(k_b=(None, 5))
        assert subset.names == tuple(repeated)
        assert len(subset.candidates) == 103 and len(subset.pareto()) == 8
        assert ids(subset.candidates) == ids(c for _, _, c in expected)
        assert [r["search"] for r in subset.to_rows()] == [n for n, _, _ in expected]
        assert len(subset.where(n_atoms=(None, 30)).candidates) == sum(c.n_atoms <= 30 for _, _, c in expected)
        view = subset.plot()
        try:
            assert sum(row["in_front"] for row in view.rows) == 8
            view.select_rectangle(0, 0, 30, .1)
            selected = [(n, i, c) for n, i, c in expected if c.n_atoms <= 30 and c.d_cell <= .1]
            assert len(selected) == len(view.selected) == 13
            with calm.open_project(path, create=False) as project:
                assert project.names() == before
                view.save_selection(project, "picked")
                view.select_rectangle(-1, -1, 1000, 1)
                view.save_selection(project, "all-eligible")
            with calm.open_project(path, read_only=True) as project:
                assert project.lineage("fixed").root_content_id == fixed_id
                for name, wanted in (("picked", selected), ("all-eligible", expected)):
                    saved = project.load(name)
                    entries = saved.page(limit=200)
                    assert [e.details["selection_position"] for e in entries] == list(range(len(wanted)))
                    assert [(e.search, e.ordinal, e.exact_id()) for e in entries] == [
                        (n, i, source_ids[n, i]) for n, i, _ in wanted
                    ]
                    for loaded, (_, _, candidate) in zip(saved.load_all(), wanted, strict=True):
                        assert loaded.occurrence_id == candidate.occurrence_id
                        assert loaded.supercell_a.tolist() == candidate.supercell_a.tolist()
                        assert loaded.supercell_b.tolist() == candidate.supercell_b.tolist()
        finally:
            plt.close(view.figure)


def test_filtered_links_require_exact_origins(tmp_path, fresh):
    from matplotlib import pyplot as plt

    def setup(path):
        with calm.open_project(path) as project:
            for name in ("one", "alias"):
                project.save(fresh.searches[PAIRS[0]], name=name)
            project.save(fresh.searches[PAIRS[-1]], name="empty")
            return project.compare_searches(["one", "alias", "empty"])

    path = tmp_path / "first"
    first = setup(path)
    other = setup(tmp_path / "other")
    with calm.open_project(path, create=False) as project:
        reversed_names = project.compare_searches(["alias", "one"])
        project.save(fresh.searches[PAIRS[1]], name="retire")
        transient = project.compare_searches(["one", "retire", "empty"])
    views = [cmp.where(supercell_a=A, supercell_b=B).plot() for cmp in (first, first, reversed_names, other)]
    view, same, reverse, foreign = views
    try:
        stale = transient.where(n_atoms=(None, 48)).plot()
        views.append(stale)
        stale.select_rectangle(0, 0, 100, 1)
        narrowed = transient.where(supercell_a=A, supercell_b=B).plot()
        views.append(narrowed)
        assert "empty: empty" in narrowed.data.title
        assert "filtered out: retire" in narrowed.data.title
        assert "empty: empty" in view.data.title
        view.rows[0]["search"] = "edited"
        view.link(same)
        for wrong in (reverse, foreign):
            with pytest.raises(ValueError, match="ordered"):
                view.link(wrong)
        same.select_rectangle(0, 0, 100, 1)
        assert view.selected_indices == (0, 1)
        with calm.open_project(path, create=False) as project:
            selection = view.save_selection(project, "exact")
            saved = selection.plot("tradeoff")
            views.append(saved)
            view.link(saved)
            assert saved.selected_indices == (0, 1)
            foreign.select_rectangle(0, 0, 100, 1)
            with pytest.raises(ValueError):
                foreign.save_selection(project, "foreign")
            project.apply_cleanup(project.preview_cleanup(names=["retire"]))
            with pytest.raises((KeyError, calm.ProjectPersistenceError)):
                stale.save_selection(project, "retired")
            assert {"foreign", "retired"}.isdisjoint(project.names())
    finally:
        for plot in views:
            plt.close(plot.figure)
