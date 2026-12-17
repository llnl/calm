"""Named inventories preserve a definition and its scope without freezing matches."""

from contextlib import closing
import sqlite3
import subprocess
import sys

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.exceptions import ProjectPersistenceError
from calm.project.storage import codecs, compact, discovery
from calm.project.storage.store import SnapshotNameConflictError, StoredSnapshot
from tests.unit.project import test_discovery_p04

pair = test_discovery_p04.pair


def test_definition_is_live_and_names_are_immutable(tmp_path, pair):
    short, full = pair
    with calm.open_project(tmp_path) as p:
        original = (
            p.candidates()
            .where("strain", "between", (0, 10), unit="%")
            .where(("or", ("buildable", "==", True), ("name", "is_present")))
            .aggregate("rank", "min")
            .where("rank", "<", 4)
            .group_by("buildable")
            .order_by("rank", descending=True)
            .limit(4)
        )
        p.save(original, name="best")
        assert p.load("best").count() == 0
        p.save(short, name="first")
        view = p.load("best")
        frozen = view.page()
        assert [row.details["min_rank"] for row in frozen] == [2, 1, 0]
        p.save(view, name="best")
        assert view.count() == 3
        with pytest.raises(SnapshotNameConflictError, match="new name"):
            p.save(view.limit(2), name="best")
        with pytest.raises(SnapshotNameConflictError):
            p.save(view, name="first")
        assert view.count() == 3 and p.summary()["queries"] == 1
        p.save(view, name="alias")
        p.save(full, name="second")
        with pytest.raises(ProjectPersistenceError, match="Stale"):
            view.page()
        refreshed = view.refresh()
        assert refreshed.count() == 4
        assert len(frozen) == 3 and frozen[0].variants == 1
        assert p.load(frozen[0]).occurrence_id == short[2].occurrence_id
        assert p.history("best") == ()
        assert p.summary()["queries"] == 1 and p.summary()["names"] == 4
        assert p.names() == ("alias", "best", "first", "second")
        expected = refreshed.page().to_rows()
    with calm.open_project(tmp_path, read_only=True) as p:
        query = p.load("alias")
        assert query.page().to_rows() == p.load("best").page().to_rows() == expected
        shared = query.page()[1]
        assert shared.variants == 2
        assert {r.search for r in query.expand(shared).page()} == {"first", "second"}
        with pytest.raises(ProjectPersistenceError, match="read.only"):
            p.save(query, name="rejected")
    with pytest.raises(ProjectPersistenceError, match="closed"):
        query.count()


def test_scoped_query_reopens_without_decoding_a_search(tmp_path, pair, monkeypatch):
    _, full = pair
    with calm.open_project(tmp_path) as p:
        p.save(full, name="source")
        view = p.candidates(search="source").where("rank", ">=", 1).order_by("score")

        def no_evaluation(*args, **kwargs):
            pytest.fail("saving or reopening evaluated a population")

        with monkeypatch.context() as patch:
            patch.setattr(discovery.Query, "select", no_evaluation)
            patch.setattr(compact, "restore", no_evaluation)
            patch.setattr(codecs, "decode_stored_record", no_evaluation)
            with p._record():
                p.save(view, name="shortlist")
                p.save(p.load("shortlist"), name="shortlist")
            assert p.history() == ()
        graph = p.lineage("shortlist", direction="upstream")
        assert [
            edge["dependency_id"]
            for edge in graph.edges
            if edge["owner_id"] == graph.root_content_id
        ] == [p.lineage("source").root_content_id]
        assert p.lineage(view).root_content_id == graph.root_content_id
        assert p.summary()["candidate_occurrences"] == len(full)
    path = tmp_path / "calm.sqlite"
    before = path.read_bytes()
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            """
from unittest.mock import patch
import sys, calm
from calm.project.storage import codecs, compact
with (
    patch('calm.interface.search.find_prototypes',side_effect=AssertionError('matching')),
    patch('ase.calculators.calculator.Calculator.__init__',side_effect=AssertionError('calculator')),
    patch.object(codecs,'decode_candidate',wraps=codecs.decode_candidate) as decode,
    patch.object(codecs,'decode_search_result',side_effect=AssertionError('search')),
):
    with calm.open_project(sys.argv[1],read_only=True) as p:
        with patch.object(compact,'restore',side_effect=AssertionError('population')):
            view=p.load("shortlist")
            assert view.count()==3
            row=view.page(limit=1)[0]
            assert decode.call_count==0
        candidate=p.load(row)
    assert decode.call_count==1
    print(candidate.occurrence_id,candidate.build().scientific_id)
""",
            str(tmp_path),
        ],
        text=True,
        capture_output=True,
        check=True,
    )
    chosen = min(full[1:], key=lambda c: c.score)
    assert child.stdout.split() == [chosen.occurrence_id, chosen.build().scientific_id]
    assert path.read_bytes() == before


