"""Synthetic envelope checks for the M06A snapshot storage foundation."""

from __future__ import annotations

import sqlite3

import pytest

pytest.importorskip("sqlalchemy")

from calm.project.storage import open_snapshot_store
from calm.project.storage import store as storage
from calm.project.storage.store import SCHEMA_ID, SnapshotSchemaError, StoredSnapshot
from calm.exceptions import ProjectPersistenceError


def _snapshot(value: str, dependencies=()) -> StoredSnapshot:
    return StoredSnapshot("synthetic", {"value": value}, dependencies=tuple(dependencies))


def test_graph_normalizes_once_per_input_and_reuses_shared_dependencies(tmp_path, monkeypatch):
    normalize = storage._normalize
    child = _snapshot("child")
    child_id = normalize(child)[2]
    root = _snapshot("root", (("input", 1, child_id), ("input", 0, child_id)))
    root_id = normalize(root)[2]
    unused = _snapshot("unused")
    unused_id = normalize(unused)[2]
    calls = []

    def counted(snapshot):
        payload, dependencies, content_id = normalize(snapshot)
        calls.append(content_id)
        return payload, dependencies, content_id

    with open_snapshot_store(tmp_path / "calm.sqlite") as store:
        monkeypatch.setattr(storage, "_normalize", counted)
        for name in ("first", "copy"):
            calls.clear()
            assert store.write_snapshot_graph(
                (root, unused, child), root_content_id=root_id, name=name
            ) == root_id
            assert sorted(calls) == sorted((root_id, unused_id, child_id))
        assert not store.contains_snapshot(unused_id)
        assert store.names() == ("copy", "first")
        assert store.read_snapshot("copy")["dependencies"] == (
            ("input", 0, child_id), ("input", 1, child_id)
        )


def test_graph_writes_the_payload_that_was_fingerprinted(tmp_path, monkeypatch):
    child = _snapshot("child")
    child_id = storage._normalize(child)[2]
    values = [1, 2]
    root = StoredSnapshot("root", {"values": values}, dependencies=(("input", 0, child_id),))
    root_id = storage._normalize(root)[2]
    write_row = storage.SnapshotStore._write_snapshot_row

    def mutate_after_validation(connection, tables, content_id, snapshot, payload):
        if content_id == child_id:
            values.append(3)
        write_row(connection, tables, content_id, snapshot, payload)

    with open_snapshot_store(tmp_path / "calm.sqlite") as store:
        monkeypatch.setattr(store, "_write_snapshot_row", mutate_after_validation)
        store.write_snapshot_graph((root, child), root_content_id=root_id, name="saved")
        assert values == [1, 2, 3]
        assert store.read_snapshot("saved")["payload"] == {"values": [1, 2]}
        with pytest.raises(ValueError, match="Root content ID is missing"):
            store.write_snapshot_graph((root, child), root_content_id=root_id, name="stale")
        assert store.names() == ("saved",)


def test_schema_initialization_reopen_dedup_and_ordered_edges(tmp_path):
    path = tmp_path / "study" / "calm.sqlite"
    store = open_snapshot_store(path)
    assert set(store.tables) == {
        "schema_info", "snapshots", "snapshot_edges", "names",
        "campaign_runs", "campaign_checkpoints",
        "snapshot_blocks", "candidate_occurrences", "search_bindings",
    }
    child0 = store.write_snapshot(_snapshot("child0"))
    child1 = store.write_snapshot(_snapshot("child1"))
    root = _snapshot("root", (("input", 1, child1), ("input", 0, child0)))
    root_id = store.write_snapshot(root, name="root")
    assert root_id == store.write_snapshot(root, name="root")
    # Reusing content under another name does not create a second snapshot.
    assert root_id == store.write_snapshot(root, name="root-copy")
    assert store.names() == ("root", "root-copy")
    assert store.read_snapshot("root")["dependencies"] == (
        ("input", 0, child0), ("input", 1, child1)
    )
    assert len(store.read_snapshot(root_id)["dependencies"]) == 2
    store.close()
    reopened = open_snapshot_store(path)
    assert reopened.read_snapshot(root_id)["payload"] == {"value": "root"}
    reopened.close()
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT schema_id FROM schema_info").fetchone()[0] == SCHEMA_ID
        assert connection.execute("SELECT count(*) FROM snapshots").fetchone()[0] == 3
        connection.execute("PRAGMA foreign_keys=ON")
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO snapshot_edges(owner_id, dependency_id, role, ordinal) "
                "VALUES ('missing', 'missing', 'role', 0)"
            )


