"""Frozen membership, explicit query reevaluation and exact downstream inputs."""

from contextlib import closing
import json
import sqlite3
import subprocess
import sys

import pytest

pytest.importorskip("sqlalchemy")
import calm
from calm.exceptions import ProjectPersistenceError
from calm.project.storage import codecs, compact, discovery, selections
from calm.project.storage.store import SnapshotNameConflictError
from tests.unit.project import test_discovery_p04, test_queries_p04

pair = test_discovery_p04.pair
searches = test_queries_p04.searches


def occurrence_ids(selection):
    return tuple(row.details["occurrence_id"] for row in selection.page(limit=200))


def test_only_explicit_refresh_acquires_new_occurrences(tmp_path, pair):
    short, full = pair
    with calm.open_project(tmp_path) as p:
        p.save(short, name="one")
        matches = (
            p.candidates(occurrences=True)
            .where("buildable", "==", True)
            .order_by("strain")
        )
        p.save(matches, name="matches")
        fixed = p.create_selection("fixed", matches)
        dynamic = p.create_selection("dynamic", p.load("matches"), dynamic=True)
        assert (fixed.dynamic, dynamic.dynamic) == (False, True)
        original = occurrence_ids(fixed)
        assert set(original) == {c.occurrence_id for c in short}
        assert occurrence_ids(dynamic) == original
        assert dynamic.refresh(name="dynamic").content_id == dynamic.content_id
        with pytest.raises(ValueError, match="fixed"):
            fixed.refresh(name="bad")
        with p._record():
            selected = p.load(dynamic.page()[1])
            built = selected.build()
            p.save(built, name="built")
        p.save(full, name="two")
        assert p.load("matches").count() == 7
        assert (
            occurrence_ids(p.load("fixed"))
            == occurrence_ids(p.load("dynamic"))
            == original
        )
        with pytest.raises(SnapshotNameConflictError):
            dynamic.refresh(name="dynamic")
        assert p.summary()["selections"] == 2
        new = dynamic.refresh(name="updated")
        assert new.count() == 7 and p.summary()["selections"] == 3
        assert occurrence_ids(new) == occurrence_ids(p.load("matches"))
        assert [r["names"] for r in new.history()] == [("dynamic",), ("updated",)]
        delta = new.diff(dynamic)
        assert delta["removed"] == ()
        assert {occurrence_ids(new)[i] for i in delta["added"]} == {
            c.occurrence_id for c in full
        }
        assert all(original[i] == occurrence_ids(new)[j] for i, j in delta["moved"])
        assert fixed.diff(dynamic) == {"added": (), "removed": (), "moved": ()}
    with calm.open_project(tmp_path, read_only=True) as p:
        first, second = p.load("dynamic"), p.load("updated")
        assert [h["count"] for h in second.history()] == [3, 7]
        assert len(first.history()) == 1
        assert p.history(second) == ()
        (attempt,) = p.history("built", direction="upstream")
        origin = attempt["sources"]["candidate"]
        assert origin["selection_id"] == first.content_id
        assert (
            origin["selection_position"] == 1
            and origin["ordinal"] == selected.origin["ordinal"]
        )
        assert p.history(first, direction="downstream") == (attempt,)
        assert p.load("built").candidate.occurrence_id == original[1]
        assert first.content_id in {
            row["content_id"] for row in p.lineage("built", direction="upstream").nodes
        }
        with pytest.raises(ProjectPersistenceError, match="read-only"):
            second.refresh(name="forbidden")


def test_unchanged_refresh_reuses_snapshot_under_a_second_name(tmp_path, pair):
    with calm.open_project(tmp_path) as project:
        project.save(pair[0], name="search")
        query = project.candidates(occurrences=True).order_by("strain")
        watch = project.create_selection("watch", query, dynamic=True)
        alias = watch.refresh(name="watch-2")
        assert alias.name == "watch-2" and watch.name == "watch"
        assert project.summary()["selections"] == 1
        assert alias.content_id == watch.content_id

    with calm.open_project(tmp_path, read_only=True) as reader:
        before, after = reader.load("watch"), reader.load("watch-2")
        (snapshot,) = after.history()
        assert snapshot["names"] == ("watch", "watch-2")
        assert after.diff(before) == {"added": (), "removed": (), "moved": ()}