def test_exact_parent_related_filter_and_unnamed_scope(tmp_path, pair):
    short, full = pair
    with calm.open_project(tmp_path) as p:
        p.save(short, name="a")
        p.save(short, name="alias")
        p.save(full, name="b")
        (material,) = p.materials().where("formula", "==", "Cu").page()
        p.save(p.surfaces(material=material, miller=(1, 0, 0)), name="faces")
        (source,) = p.searches().where("name", "==", "a").page()
        p.save(
            p.candidates(search=source).where("is_pareto", "==", False),
            name="outside front",
        )
        p.save(p.candidates().where("upstream_of", "==", "b"), name="related")
        p.save(p.searches().where("name", "==", "later"), name="waiting")
        assert p.load("waiting").count() == 0
        p.save(full, name="later")
        parents = p.candidates().aggregate("rank", "min").where("rank", "<", 1)
        p.save(parents.expand(parents.page()[0]), name="contributors")
    with calm.open_project(tmp_path, read_only=True) as p:
        assert p.load("waiting").count() == 1
        assert p.load("faces").page()[0].details["formula"] == "Cu"
        assert p.load("outside front").count() == sum(not c.is_pareto for c in short)
        assert p.load("related").count() == len(full)
        contributors = p.load("contributors")
        assert {p.load(entry).occurrence_id for entry in contributors.page()} == {
            short[0].occurrence_id,
            full[0].occurrence_id,
        }


def test_missing_and_cross_project_scope_leave_no_names(tmp_path, pair):
    with calm.open_project(tmp_path / "a") as a, calm.open_project(tmp_path / "b") as b:
        for project in (a, b):
            project.save(pair[0], name="source")
        with pytest.raises(ValueError, match="originating"):
            b.save(a.candidates(search="source"), name="foreign")
        with pytest.raises(KeyError):
            b.save(b.candidates(search="missing"), name="absent")
        with pytest.raises(TypeError, match="campaign_declaration"):
            b.save(b.materials(study="source"), name="study")
        with pytest.raises(TypeError):
            b.save(b.candidates().page(), name="page")
        with pytest.raises(ValueError, match="name"):
            b.save(b.materials(), name=" ")
        assert b.names() == ("source",) and b.summary()["queries"] == 0