def test_name_conflict_and_failed_write_roll_back_snapshots(tmp_path):
    store = open_snapshot_store(tmp_path / "calm.sqlite")
    content_id = store.write_snapshot(_snapshot("first"), name="stable")
    with pytest.raises(ProjectPersistenceError, match="already bound"):
        store.write_snapshot(_snapshot("second"), name="stable")
    with pytest.raises(UnicodeEncodeError):
        store.write_snapshot(_snapshot("bad-name"), name="bad\ud800")
    missing_dependency = "snapshot:v1:" + "0" * 64
    with pytest.raises(ProjectPersistenceError, match="Missing dependency"):
        store.write_snapshot(_snapshot("will-rollback", (("source", 0, missing_dependency),)), name="not-written")
    assert store.names() == ("stable",)
    store.close()
    with pytest.raises(ProjectPersistenceError, match="closed"):
        store.names()
    with sqlite3.connect(tmp_path / "calm.sqlite") as connection:
        assert connection.execute("SELECT count(*) FROM snapshots").fetchone()[0] == 1
        assert connection.execute("SELECT content_id FROM names WHERE name='stable'").fetchone()[0] == content_id


def test_foreign_keys_enabled_and_incompatible_or_legacy_db_unchanged(tmp_path):
    path = tmp_path / "calm.sqlite"
    store = open_snapshot_store(path)
    with store._engine.begin() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        with pytest.raises(Exception):
            connection.exec_driver_sql(
                "INSERT INTO snapshot_edges(owner_id, dependency_id, role, ordinal) "
                "VALUES ('missing', 'missing', 'source', 0)"
            )
    store.close()

    legacy = tmp_path / "legacy.sqlite"
    with sqlite3.connect(legacy) as connection:
        connection.execute("CREATE TABLE schema_version (schema_version TEXT)")
        connection.execute("INSERT INTO schema_version VALUES ('v2.0.0')")
    before = legacy.read_bytes()
    with pytest.raises(SnapshotSchemaError, match="Legacy CALM"):
        open_snapshot_store(legacy)
    assert legacy.read_bytes() == before

    incompatible = tmp_path / "incompatible.sqlite"
    with sqlite3.connect(incompatible) as connection:
        connection.execute("CREATE TABLE random_table (value TEXT)")
    before = incompatible.read_bytes()
    with pytest.raises(SnapshotSchemaError):
        open_snapshot_store(incompatible)
    assert incompatible.read_bytes() == before


def test_campaign_tables_enforce_declared_foreign_and_unique_constraints(tmp_path):
    store = open_snapshot_store(tmp_path / "campaign.sqlite")
    campaign_id = store.write_snapshot(_snapshot("campaign"))
    store.close()
    with sqlite3.connect(tmp_path / "campaign.sqlite") as connection:
        connection.execute("PRAGMA foreign_keys=ON")
        insert = "INSERT INTO campaign_runs VALUES (?,?,1,'start',NULL,'running')"
        connection.execute(insert, ("run-1", campaign_id))
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            connection.execute(insert, ("run-2", campaign_id))
        checkpoint = "INSERT INTO campaign_checkpoints VALUES (?,0,'case',0,'not_run',?,NULL,NULL,'{}')"
        connection.execute(checkpoint, ("run-1", campaign_id))
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            connection.execute(checkpoint, ("run-1", campaign_id))
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute(checkpoint, ("missing", campaign_id))
        assert connection.execute("SELECT count(*) FROM campaign_runs").fetchone()[0] == 1
        assert connection.execute("SELECT count(*) FROM campaign_checkpoints").fetchone()[0] == 1
    with pytest.raises(SnapshotSchemaError, match="Unsupported campaign"):
        open_snapshot_store(tmp_path / "campaign.sqlite")


