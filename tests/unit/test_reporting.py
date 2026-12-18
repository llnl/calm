"""Session, isolation and failure contracts for CALM console feedback."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import importlib
import io
import logging
import os
import subprocess
import sys
import traceback
import warnings

import pytest

import calm
from calm.operations import reporting
from tests.unit import project_inputs

candidate = project_inputs.candidate


@pytest.fixture(autouse=True)
def restore_default():
    previous = reporting._default
    try:
        yield
    finally:
        calm.set_verbosity(previous[1])


def test_session_redirection_and_notebook_reruns(candidate, caplog):
    root = logging.getLogger()
    diagnostics = logging.getLogger("calm.diagnostics")
    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")

    def host_state():
        return [(log.level, log.propagate, tuple(log.handlers)) for log in (root, diagnostics)]

    before = host_state()
    old, new, data = io.StringIO(), io.StringIO(), io.StringIO()
    with redirect_stderr(old), redirect_stdout(data):
        candidate.build()
        for _ in range(20):
            importlib.import_module("calm").set_verbosity("summary")
        with redirect_stderr(new):
            candidate.build()
    assert host_state() == before
    assert old.getvalue() == data.getvalue() == ""
    assert new.getvalue().count("Build") == 1
    assert len(new.getvalue().splitlines()) == 1
    assert [r.message.count("stage=returned") for r in caplog.records
            if r.name == diagnostics.name] == [1, 1]
    assert not any("initial gaps" in r.message for r in caplog.records)



def test_narrow_terminal_indents_continuations_without_changing_redirected_output(monkeypatch):
    class Terminal(io.StringIO):
        def fileno(self):
            return 2

        def isatty(self):
            return True

    def columns(fd):
        assert fd == 2
        return os.terminal_size((54, 30))

    monkeypatch.setattr(reporting.os, "get_terminal_size", columns)
    message = "First result · a deliberately long description · progress remains on the same stream"
    plain, terminal = io.StringIO(), Terminal()
    for stream in (plain, terminal):
        with redirect_stderr(stream):
            reporting._Report("single_point", "summary", debug=False).line(message)

    logical = plain.getvalue().splitlines()
    physical = terminal.getvalue().splitlines()
    assert logical == [f"Single point {message}"]
    assert len(physical) > 1
    assert max(map(len, physical)) <= 54
    assert physical[0].startswith("Single point ")
    assert all(line.startswith(" " * 13) and line.strip() for line in physical[1:])
    assert " ".join(line[13:] for line in physical) == message


def test_scopes_and_invalid_settings(candidate, capsys):
    calm.set_verbosity("summary")
    for invalid in ("verbose", "debug", "", None, True, []):
        for setter in (calm.set_verbosity, calm.verbosity):
            with pytest.raises(ValueError):
                setter(invalid)
    with calm.verbosity("quiet"):
        candidate.build()
        with pytest.raises(KeyboardInterrupt), calm.verbosity("progress"):
            candidate.build()
            raise KeyboardInterrupt
        candidate.build()
    candidate.build()
    assert capsys.readouterr().err.count("Build") == 2


def test_task_thread_and_cancellation_isolation(candidate, capsys):
    async def cancelled(started):
        with calm.verbosity("progress"):
            started.set()
            await asyncio.Event().wait()

    async def child():
        candidate.build()

    async def exercise():
        with calm.verbosity("summary"):
            await asyncio.create_task(child())
            with ThreadPoolExecutor(max_workers=1) as workers:
                workers.submit(candidate.build).result(timeout=5)
            started = asyncio.Event()
            task = asyncio.create_task(cancelled(started))
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert capsys.readouterr().err == ""
            candidate.build()
        candidate.build()

    asyncio.run(exercise())
    assert capsys.readouterr().err.count("Build") == 1


def test_minimal_import_and_redirected_process():
    result = subprocess.run([sys.executable, "-c", """
