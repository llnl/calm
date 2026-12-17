"""Confirmed cleanup on disposable projects with overlapping scientific provenance."""

from contextlib import closing
from dataclasses import replace
import sqlite3
import subprocess
import sys

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.exceptions import ProjectPersistenceError
from calm.project.snapshot_project import _campaign_lock
from calm.project.storage import cleanup
from calm.project.storage.store import SnapshotNameConflictError
from tests.unit.project import test_discovery_p04

pair = test_discovery_p04.pair


def test_read_only_preview_reclamation_exact_survivors_and_retired_names(
    tmp_path, pair
):
    short, full = pair
    db = tmp_path / "calm.sqlite"
    with calm.open_project(tmp_path) as project:
        project.save(short, name="scratch")
        project.save(full, name="keep")
        keep = project.create_selection(
            "chosen", project.candidates(search="keep").limit(2)
        )
        with project._record():
            project.save(project.load(keep.page()[1]).build(), name="built")
        data = project.create_dataset(
            "samples",
            [project.load("built")],
            settings=calm.DatasetSettings("calm.interface.v1"),
        )
        expected = data.to_rows()
        upstream = project.lineage("samples", direction="upstream").to_rows()
        history = project.history()

    before = db.read_bytes()
    with calm.open_project(tmp_path, read_only=True) as reader:
        plan = reader.preview_cleanup(names=["scratch"])
        assert not plan.blocked and plan.protected
        assert 0 < plan.estimated_reclaimable_bytes < plan.database_bytes
        assert {r.category: r.count for r in plan.affected}["interface_candidate"] == 3
        assert "block.surfaces" not in [r.category for r in plan.affected]
        assert any(r.category == "block.recipe" for r in plan.space)
        with pytest.raises(ProjectPersistenceError, match="read-only"):
            reader.apply_cleanup(plan)
    assert before == db.read_bytes()
    assert list(tmp_path.iterdir()) == [db]
    with calm.open_project(tmp_path) as project:
        user_file = tmp_path / "POSCAR"
        user_file.write_text("keep this")
        result = project.apply_cleanup(plan)
        assert user_file.read_text() == "keep this"
        assert result.before_bytes == len(before)
        assert result.after_bytes == db.stat().st_size
        assert result.reclaimed_bytes == len(before) - db.stat().st_size > 0
        assert result.compaction_error is None
        assert project.names() == ("built", "chosen", "keep", "samples")
        assert project.summary()["names"] == 4
        assert project.summary()["candidate_occurrences"] == 4
        assert project.load("samples").to_rows() == expected
        assert project.history() == history
        assert project.lineage("samples", direction="upstream").to_rows() == upstream
        with pytest.raises(KeyError):
            project.load("scratch")
        with pytest.raises(SnapshotNameConflictError, match="retired"):
            project.save(short, name="scratch")
        with pytest.raises(ProjectPersistenceError, match="Stale"):
            project.apply_cleanup(plan)
        assert project.summary()["candidate_occurrences"] == 4

    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import calm,sys
with calm.open_project(sys.argv[1], read_only=True) as p:
    assert p.load('chosen').count()==2
    assert len(p.load('keep'))==4
    candidate=p.load(p.candidates(search='keep').page()[3])
    assert p.history('built')[0]['sources']['candidate']['selection_position']==1