def test_importing_standalone_api_does_not_import_sqlalchemy():
    import subprocess
    import sys

    script = "\n".join(
        (
            "import builtins",
            "original = builtins.__import__",
            "def guard(name, *args, **kwargs):",
            "    if name == 'sqlalchemy' or name.startswith('sqlalchemy.'):",
            "        raise ImportError('sqlalchemy blocked')",
            "    return original(name, *args, **kwargs)",
            "builtins.__import__ = guard",
            "import calm",
            "from calm.structure.tutorials import tutorial_structure",
            "material = calm.Material.from_ase(tutorial_structure('cu'))",
            "assert material.formula == 'Cu'",
            "assert callable(calm.scan_strain_partition)",
        )
    )
    subprocess.run([sys.executable, "-c", script], check=True)


@pytest.mark.parametrize("options", [{}, {"create": False}, {"read_only": True}])
@pytest.mark.parametrize("has_artifacts", [False, True])
def test_legacy_project_public_open_rejection_preserves_files(tmp_path, options, has_artifacts):
    from calm import open_project

    root = tmp_path / "old.calm"
    root.mkdir()
    database = root / "calm.sqlite"
    connection = sqlite3.connect(database)
    try:
        connection.execute("CREATE TABLE schema_version (schema_version TEXT)")
        connection.execute("INSERT INTO schema_version VALUES ('v2.0.0')")
        connection.commit()
    finally:
        connection.close()
    if has_artifacts:
        artifact = root / "out" / "runs" / "model.json"
        artifact.parent.mkdir(parents=True)
        artifact.write_bytes(b'{"legacy": true}')

    before = {path.relative_to(root): path.read_bytes() if path.is_file() else None
              for path in root.rglob("*")}
    with pytest.raises(ProjectPersistenceError, match="(?i)legacy CALM.*original CALM version"):
        open_project(root, **options)
    assert {path.relative_to(root): path.read_bytes() if path.is_file() else None
            for path in root.rglob("*")} == before


def test_snapshot_payload_rejects_unsupported_objects_without_conversion(tmp_path):
    class Unsupported:
        def to_dict(self):
            pytest.fail("Snapshot payload validation must not call arbitrary conversion hooks")

    with open_snapshot_store(tmp_path / "calm.sqlite") as store:
        with pytest.raises(TypeError, match="unsupported Unsupported"):
            store.write_snapshot(_snapshot(Unsupported()), name="invalid")
        assert store.names() == ()


def test_malformed_schema_marker_and_duplicate_payload_json_are_rejected(tmp_path):
    path = tmp_path / "bad-marker.sqlite"
    good = open_snapshot_store(path)
    good.close()
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE schema_info SET schema_id='other.schema'")
    before = path.read_bytes()
    with pytest.raises(SnapshotSchemaError):
        open_snapshot_store(path)
    assert path.read_bytes() == before

    corrupt = tmp_path / "corrupt.sqlite"
    store = open_snapshot_store(corrupt)
    content_id = store.write_snapshot(_snapshot("payload"))
    with sqlite3.connect(corrupt) as connection:
        connection.execute(
            "UPDATE snapshots SET payload='{""value"":""payload"",""value"":""duplicate""}' "
            "WHERE content_id=?",
            (content_id,),
        )
    with pytest.raises(SnapshotSchemaError, match="invalid JSON"):
        store.read_snapshot(content_id)
    store.close()


def test_storage_foundation_is_not_part_of_top_level_import_graph():
    import subprocess
    import sys

    script = "\n".join(
        (
            "import sys, calm",
            "assert 'sqlalchemy' not in sys.modules",
            "assert callable(calm.scan_strain_partition)",
        )
    )
    subprocess.run([sys.executable, "-c", script], check=True)