def test_repeated_positions_and_reorder(tmp_path, pair):
    with calm.open_project(tmp_path) as p:
        p.save(pair[1], name="source")
        rows = p.candidates(search="source").page()
        a = p.create_selection("a", [rows[i] for i in (3, 0, 2, 0)])
        b = p.create_selection("b", [rows[i] for i in (0, 0, 3, 2)])
        c = p.create_selection("c", [rows[i] for i in (2, 0)])
        assert b.diff(a) == dict(
            added=(), removed=(), moved=((1, 0), (3, 1), (0, 2), (2, 3))
        )
        assert c.diff(a) == dict(added=(), removed=(0, 3), moved=((2, 0),))
        assert a.diff(c)["added"] == (0, 3)
        assert a.count() == 4 and c.count() == 2
        left = a.page(limit=2)
        right = p.load("a").page(offset=2, limit=2)
        assert left.has_more and not right.has_more
        assert [row.ordinal for row in (*left, *right)] == [3, 0, 2, 0]
        assert [row.details["selection_position"] for row in (*left, *right)] == [
            0,
            1,
            2,
            3,
        ]
        for i, row in enumerate((*left, *right)):
            assert p.load(row).occurrence_id == pair[1][(3, 0, 2, 0)[i]].occurrence_id
        assert not a.page(offset=4)
        with pytest.raises(ValueError, match="limit"):
            a.page(limit=201)


