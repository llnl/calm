"""Local SQLite process boundaries for one disposable scientific project."""

import subprocess
import sys
from time import monotonic

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.exceptions import ProjectPersistenceError
from calm.project.snapshot_project import SnapshotProject
from calm.project.storage import open_snapshot_store


def test_read_only_requires_existing_and_rejects_mutations(tmp_path):
    path = tmp_path / "study"
    with pytest.raises(FileNotFoundError):
        calm.open_project(path, read_only=True)
    with pytest.raises(TypeError):
        calm.open_project(path, read_only=1)
    assert not path.exists()
    with calm.open_project(path) as project:
        project.save(calm.Material.from_ase(calm.tutorial_structure("cu")), name="Cu")
    database = path / "calm.sqlite"
    before = database.read_bytes()
    with calm.open_project(path, read_only=True) as reader:
        material = reader.load("Cu")
        assert reader.lineage("Cu").nodes
        for invoke in (
            lambda: reader.save(material, name="again"),
            lambda: reader.create_dataset("data", [], settings=None),
            lambda: reader.create_campaign(name="job", cases=[], settings=None),
            lambda: reader._run_campaign(None),
        ):
            with pytest.raises(ProjectPersistenceError, match="read-only"):
                invoke()
    assert list(path.iterdir()) == [database]
    assert database.read_bytes() == before


_WRITER = """
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
conn.execute('BEGIN IMMEDIATE')
conn.execute("UPDATE names SET name='uncommitted'")
print('ready', flush=True)
sys.stdin.readline()
"""

_READER = """
import calm, sys
with calm.open_project(sys.argv[1], read_only=True) as reader:
    assert reader.names() == ('Cu',)
    assert reader.load('Cu').scientific_id == sys.argv[2]
    print('ready', flush=True)
    sys.stdin.readline()
"""


def test_concurrent_readers_writer_conflict_and_killed_writer_recovery(tmp_path):
    path = tmp_path / "study"
    database = path / "calm.sqlite"
    material = calm.Material.from_ase(calm.tutorial_structure("cu"))
    with calm.open_project(path) as project:
        project.save(material, name="Cu")

    children = []

    def start(script, *args):
        child = subprocess.Popen(
            [sys.executable, "-c", script, *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        children.append(child)
        assert child.stdout.readline().strip() == "ready"
        return child

    try:
        writer = start(_WRITER, database)
        assert (path / "calm.sqlite-journal").exists()
        for _ in range(2):
            start(_READER, path, material.scientific_id)
        with calm.open_project(path) as passive:
            assert passive.names() == ("Cu",)
        with SnapshotProject(
            open_snapshot_store(database, busy_timeout_ms=30), path
        ) as other:
            start_time = monotonic()
            with pytest.raises(ProjectPersistenceError, match="locked.*30 ms"):
                other.save(material, name="blocked")
            assert 0.02 < monotonic() - start_time < 2
        writer.kill()
        writer.wait(timeout=10)
        with calm.open_project(path) as recovered:
            assert recovered.names() == ("Cu",)
            recovered.save(material, name="recovered")
            recovered._store.check_integrity()
        with calm.open_project(path, read_only=True) as reader:
            assert reader.names() == ("Cu", "recovered")
    finally:
        for child in children:
            if child.poll() is None:
                child.communicate(timeout=10)
            child.stdin.close()
            child.stdout.close()


def test_hot_journal_recovery_after_uncommitted_pages_reach_disk(tmp_path):
    database = tmp_path / "calm.sqlite"
    material = calm.Material.from_ase(calm.tutorial_structure("cu"))
    with calm.open_project(tmp_path) as project:
        project.save(material, name="before")
    size = database.stat().st_size
    script = """
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
conn.execute("PRAGMA cache_size=4")
conn.execute("BEGIN IMMEDIATE")
conn.execute("UPDATE names SET name='uncommitted'")
conn.executemany(
    "INSERT INTO snapshots VALUES (?, 'spill', 1, NULL, zeroblob(4096))",
    [(str(number),) for number in range(128)],
)
print('ready', flush=True)
sys.stdin.readline()
"""
    with subprocess.Popen(
        [sys.executable, "-c", script, database],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as child:
        try:
            assert child.stdout.readline().strip() == "ready"
            assert database.stat().st_size > size
            assert (tmp_path / "calm.sqlite-journal").stat().st_size > 512
        finally:
            child.kill()
            child.wait(timeout=10)
    with calm.open_project(tmp_path) as recovered:
        assert recovered.names() == ("before",)
        assert recovered.load("before").scientific_id == material.scientific_id
        assert database.stat().st_size == size
        recovered._store.check_integrity()
        recovered.save(material, name="after")
