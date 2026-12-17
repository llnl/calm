"""The release build must never silently reinterpret experimental v3 evidence."""

from contextlib import closing
import sqlite3

import pytest

import calm
from calm import types

pytest.importorskip("sqlalchemy")


def test_retained_workflow_has_no_orchestration_entry_points():
    for name in (
        "Campaign",
        "CampaignCase",
        "CampaignSettings",
        "CampaignBuildSelection",
        "CampaignComparison",
        "CampaignComparisonGroup",
        "CampaignReport",
        "CampaignStageOutcome",
        "CampaignCaseResult",
        "CampaignIdentityConflictError",
        "Dataset",
        "DatasetFeature",
        "DatasetSettings",
        "DatasetTarget",
        "DatasetSplitSettings",
        "DatasetIdentityConflictError",
        "DatasetValidationIssue",
        "LearningSample",
        "ValidationReport",
        "prepare_batch",
        "run_job",
        "batch_status",
        "restart_batch",
    ):
        for namespace in (calm, calm.api, types):
            assert name not in dir(namespace)
            assert not hasattr(namespace, name)
    for method in (
        "campaigns",
        "create_campaign",
        "datasets",
        "create_dataset",
        "collect_batch",
    ):
        assert not hasattr(calm.Project, method)
    for method in (
        "save",
        "load",
        "history",
        "lineage",
        "calculate",
        "create_selection",
    ):
        assert callable(getattr(calm.Project, method))
    assert callable(calm.Surface.diagnose_molecular_cut)


@pytest.mark.parametrize(
    "kind,payload",
    [
        ("campaign_declaration", "{}"),
        ("dataset_declaration", "{}"),
        ("learning_sample", "{}"),
        ("query_definition", '{"parameters":{"family":"campaigns"}}'),
        ("selection_snapshot", '{"family":"datasets"}'),
    ],
)
def test_foreign_writer_and_reopen_reject_before_mutation(tmp_path, kind, payload):
    database = tmp_path / "calm.sqlite"
    material = calm.Material.from_ase(calm.tutorial_structure("cu"))
    with calm.open_project(tmp_path) as p:
        p.save(material, name="Cu")
        plan = p.preview_cleanup(names=["Cu"])
        assert p.names() == ("Cu",)
        with closing(sqlite3.connect(database)) as other:
            other.execute(
                "INSERT INTO snapshots(content_id,kind,codec_version,payload) VALUES(?,?,1,?)",
                ("snapshot:v1:" + "a" * 64, kind, payload),
            )
            other.commit()
        before = database.read_bytes()
        for operation in (
            p.names,
            p.summary,
            lambda: p.save(material, name="alias"),
            lambda: p.apply_cleanup(plan),
        ):
            with pytest.raises(
                calm.ProjectPersistenceError, match="Unsupported campaign or dataset"
            ):
                operation()
    for mode in (False, True):
        with pytest.raises(
            calm.ProjectPersistenceError, match="Unsupported campaign or dataset"
        ):
            calm.open_project(tmp_path, read_only=mode)
    assert list(tmp_path.iterdir()) == [database]
    assert database.read_bytes() == before


def test_read_only_experimental_project_cannot_create_wal_sidecars(tmp_path):
    with calm.open_project(tmp_path):
        pass
    db = tmp_path / "calm.sqlite"
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        conn.execute(
            "INSERT INTO snapshots(content_id,kind,codec_version,payload) VALUES(?,?,1,'{}')",
            ("snapshot:v1:" + "b" * 64, "dataset_declaration"),
        )
        conn.commit()
    before = db.read_bytes()
    assert list(tmp_path.iterdir()) == [db]
    for read_only in (True, False):
        with pytest.raises(calm.ProjectPersistenceError, match="Unsupported campaign"):
            calm.open_project(tmp_path, read_only=read_only)
        assert list(tmp_path.iterdir()) == [db]
        assert db.read_bytes() == before


def test_reopen_preserves_v3_lock_and_rejects_unrelated_files(tmp_path):
    with calm.open_project(tmp_path) as project:
        project.save(calm.Material.from_ase(calm.tutorial_structure("cu")), name="Cu")
    lock = tmp_path / ".campaign.lock"
    lock.write_bytes(b"existing")
    with calm.open_project(tmp_path) as project:
        assert project.names() == ("Cu",)
    unrelated = tmp_path / "unrelated.txt"
    unrelated.write_text("do not accept")
    with pytest.raises(calm.ProjectPersistenceError, match="directory"):
        calm.open_project(tmp_path)
    assert lock.read_bytes() == b"existing"
    assert unrelated.read_text() == "do not accept"