def test_ambiguous_identity_and_stale_atomic_rollback(tmp_path, searches, monkeypatch):
    sid = searches["first"][3].scientific_id
    with calm.open_project(tmp_path) as p:
        p.save(searches["first"], name="first")
        view = p.candidates().where("scientific_id", "==", sid)
        dynamic = p.create_selection("single", view, dynamic=True)
        assert view.count() == 1
        p.save(searches["second"], name="second")
        p.save(searches["third"], name="third")
        with pytest.raises(ProjectPersistenceError, match="Stale"):
            p.create_selection("stale", view)
        group = view.refresh()
        (row,) = group.page()
        assert row.variants == 3
        for source in (group, [row]):
            with pytest.raises(ValueError, match="position 0.*expand"):
                p.create_selection("ambiguous", source)
        with pytest.raises(ValueError, match="expand"):
            dynamic.refresh(name="ambiguous-refresh")
        choices = group.expand(row).page()
        at17 = next(entry for entry in choices if entry.details["rank"] == 17)
        frozen = p.create_selection("chosen", [at17])
        assert frozen.page()[0].details["rank"] == 17
        assert (
            p.load(frozen.page()[0]).occurrence_id
            == searches["second"][17].occurrence_id
        )
        with pytest.raises(TypeError, match="inventory"):
            p.create_selection("invalid", [at17], dynamic=True)
        original = selections.write

        def concurrent_append(*args, **kwargs):
            with calm.open_project(tmp_path) as writer:
                writer.save(searches["first"].surface_a, name="addition")
            return original(*args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(selections, "write", concurrent_append)
            with pytest.raises(ProjectPersistenceError, match="Stale"):
                p.create_selection("interrupted", p.materials(), dynamic=True)
        assert p.summary()["selections"] == 2
        assert p.names() == ("addition", "chosen", "first", "second", "single", "third")


def test_result_selection_freezes_dataset_and_export(tmp_path, pair, monkeypatch):
    path = tmp_path / "results"
    potential = calm.Potential("ase", "EMT")
    with calm.open_project(path, potential=potential) as p:
        for i in (0, 1):
            p.save(
                calm.evaluate_energy(pair[1][i].build(), potential=potential),
                name=f"energy-{i}",
            )
        query = (
            p.results()
            .where("total_energy_eV", "is_present")
            .order_by("total_energy_eV", across_groups=True)
        )
        selected = p.create_selection("energies", query, dynamic=True)
        ids = [row.content_id for row in selected.page()]
        data = p.create_dataset(
            "data", selected, settings=calm.DatasetSettings("calm.raw_energy.v1")
        )
        assert data.selection_id == selected.content_id
        assert [row["source_content_id"] for row in data.to_rows()] == ids
        p.save(
            calm.evaluate_energy(pair[1][2].build(), potential=potential),
            name="energy-2",
        )
        updated = selected.refresh(name="more")
        assert updated.count() == 3
        later = p.create_dataset(
            "later", updated, settings=calm.DatasetSettings("calm.raw_energy.v1")
        )
        assert later.selection_id == updated.content_id and len(later.members) == 3
        with pytest.raises(TypeError):
            p.create_dataset(
                "wrong", selected, settings=calm.DatasetSettings("calm.interface.v1")
            )
        assert "wrong" not in p.names()
    with calm.open_project(path, read_only=True) as p:
        monkeypatch.setattr(
            discovery.Query, "select", lambda *a, **kw: pytest.fail("replayed query")
        )
        reopened = p.load("data")
        assert reopened.selection_id == selected.content_id
        assert [r["source_content_id"] for r in reopened.to_rows()] == ids
        assert reopened.content_id == data.content_id
        assert {
            edge["dependency_id"]
            for edge in p.lineage("data", direction="upstream").edges
            if edge["role"] == "selection"
        } == {selected.content_id}
        assert p.load("later").selection_id == updated.content_id
    reopened.export(tmp_path / "exported")
    manifest = json.loads((tmp_path / "exported" / "manifest.json").read_text())
    (node,) = [
        node
        for node in manifest["source_graph"]
        if node["kind"] == "selection_snapshot"
    ]
    assert node["content_id"] == manifest["selection_id"] == selected.content_id
    assert node["definition"]["dynamic"] is True
    (query_id,) = [
        cid for role, _, cid in node["dependencies"] if role == "source:query"
    ]
    (saved,) = [
        row for row in manifest["source_graph"] if row["content_id"] == query_id
    ]
    assert saved["kind"] == "query_definition"
    assert saved["definition"]["parameters"]["ordering"] == [["total_energy_eV", False]]
    assert saved["definition"]["parameters"]["predicates"] == [
        ["total_energy_eV", "is_present"]
    ]
    assert [cid for role, _, cid in node["dependencies"] if role == "member"] == ids


def test_full_query_across_storage_blocks_and_detached_load(
    tmp_path, searches, monkeypatch
):
    a = searches["first"]
    wide = calm.search_interfaces(
        a.surface_a,
        a.surface_b,
        max_principal_strain=0.15,
        max_supercell_index=20,
        max_atoms=1500,
        max_candidates=1000,
    )
    assert len(wide) == 429 and not wide[428].is_pareto
    with calm.open_project(tmp_path) as p:
        p.save(wide, name="wide")

        def forbidden(*args, **kwargs):
            pytest.fail("capture or inspection decoded a scientific population")

        query = p.candidates(search="wide").order_by("rank", descending=True).limit(301)
        with monkeypatch.context() as patch:
            patch.setattr(codecs, "decode_stored_record", forbidden)
            patch.setattr(compact, "restore", forbidden)
            frozen = p.create_selection("first-301", query)
            assert frozen.count() == 301
            assert frozen.page(offset=300)[0].ordinal == 128
            assert [r.ordinal for r in frozen.page(offset=198, limit=4)] == [
                230,
                229,
                228,
                227,
            ]
            view = p.candidates(search="wide")
            first = view.page(offset=428)[0]
            rows = view.page(offset=127, limit=2)
            p.create_selection("chosen", (first, rows[1], rows[0], rows[1]))
    path = tmp_path / "calm.sqlite"
    before = path.read_bytes()
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            """
from unittest.mock import patch
import sys,calm
from calm.project.storage import codecs,discovery
with (
    patch('calm.interface.search.find_prototypes',side_effect=AssertionError('matching')),
    patch('ase.calculators.calculator.Calculator.__init__',side_effect=AssertionError('calculator')),
    patch.object(codecs,'decode_candidate',wraps=codecs.decode_candidate) as decode,
    patch.object(codecs,'decode_search_result',side_effect=AssertionError('search')),
    patch.object(discovery.Query,'select',side_effect=AssertionError('reran query')),
):
    with calm.open_project(sys.argv[1],read_only=True) as reader:
        selection=reader.load("chosen")
        rows=selection.page(limit=2)
        assert [r.ordinal for r in rows]==[428,128]
        assert [r.ordinal for r in selection.page(limit=2,offset=2)]==[127,128]
        assert decode.call_count==0 and not rows[0].details['is_pareto']
        chosen=reader.load(rows[0])
    assert decode.call_count==1
    print(chosen.occurrence_id,chosen.build().scientific_id)
""",
            str(tmp_path),
        ],
        text=True,
        capture_output=True,
        check=True,
    )
    assert child.stdout.split() == [
        wide[428].occurrence_id,
        wide[428].build().scientific_id,
    ]
    assert path.read_bytes() == before