import logging
import sys
root, diagnostics = logging.getLogger(), logging.getLogger("calm.diagnostics")
root.addHandler(logging.NullHandler())
diagnostics.addHandler(logging.NullHandler())
diagnostics.propagate = False
diagnostics.setLevel(logging.DEBUG)
def state():
    return [(logger.level, logger.propagate, tuple(logger.handlers)) for logger in (root, diagnostics)]
before = state()
import calm
import calm
calm.set_verbosity("summary")
with calm.verbosity("quiet"):
    pass
assert state() == before
assert not {"ase", "numpy", "sqlalchemy", "matplotlib", "mace"}.intersection(sys.modules)
calm.generate_surfaces(calm.tutorial_structure("cu"), miller=(1,0,0), layers=2)
print("data")
"""], capture_output=True, text=True, timeout=30, check=True)
    assert result.stdout == "data\n"
    assert result.stderr.count("Surfaces") == 1
    assert "\r" not in result.stderr and "\x1b" not in result.stderr


@pytest.mark.skipif(not hasattr(os, "fork"), reason="No fork on this platform")
def test_child_starts_quiet_even_when_parent_has_a_live_scope():
    # Fork only in a separate single-threaded process. No ASE or native threads.
    result = subprocess.run([sys.executable, "-c", """
import os
import calm
from calm.operations.reporting import reported

@reported
def single_point():
    pass

calm.set_verbosity("summary")
with calm.verbosity("progress"):
    pid = os.fork()
    if pid == 0:
        single_point()
        calm.set_verbosity("summary")
        single_point()
        os._exit(0)
    assert os.waitpid(pid, 0)[1] == 0