@pytest.mark.parametrize(
    "damage",
    ["version", "field", "scope", "predicates", "groups", "fingerprint", "edges"],
)
def test_invalid_definition_fails_before_evaluation(
    tmp_path, damage, pair, monkeypatch
):
    with calm.open_project(tmp_path) as p:
        if damage in ("edges", "fingerprint"):
            p.save(pair[0], name="source")
            p.save(p.candidates(search="source"), name="bad")
        else:
            definition = p.candidates()._query.definition()
            if damage == "version":
                definition["version"] = 2
            elif damage == "predicates":
                definition["parameters"]["predicates"] = ""
            elif damage == "groups":
                definition["parameters"]["groups"] = ["buildable", "buildable"]
            elif damage == "field":
                definition["parameters"]["ordering"] = [
                    ["strain; DROP TABLE names", False]
                ]
            else:
                definition["parameters"]["parent_name"] = "absent"
            p._store.write_snapshot(
                StoredSnapshot(discovery.QUERY_KIND, definition), name="bad"
            )
    path = tmp_path / "calm.sqlite"
    if damage in ("edges", "fingerprint"):
        with closing(sqlite3.connect(path)) as db:
            if damage == "edges":
                db.execute(
                    "DELETE FROM snapshot_edges WHERE owner_id=(SELECT content_id FROM names WHERE name='bad')"
                )
            else:
                db.execute(
                    "UPDATE snapshots SET payload=json_set(payload,'$.parameters.maximum',3) WHERE kind=?",
                    (discovery.QUERY_KIND,),
                )
            db.commit()
    before = path.read_bytes()
    monkeypatch.setattr(
        discovery.Query,
        "select",
        lambda *args, **kwargs: pytest.fail("evaluated malformed query"),
    )
    with calm.open_project(tmp_path, read_only=True) as p:
        with pytest.raises(ProjectPersistenceError, match="query|fingerprint"):
            p.load("bad")
    assert path.read_bytes() == before


def test_redirected_name_and_missing_edges_are_rejected(tmp_path, pair):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="source")
        p.save(p.candidates().limit(1), name="one")
        p.save(p.candidates().limit(2), name="two")
        p.save(p.candidates(search="source"), name="scoped")
    path = tmp_path / "calm.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            "UPDATE names SET content_id=(SELECT content_id FROM names WHERE name='two') WHERE name='one'"
        )
        db.execute(
            "DELETE FROM snapshot_edges WHERE owner_id=(SELECT content_id FROM names WHERE name='scoped')"
        )
        db.commit()
    before = path.read_bytes()
    with calm.open_project(tmp_path, read_only=True) as p:
        with pytest.raises(ProjectPersistenceError, match="query binding"):
            p.load("one")
        assert p.load("two").count() == 2
    with calm.open_project(tmp_path) as p:
        with pytest.raises(ProjectPersistenceError, match="edges"):
            p.save(p.candidates(search="source"), name="scoped")
        with pytest.raises(ProjectPersistenceError, match="fingerprint"):
            p.load("scoped")
    assert path.read_bytes() == before


def test_reopened_study_query_finds_committed_energies(tmp_path, pair, monkeypatch):
    from ase.calculators.emt import EMT

    inputs = tuple(c.build() for c in pair[0])
    with calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as p:
        campaign = p.create_campaign(
            name="Cu-Ni",
            cases=(
                calm.CampaignCase(
                    "case",
                    inputs[0].surface_a,
                    inputs[0].surface_b,
                    initial_interfaces=inputs,
                ),
            ),
            settings=calm.CampaignSettings(("energy",), potential=p.potential),
        )
        query = (
            p.results(study="Cu-Ni")
            .where(
                (
                    "producer",
                    (
                        "and",
                        ("operation", "==", "campaign.energy"),
                        ("status", "==", "completed"),
                    ),
                )
            )
            .where("total_energy_eV", "between", (-1000, 1000), unit="eV")
            .order_by("total_energy_eV", across_groups=True)
        )
        p.save(query, name="totals")
        assert p.load("totals").count() == 0
        report = campaign.run()
        assert report.status == "completed"
        expected = sorted(
            row.total_energy_eV for row in report.cases[0].stages[-1].results
        )
    monkeypatch.setattr(
        EMT, "__init__", lambda *args, **kwargs: pytest.fail("recreated calculator")
    )
    with calm.open_project(tmp_path, read_only=True) as p:
        rows = p.load("totals").page().to_rows()
        assert len(rows) == len(inputs)
        assert [row["total_energy_eV"] for row in rows] == expected
        assert all(row["unit"] == "eV" for row in rows)
        assert p.history("totals") == ()