assert candidate.build().candidate.occurrence_id==sys.argv[2]
""",
            str(tmp_path),
            full[3].occurrence_id,
        ],
        check=True,
    )


def test_preview_is_bound_to_exact_batch_and_database(tmp_path, pair):
    with (
        calm.open_project(tmp_path / "a") as p,
        calm.open_project(tmp_path / "b") as other,
    ):
        for project in (p, other):
            project.save(pair[0], name="a")
            project.save(pair[0], name="b")
        with pytest.raises(TypeError):
            p.preview_cleanup(names="a")
        with pytest.raises(KeyError):
            p.preview_cleanup(names=["missing"])
        plan = p.preview_cleanup(names=["a"])
        assert plan.blocked == ("a",) and plan.estimated_reclaimable_bytes == 0
        with pytest.raises(ProjectPersistenceError, match="Protected"):
            p.apply_cleanup(plan)
        with pytest.raises(TypeError):
            p.apply_cleanup(["a"])
        with pytest.raises(ValueError, match="originating"):
            other.apply_cleanup(plan)
        with pytest.raises(ProjectPersistenceError, match="Stale"):
            p.apply_cleanup(replace(plan, names=("a", "b")))
        assert p.names() == ("a", "b")
        p.apply_cleanup(p.preview_cleanup(names=["a", "b", "a"]))
        assert p.names() == () and not p.candidates().count()
        with p._store._reader() as conn:
            for table in (
                "snapshot_edges",
                "snapshot_blocks",
                "candidate_occurrences",
                "search_bindings",
            ):
                assert not conn.exec_driver_sql(f"SELECT 1 FROM {table}").first()


def test_stale_preview_after_new_consumer_and_atomic_protection(tmp_path, pair):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="one")
        p.save(pair[1], name="two")
        plan = p.preview_cleanup(names=["one", "two"])
        assert not plan.blocked
        with calm.open_project(tmp_path) as writer:
            writer.save(pair[0][1].build(), name="unobserved-build")
        with pytest.raises(ProjectPersistenceError, match="Stale"):
            p.apply_cleanup(plan)
        # The explicit build only stores its candidate. Its original search
        # is a derived lineage link, outside the direct dependency edges.
        current = p.preview_cleanup(names=plan.names)
        assert current.blocked == ("one",)
        assert any(r.reference == "unobserved-build" for r in current.protected)
        with pytest.raises(ProjectPersistenceError, match="Protected"):
            p.apply_cleanup(current)
        assert p.names() == ("one", "two", "unobserved-build")
        assert (
            p.load("unobserved-build").candidate.occurrence_id
            == pair[0][1].occurrence_id
        )


def test_stale_inventory_after_interior_deletion(tmp_path, pair):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="earlier")
        p.save(pair[1], name="later")
        view = p.candidates(occurrences=True)
        assert view.count() == 7
        chosen = p.candidates(search="later").page()[0]
        p.apply_cleanup(p.preview_cleanup(names=["earlier"]))
        with pytest.raises(ProjectPersistenceError, match="Stale"):
            view.page()
        with pytest.raises(ProjectPersistenceError, match="Stale"):
            p.create_selection("stale", view)
        assert view.refresh().count() == 4
        assert p.load(chosen).occurrence_id == pair[1][0].occurrence_id


def test_recording_cannot_republish_retired_source(tmp_path, pair):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0].surface_a.material, name="input")
        source = p.load("input")
        p.apply_cleanup(p.preview_cleanup(names=["input"]))
        with pytest.raises(ProjectPersistenceError, match="retired"), p._record():
            calm.generate_surfaces(source, miller=(1, 0, 0), layers=2)
        assert p.history() == () and p.materials().count() == 0


def test_selection_query_attempt_and_dataset_dependencies(tmp_path, pair):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="one")
        query = p.candidates(search="one")
        p.save(query, name="query")
        selection = p.create_selection("pick", query, dynamic=True)
        with p._record():
            p.save(p.load(selection.page()[0]).build(), name="built")
        p.create_dataset(
            "data",
            [p.load("built")],
            settings=calm.DatasetSettings("calm.interface.v1"),
        )
        plan = p.preview_cleanup(names=["one", "query", "pick", "built"])
        assert set(plan.blocked) == set(plan.names)
        assert {"operation_attempt", "dataset_declaration"} <= {
            r.kind for r in plan.protected
        }
        assert p.preview_cleanup(names=["one"]).blocked == ("one",)
        assert p.preview_cleanup(names=["query"]).blocked == ("query",)
        assert p.preview_cleanup(names=["pick"]).blocked == ("pick",)
        p.apply_cleanup(p.preview_cleanup(names=["data"]))
        assert p.load("pick").count() == 3 and len(p.history()) == 1


def test_campaign_lock_and_checkpoint_diagnostic_inputs(tmp_path, pair):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="source")
        p.save(pair[1], name="extra")
        plan = p.preview_cleanup(names=["source"])
        with (
            _campaign_lock(tmp_path / ".campaign.lock"),
            pytest.raises(ProjectPersistenceError, match="lock"),
        ):
            p.apply_cleanup(plan)
        assert p.load("source")
        cid = p.lineage("source").root_content_id
        extra = p.lineage("extra").root_content_id
        p._store.write_campaign_run(
            run_id="run", campaign_id=cid, attempt=1, started_at="now", status="running"
        )
        p._store.write_campaign_checkpoint(
            run_id="run",
            case_ordinal=0,
            stage="dataset",
            item_ordinal=0,
            status="completed",
            diagnostics={"input_content_ids": [cid, extra]},
            input_content_id=cid,
        )
        with pytest.raises(ProjectPersistenceError, match="Stale"):
            p.apply_cleanup(plan)
        assert p.preview_cleanup(names=["source"]).blocked == ("source",)
        extra_plan = p.preview_cleanup(names=["extra"])
        assert extra_plan.blocked == ("extra",) and any(
            r.kind == "checkpoint" for r in extra_plan.protected
        )


def test_verification_failure_rolls_back_all_rows(tmp_path, pair, monkeypatch):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="one")
        p.save(pair[1], name="two")
        plan = p.preview_cleanup(names=["one"])
        original = cleanup._fingerprint

        def damaged(conn, *, survivors):
            if (
                survivors
                and conn.exec_driver_sql(
                    "SELECT count(*) FROM candidate_occurrences"
                ).scalar_one()
                == 4
            ):
                return b"changed"
            return original(conn, survivors=survivors)

        with monkeypatch.context() as patch:
            patch.setattr(cleanup, "_fingerprint", damaged)
            with pytest.raises(ProjectPersistenceError, match="surviving"):
                p.apply_cleanup(plan)
        assert p.names() == ("one", "two") and len(p.load("one")) == 3
        assert p.preview_cleanup(names=["one"]) == plan
        p.apply_cleanup(plan)
        assert p.names() == ("two",)


def test_corruption_with_unchanged_row_counts_blocks_cleanup(tmp_path, pair):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="one")
        p.save(pair[1], name="two")
        plan = p.preview_cleanup(names=["one"])
        with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db:
            db.execute("UPDATE candidate_occurrences SET strain=99")
            db.commit()
        with pytest.raises(ProjectPersistenceError, match="Stale"):
            p.apply_cleanup(plan)
        with pytest.raises(ProjectPersistenceError, match="projection"):
            p.preview_cleanup(names=["one"])
        assert p.names() == ("one", "two")


def test_post_commit_failures_report_retired_names_and_can_retry(
    tmp_path, pair, monkeypatch
):
    with calm.open_project(tmp_path) as p:
        p.save(pair[1], name="one")
        plan = p.preview_cleanup(names=["one"])

        def fail(*args):
            raise OSError("injected")

        def failed_vacuum(*args):
            patch.setattr(cleanup, "_sizes", fail)
            fail()

        with monkeypatch.context() as patch:
            patch.setattr(cleanup, "_compact", failed_vacuum)
            result = p.apply_cleanup(plan)
        assert "committed" in result.compaction_error
        assert (
            result.names == ("one",)
            and result.after_bytes is None
            and result.reclaimed_bytes is None
        )
        assert p.names() == ()
        free = p.preview_cleanup()
        assert free.free_bytes > 0
        result = p.apply_cleanup(free)
        assert result.reclaimed_bytes >= free.free_bytes
        assert p.preview_cleanup().free_bytes == 0


def test_campaign_report_survives_shared_input_cleanup(tmp_path, pair):
    from calm.interface.settings import SearchSettings

    a, b = pair[0].surface_a, pair[0].surface_b
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="discard")
        campaign = p.create_campaign(
            name="study",
            cases=(calm.CampaignCase("pair", a, b),),
            settings=calm.CampaignSettings(
                stages=("search",),
                search_settings=SearchSettings(
                    max_supercell_index=2,
                    max_candidates=1,
                    max_principal_strain=0.1,
                    surface_symmetry_mode="identity_only",
                ),
            ),
        )
        result = campaign.run()
        assert result.status == "completed"
        saved_search = result.cases[0].stages[0].results[0]
        p.save(saved_search, name="checkpoint-search")
        history = p.history()
        assert p.preview_cleanup(names=["study"]).blocked == ("study",)
        preview = p.preview_cleanup(names=["checkpoint-search"])
        assert preview.blocked == ("checkpoint-search",)
        assert any(row.category == "checkpoint" for row in preview.space)
        p.apply_cleanup(p.preview_cleanup(names=["discard"]))
    with calm.open_project(tmp_path, read_only=True) as reader:
        assert reader.history() == history
        (report,) = reader.load("study").reports()
        assert (
            report.cases[0].stages[0].results[0][0].occurrence_id
            == saved_search[0].occurrence_id
        )