@pytest.mark.parametrize("damage", ("redirect", "missing", "payload", "query"))
def test_tampering_cannot_change_saved_membership(tmp_path, pair, damage):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="search")
        selection = p.create_selection("a", p.candidates(search="search"), dynamic=True)
        p.create_selection("b", p.candidates(search="search").limit(1))
    path = tmp_path / "calm.sqlite"
    with closing(sqlite3.connect(path)) as db:
        if damage == "redirect":
            db.execute(
                "UPDATE names SET content_id=(SELECT content_id FROM names WHERE name='b') WHERE name='a'"
            )
        if damage == "missing":
            db.execute(
                "DELETE FROM snapshot_edges WHERE owner_id=? AND role='member' AND ordinal=0",
                (selection.content_id,),
            )
        if damage == "payload":
            db.execute(
                "UPDATE snapshots SET payload=json_set(payload,'$.count',99) WHERE content_id=?",
                (selection.content_id,),
            )
        if damage == "query":
            db.execute(
                "UPDATE snapshots SET payload=json_set(payload,'$.version',2) WHERE kind='query_definition'"
            )
        db.commit()
    before = path.read_bytes()
    with calm.open_project(tmp_path) as p:
        with pytest.raises(ProjectPersistenceError, match="binding|fingerprint"):
            p.load("a").refresh(name="invalid")
        assert "invalid" not in p.names()
    assert path.read_bytes() == before


def test_empty_refresh_limited_query_and_project_isolation(tmp_path, pair):
    with (
        calm.open_project(tmp_path / "a") as p,
        calm.open_project(tmp_path / "b") as other,
    ):
        q = p.candidates(occurrences=True).order_by("strain").limit(3)
        empty = p.create_selection("empty", q, dynamic=True)
        assert empty.count() == 0 and not empty.page()
        p.save(pair[0], name="one")
        first = empty.refresh(name="one-v1")
        assert first.diff(empty)["added"] == (0, 1, 2)
        p.save(pair[1], name="two")
        last = first.refresh(name="one-v2")
        assert len(last.history()) == 3
        assert occurrence_ids(last) == occurrence_ids(q.refresh())
        delta = last.diff(first)
        assert delta["added"] and len(delta["added"]) == len(delta["removed"])
        with pytest.raises(ValueError, match="originating"):
            other.create_selection("foreign", q)
        with pytest.raises(ValueError, match="originating"):
            other.create_selection("foreign", last.page())
        with pytest.raises(ValueError, match="originating"):
            other.create_dataset(
                "foreign", last, settings=calm.DatasetSettings("calm.interface.v1")
            )
        with pytest.raises(TypeError, match="ordered"):
            p.create_selection("set", set())
        with pytest.raises(ValueError, match="family"):
            p.create_selection("mixed", (p.surfaces().page()[0], last.page()[0]))
        assert other.names() == ()


@pytest.mark.parametrize("field", ["strain", "rank"])
def test_corrupt_index_cannot_displace_limited_member(tmp_path, pair, field):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="a")
        winning = p.candidates(search="a").order_by(field).page(limit=1)[0].content_id
    with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db:
        db.execute(
            f"UPDATE candidate_occurrences SET {field}=99 WHERE content_id=?",
            (winning,),
        )
        db.commit()
    with calm.open_project(tmp_path) as p:
        with pytest.raises(ProjectPersistenceError, match="selection inputs"):
            p.create_selection("top", p.candidates(search="a").order_by(field).limit(1))
        assert p.names() == ("a",) and p.summary()["selections"] == 0


def test_ordered_dataset_policies_and_exact_input_attestation(tmp_path, pair):
    from calm.project import snapshot_dataset
    from calm.project.storage.store import _normalize

    with calm.open_project(tmp_path) as p:
        for i in (0, 1):
            p.save(pair[0][i].build(), name=str(i))
        first, second = p.structures().page()
        selection = p.create_selection("interfaces", [second, first, second])
        settings = calm.DatasetSettings("calm.interface.v1", duplicate_policy="skip")
        data = p.create_dataset("samples", selection, settings=settings)
        assert data.declared_count == 3 and data.validate().n_duplicates == 1
        assert [r["source_content_id"] for r in data.to_rows()] == [
            second.content_id,
            first.content_id,
        ]
        assert data.selection_id == selection.content_id
        wrong = snapshot_dataset.declaration(
            "swapped",
            settings,
            (first.content_id, second.content_id, second.content_id),
            selection_id=selection.content_id,
        )
        graph = p._store.read_content(selection.content_id)["graph"]
        payload, edges, root = _normalize(wrong)
        graph[root] = dict(
            kind=wrong.kind,
            content_id=root,
            codec_version=wrong.codec_version,
            scientific_id=None,
            payload=payload,
            dependencies=edges,
        )
        with pytest.raises(ValueError, match="selection membership"):
            codecs.decode_stored_record(dict(graph=graph, content_id=root))
        assert "swapped" not in p.names()
    with calm.open_project(tmp_path, read_only=True) as p:
        assert p.load("samples").to_rows() == data.to_rows()
