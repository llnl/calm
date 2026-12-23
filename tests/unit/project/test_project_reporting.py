"""Only published results may be reported as saved or reused."""

import json
import logging
from contextlib import contextmanager, redirect_stderr
from io import StringIO

import pytest
from ase.calculators.emt import EMT

import calm
from calm.project.cli import main
from tests.unit import project_inputs

sqlalchemy = pytest.importorskip("sqlalchemy")

candidate = project_inputs.candidate
material = project_inputs.material
potential = project_inputs.EMT


def test_save_and_verified_reuse_are_reported_after_commit(tmp_path, candidate, monkeypatch, caplog):
    item = candidate.build(gap=1.7)
    calls, writes = [], []
    original = EMT.calculate

    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(EMT, "calculate", counted)
    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")
    with calm.open_project(tmp_path / "study", potential=potential) as project:
        writer = project._store._writer
        locked = False

        @contextmanager
        def checked_writer():
            nonlocal locked
            try:
                with writer() as conn:
                    locked = True
                    yield conn
            finally:
                locked = False

        monkeypatch.setattr(project._store, "_writer", checked_writer)

        class Stream(StringIO):
            def write(self, data):
                writes.append(locked)
                return super().write(data)

        class Check(logging.Handler):
            def emit(self, record):
                writes.append(locked)

        logger = logging.getLogger("calm.diagnostics")
        monkeypatch.setattr(logger, "handlers", [Check()])
        with calm.verbosity("progress"), redirect_stderr(Stream()) as lines:
            project.save(item, name="chosen")
            first = project.calculate(item, reuse=True)
            assert len(calls) == 1
        assert "Interface saved" in lines.getvalue()
        assert project.history(first)[-1]["reuse"]["reason"] in lines.getvalue()
        assert lines.getvalue().count("Recorded") == 1
        with calm.verbosity("progress"), redirect_stderr(Stream()) as lines:
            saved = project.load("chosen")
            assert saved.scientific_id == item.scientific_id
            assert project.calculate(saved, reuse=True).total_energy_eV == first.total_energy_eV
        assert len(calls) == 1 and len(lines.getvalue().splitlines()) == 1
        assert "Reused verified result. Calculation skipped" in lines.getvalue()
        assert writes and not any(writes)

        with calm.verbosity("summary"), redirect_stderr(StringIO()) as lines:
            data = ({"energy": project.calculate(item).total_energy_eV} for _ in range(1))
            calm.export(data, tmp_path / "data.csv")
        assert len(lines.getvalue().splitlines()) == 1
        assert "Wrote 1 file" in lines.getvalue() and "Recorded" not in lines.getvalue()


def test_modes_add_no_queries_or_calculations(tmp_path, candidate, monkeypatch, caplog):
    calls = []
    actual = EMT.calculate

    def counted(*args, **kwargs):
        calls.append(1)
        return actual(*args, **kwargs)

    monkeypatch.setattr(EMT, "calculate", counted)
    item = candidate.build(gap=1.7)
    traces = []
    for mode in ("quiet", "summary", "progress", "debug"):
        if mode == "debug":
            caplog.set_level(logging.DEBUG, logger="calm.diagnostics")
        statements = []
        calls.clear()
        with calm.open_project(tmp_path / mode, potential=potential) as project:
            sqlalchemy.event.listen(project._store._engine, "before_cursor_execute",
                                    lambda conn, cur, sql, params, ctx, many: statements.append(sql))
            with calm.verbosity("quiet" if mode == "debug" else mode):
                project.save(item, name="selected")
                energy = project.calculate(project.load("selected"))
                reused = project.calculate(item, reuse=True)
            assert energy.total_energy_eV == reused.total_energy_eV
            assert len(calls) == 1
            traces.append(statements)
    assert traces[0] and all(trace == traces[0] for trace in traces)


def test_recording_failure_is_not_reported_as_success(tmp_path, material, monkeypatch, capsys):
    with calm.open_project(tmp_path) as project:
        original = project._store._write_snapshot_row

        def fail_attempt(conn, tables, cid, node, payload):
            if node.kind == "operation_attempt":
                raise RuntimeError("private failure")
            original(conn, tables, cid, node, payload)

        monkeypatch.setattr(project._store, "_write_snapshot_row", fail_attempt)
        with calm.verbosity("progress"), project._record(), pytest.raises(calm.ProjectPersistenceError):
            calm.generate_surfaces(material, miller=(1, 0, 0), layers=2)
        err = capsys.readouterr().err
        assert len(err.splitlines()) == 1 and "Recording unconfirmed" in err
        assert "private failure" not in err and "termination" not in err
        assert project.history() == () and project.materials().count() == 0


def test_sink_failure_cannot_change_publication_or_collisions(tmp_path, material, capsys):
    class Broken:
        def write(self, data):
            raise BrokenPipeError

    path = tmp_path / "POSCAR"
    with calm.open_project(tmp_path / "study") as project, calm.verbosity("summary"):
        with redirect_stderr(Broken()):
            project.save(material, name="Cu")
            paths = calm.export(material, path, track_in=project)
        assert paths == (path,) and path.is_file()
        assert project.load("Cu").scientific_id == material.scientific_id
        with pytest.raises(FileExistsError):
            calm.export(material, path, track_in=project)
        err = capsys.readouterr().err
        assert "Export stopped" in err and "Wrote" not in err
        assert len(project.history()) == 1


@pytest.mark.parametrize("mode", ["quiet", "summary", "progress"])
def test_cli_keeps_json_and_status_with_host_debug(tmp_path, material, caplog, capsys, mode):
    directory = tmp_path / "study"
    with calm.open_project(directory, potential=potential) as project:
        project.save(material, name="Cu")
    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")
    manifest = tmp_path / "project.jsonl"
    with calm.verbosity(mode):
        for args, expected in (
            (["summary", directory], 0),
            (["export", directory, tmp_path / "POSCAR", "--name", "Cu"], 0),
            (["export", directory, manifest, "--manifest"], 0),
            (["validate", "--manifest", manifest], 1),  # No potential supplied for verification.
            (["summary", tmp_path / "missing"], 2),
        ):
            assert main(list(map(str, args))) == expected
            out, err = capsys.readouterr()
            assert not (out if expected == 2 else err)
            payload = err if expected == 2 else out
            assert len(payload.splitlines()) == 1
            assert isinstance(json.loads(payload), dict)
        assert not [r for r in caplog.records if r.name == "calm.diagnostics"]