"""], capture_output=True, text=True, timeout=30, check=True)
    assert result.stderr.count("Single point") == 1


def test_budget_and_diagnostic_groups(monkeypatch, capsys, caplog):
    now = 0.0
    monkeypatch.setattr(reporting, "monotonic", lambda: now)
    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")

    @reporting.reported
    def single_point():
        nonlocal now
        report = reporting.current()
        for i in range(10_000):
            now = (i + 1) * 95 / 10_000
            report.phase(f"Phase {int(now // 3)}")
            report.checkpoint("Finished {}", i + 1)
            if i < 1_000:
                report.problem("energy", f"sample {i}", ValueError("secret"))
        report.problem("energy", "sample 1000", RuntimeError("secret"))
        report.problem("build", "sample 1001", ValueError("secret"))
        report.problem("other", "sample 1002", ValueError("secret"))

    with calm.verbosity("progress"):
        single_point()
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 10  # start, four phases, three updates, first problem, outcome
    assert sum("Phase" in line for line in lines) == 4
    assert [line[:5] for line in lines if "Finished" in line] == ["00:30", "01:00", "01:30"]
    assert "1000 energy" in lines[-1] and "first at sample 0" in lines[-1]
    assert "1 energy" in lines[-1] and "first at sample 1000" in lines[-1]
    assert "1 more failure" in lines[-1]
    assert "issues=1003" in caplog.text and "secret" not in caplog.text
    assert len([r for r in caplog.records if r.name == "calm.diagnostics"]) == 4


def test_boundary_freezes_mode_and_does_no_quiet_timing(monkeypatch, capsys):
    @reporting.reported
    def single_point():
        calm.set_verbosity("progress")
        assert reporting.current() is None
        nested()

    @reporting.reported
    def nested():
        assert reporting.current() is None

    monkeypatch.setattr(reporting, "monotonic", lambda: pytest.fail("quiet path read the clock"))
    single_point()
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize("policy", ["default", "always", "error"])
def test_warnings_are_owned_by_python(policy):
    def single_point():
        for _ in range(3):
            warnings.warn("scientific warning", UserWarning)

    def capture(f):
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter(policy)
            if policy == "error":
                with pytest.raises(UserWarning, match="scientific warning"):
                    f()
            else:
                f()
            return [(w.category, w.filename, w.lineno, str(w.message)) for w in seen]

    expected = capture(single_point)
    with calm.verbosity("progress"):
        assert capture(reporting.reported(single_point)) == expected


@pytest.mark.parametrize("fault", ["write", "flush", "handler", "formatter"])
def test_failed_destination_preserves_result_and_exception(candidate, monkeypatch, fault, caplog):
    expected = candidate.build()
    attempts = []

    def fail(*args):
        attempts.append(1)
        raise OSError("dead sink")

    stream = io.StringIO()
    logger = logging.getLogger("calm.diagnostics")
    if fault in ("write", "flush"):
        monkeypatch.setattr(stream, fault, fail)
    else:
        handler = logging.StreamHandler(stream)
        monkeypatch.setattr(handler, "emit" if fault == "handler" else "format", fail)
        if fault == "formatter":
            # A host is allowed to propagate formatting errors.
            monkeypatch.setattr(handler, "handleError", lambda record: (_ for _ in ()).throw(OSError()))
        monkeypatch.setattr(logger, "handlers", [handler])
    @reporting.reported
    def single_point(**kwargs):
        reporting.current().diagnostic("evaluating")
        return candidate.build(**kwargs)

    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")
    with redirect_stderr(stream), calm.verbosity("progress"):
        assert single_point().scientific_id == expected.scientific_id
        with pytest.raises(ValueError, match="gap"):
            single_point(gap=-1)
    # Each destination gets a start and an outcome. Only the failing one
    # should be disabled after its first attempt in each operation.
    assert len(attempts) == 2
    if fault in ("write", "flush"):
        assert caplog.text.count("stage=evaluating") == 2
        assert "stage=returned" in caplog.text and "stage=stopped" in caplog.text
    else:
        assert stream.getvalue().count("Started") == 2
        assert "Complete" in stream.getvalue() and "Stopped" in stream.getvalue()


def test_ascii_stream_and_single_caller_traceback(candidate, caplog, capsys):
    raw = io.BytesIO()
    with io.TextIOWrapper(raw, encoding="ascii") as stream, redirect_stderr(stream), calm.verbosity("summary"):
        candidate.build()
        assert b"A^2" in raw.getvalue() and b"\x1b" not in raw.getvalue()

    cause, error = ValueError("private cause"), RuntimeError("private failure")

    @reporting.reported
    def nested():
        raise error from cause

    @reporting.reported
    def single_point():
        nested()

    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")
    with calm.verbosity("progress"), pytest.raises(RuntimeError) as caught:
        single_point()
    assert caught.value is error and error.__cause__ is cause
    output = capsys.readouterr().err
    assert output.count("Stopped") == 1 and "Traceback" not in output
    assert "private" not in caplog.text + output
    assert "cause=ValueError" in caplog.text and ".nested:" in caplog.text
    assert caplog.text.count("stage=stopped") == 1
    traceback.print_exception(error)
    assert capsys.readouterr().err.count("RuntimeError: private failure") == 1


def test_expired_copies_do_not_revive_scopes(candidate, capsys):
    from contextvars import copy_context

    with calm.verbosity("progress"):
        verbose_copy = copy_context()
    verbose_copy.run(candidate.build)
    assert capsys.readouterr().err == ""
    calm.set_verbosity("summary")
    with reporting.silent():
        silent_copy = copy_context()
    silent_copy.run(candidate.build)

    @reporting.reported
    def single_point():
        return copy_context()

    single_point().run(candidate.build)
    assert capsys.readouterr().err.count("Build") == 2


def test_unavailable_traceback_metadata_cannot_replace_an_error(candidate, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")

    def restricted(*args):
        raise PermissionError("traceback access denied")

    monkeypatch.setattr(reporting, "_error_fields", restricted)
    with calm.verbosity("progress"), pytest.raises(ValueError, match="gap"):
        candidate.build(gap=-1)
