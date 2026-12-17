"""Run agent utilities against disposable inputs without invoking nested tests."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from contextlib import closing

import pytest

from engineering.qualification import agent_checks, snapshot_size


def test_named_suites_only_select_existing_tests():
    for group, paths in agent_checks.GROUPS.items():
        assert paths, group
        for path in paths:
            file = (agent_checks.ROOT / path).resolve()
            assert file.is_relative_to(agent_checks.ROOT / "tests")
            assert file.is_file() and file.match("test_*.py")


def test_preview_and_invalid_group_never_run_pytest(monkeypatch, capsys):
    def unexpected(*args, **kwargs):
        pytest.fail("unexpected subprocess")

    monkeypatch.setattr(agent_checks.subprocess, "run", unexpected)
    assert agent_checks.main(["--list"]) == 0
    assert "storage" in capsys.readouterr().out
    assert agent_checks.main(["--dry-run", "api"]) == 0
    assert "-m pytest" in capsys.readouterr().out
    for argv in ([], ["unknown"], ["api", "tests/"]):
        with pytest.raises(SystemExit) as error:
            agent_checks.main(argv)
        assert error.value.code == 2


@pytest.mark.parametrize("mode", [None, "True"])
def test_runner_returns_pytest_status_and_respects_environment(monkeypatch, mode):
    key = "SPGLIB_OLD_ERROR_HANDLING"
    if mode is None:
        monkeypatch.delenv(key, raising=False)
    else:
        monkeypatch.setenv(key, mode)

    def run(command, *, cwd, env, check):
        assert cwd == agent_checks.ROOT
        assert command[:3] == [sys.executable, "-m", "pytest"]
        assert command[3:] == ["-q", "-ra", "--tb=short", *agent_checks.GROUPS["api"]]
        assert env[key] == (mode or "False")
        return subprocess.CompletedProcess(command, 5)

    monkeypatch.setattr(agent_checks.subprocess, "run", run)
    assert agent_checks.main(["api", "api"]) == 5


def test_snapshot_counts_encoded_bytes_without_creating_files(tmp_path, capsys):
    directory = tmp_path / "study #1.calm"
    directory.mkdir()
    path = directory / "calm.sqlite"
    values = ['{"unit":"Å"}', '{"secret":"private"}']
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(
            """
            CREATE TABLE schema_info(schema_id TEXT);
            INSERT INTO schema_info VALUES ('calm.snapshot_project.v2');
            CREATE TABLE snapshots(kind TEXT, payload TEXT);
            CREATE TABLE snapshot_blocks(kind TEXT, data BLOB);
            INSERT INTO snapshot_blocks VALUES ('recipe', x'0001FF');
            CREATE TABLE snapshot_edges(role TEXT);
            INSERT INTO snapshot_edges VALUES ('input');
            """
        )
        db.executemany(
            "INSERT INTO snapshots VALUES ('sample', ?)", [(v,) for v in values]
        )
    original = path.read_bytes()
    assert snapshot_size.main([str(directory)]) == 0
    output = capsys.readouterr().out
    report = json.loads(output)
    assert "private" not in output
    assert report == snapshot_size.measure(path)
    assert report["file_bytes"] == len(original)
    assert report["edges"] == 1
    assert report["blocks"] == {"recipe": {"count": 1, "payload_bytes": 3}}
    assert report["snapshots"] == {
        "sample": {"count": 2, "payload_bytes": sum(len(v.encode()) for v in values)}
    }
    assert list(directory.iterdir()) == [path]
    assert path.read_bytes() == original


def test_snapshot_refuses_missing_unknown_or_active_store(tmp_path):
    path = tmp_path / "calm.sqlite"
    with pytest.raises(SystemExit) as error:
        snapshot_size.main([str(tmp_path)])
    assert error.value.code == 2 and not path.exists()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE schema_info(schema_id TEXT)")
        db.execute("INSERT INTO schema_info VALUES ('unknown')")
    with pytest.raises(ValueError, match="schema marker"):
        snapshot_size.measure(path)
    (tmp_path / "calm.sqlite-wal").touch()
    with pytest.raises(ValueError, match="sidecars"):
        snapshot_size.measure(path)
