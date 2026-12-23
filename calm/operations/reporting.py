"""Bounded operation feedback, independent of calculator and project state."""

from __future__ import annotations

from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from functools import wraps
from itertools import count
import logging
import os
import re
import sys
from textwrap import wrap
from time import monotonic
from typing import Callable, Iterable, Iterator, TypeVar
from weakref import proxy

from . import _report_text as text
from .observation import _owner

_T = TypeVar("_T")
_log = logging.getLogger("calm.diagnostics")
_numbers = count(1)
_default = (os.getpid(), "quiet")
_override = ContextVar("calm_verbosity", default=None)
_boundary = ContextVar("calm_reporting", default=None)


class _Scope:
    """Copies of a context must expire when its creating block exits."""

    def __init__(self, owner, value):
        self.owner = owner
        self.value = value

    def close(self):
        self.owner = self.value = None


def _validate(mode: str) -> None:
    if not isinstance(mode, str) or mode not in ("quiet", "summary", "progress"):
        raise ValueError("Choose a CALM verbosity of 'quiet', 'summary' or 'progress'.")


def set_verbosity(mode: str) -> None:
    """Set feedback for subsequent operations in this interpreter.

    Choose 'quiet' (initial default), 'summary' (one outcome per outer call)
    or 'progress' (also show starts and sparse milestones on current stderr).
    This does not configure Python logging, change warnings or save preferences.
    Invalid modes raise ValueError without changing the previous setting.
    """
    global _default
    _validate(mode)
    _default = (os.getpid(), mode)


def verbosity(mode: str) -> AbstractContextManager[None]:
    """Temporarily override CALM feedback in this thread and async task.

    Use with calm.verbosity("progress") to follow one block on stderr.
    Accepts the same modes as set_verbosity. Nested scopes restore the
    previous setting even after an exception. Invalid modes raise ValueError.
    """
    _validate(mode)
    return _local_mode(mode)


@contextmanager
def _local_mode(mode: str) -> Iterator[None]:
    scope = _Scope(_owner(), mode)
    token = _override.set(scope)
    try:
        yield
    finally:
        scope.close()
        _override.reset(token)


def _mode(owner: tuple) -> str:
    local = _override.get()
    if local and local.owner == owner:
        return local.value
    pid, mode = _default
    return mode if pid == owner[0] else "quiet"


@contextmanager
def silent() -> Iterator[None]:
    """Suppress both channels for CLI dispatch and internal reconstruction."""
    scope = _Scope(_owner(), None)
    token = _boundary.set(scope)
    try:
        yield
    finally:
        scope.close()
        _boundary.reset(token)


def current(operation: str | None = None) -> _Report | None:
    """Look up a reporter once outside a loop. Ignore other operations' work."""
    bound = _boundary.get()
    if bound is None or bound.value is None or bound.owner != _owner():
        return None
    report = bound.value
    return report if operation is None or report.operation == operation else None


def matching_pairs(
    pairs: tuple[tuple[int, int], ...], limit: int,
) -> Iterable[tuple[int, int]]:
    """Keep the original schedule and avoid any per-pair work outside progress mode."""
    report = current("search_interfaces")
    if report is None:
        return pairs
    total = len(pairs)
    excluded = limit * limit - total
    report.area_exhausted = total == 0
    report.diagnostic("matching", index_limit=limit, area_rejected=excluded, scheduled=total)
    if not report.progress:
        return pairs
    report.phase("Matching {} index pairs · {} excluded by area bounds", total, excluded)

    def track() -> Iterator[tuple[int, int]]:
        for finished, pair in enumerate(pairs, start=1):
            yield pair
            # Resuming the iterator confirms that traversal returned successfully.
            report.checkpoint("Matching {}/{} index pairs finished · last ({}, {})", finished, total, *pair)
        report.phase("Finalizing primitive matches")

    return track()


def follow_optimizer(optimizer, stage: str) -> None:
    """Read only ASE's existing step counter. Never request another gradient."""
    report = current()
    if report is not None and report.progress:
        try:
            optimizer.attach(report.optimizer_step, 1, proxy(optimizer), stage)
        except Exception as exc:
            report.diagnostic("progress_unavailable", exception=exc)


def _error_fields(exc: BaseException) -> dict:
    """Keep a useful location without exception messages, paths or locals."""
    fields = {"error": type(exc).__name__}
    if exc.__cause__ is not None:
        fields["cause"] = type(exc.__cause__).__name__
    trace = exc.__traceback__
    if trace is not None:
        while trace.tb_next is not None:
            trace = trace.tb_next
        frame = trace.tb_frame
        fields["site"] = f"{frame.f_globals.get('__name__')}.{frame.f_code.co_name}:{trace.tb_lineno}"
    return fields


def _presentation(method):
    """Contain ordinary formatting failures, including during exception handling."""
    @wraps(method)
    def safe(report, *args, **kwargs):
        try:
            method(report, *args, **kwargs)
        except Exception:
            report.console = report.progress = False
            report.diagnostic("presentation_failed")

    return safe


def _terminal_width(stream) -> int:
    """Keep redirected output and notebook streams on one logical line."""
    try:
        return os.get_terminal_size(stream.fileno()).columns if stream.isatty() else 0
    except (OSError, AttributeError, ValueError):
        return 0


def _terminal_line(prefix: str, message: str, width: int) -> str:
    """Pack complete measurements, wrapping only fields wider than the column."""
    if width <= len(prefix) or len(prefix) + len(message) <= width:
        return prefix + message
    separator = " · " if " · " in message else " | "
    available = width - len(prefix)
    lines = []
    for field in message.split(separator):
        if lines and len(lines[-1]) + len(separator) + len(field) <= available:
            lines[-1] += separator + field
            continue
        # Keep optional timing only when it fits beside a result.
        if lines and re.fullmatch(r"\d+\.\d{2} s", field):
            continue
        # Treat the value and unit as one word while wrapping, then restore
        # ordinary spaces even on terminals with an ASCII encoding.
        field = re.sub(
            r"(?<=\d) (?=(?:s|Å²?|eV(?:/Å)?|J/m²|atoms|layers|steps|failed|accepted|rejected)\b)",
            "\u00a0", field,
        )
        marker = separator.lstrip() if lines and available > 4 else ""
        lines.extend(wrap(field, width=available, initial_indent=marker, break_on_hyphens=False))
    return prefix + ("\n" + " " * len(prefix)).join(lines).replace("\u00a0", " ")


class _Report:
    """A single outer operation owns timing, failures and both output budgets."""

    def __init__(self, operation: str, mode: str, debug: bool):
        self.operation = operation
        self.console = mode != "quiet"
        self.progress = mode == "progress"
        self.debug = debug
        self.number = next(_numbers)
        self.started = self.last_update = self.last_phase = monotonic()
        self.phases = set()
        self.problems = {}
        self.omitted = 0
        self.pair = ""
        self.subject = ""
        self.area_exhausted = False
        self.reuse = ""
        self.returned = self.published = False

    def diagnostic(self, stage: str, *, exception=None, **fields) -> None:
        if not self.debug:
            return
        try:
            if exception is not None:
                fields.update(_error_fields(exception))
            details = " ".join(f"{key}={value}" for key, value in fields.items())
            _log.debug("op=%d operation=%s stage=%s %s", self.number, self.operation, stage, text.one_line(details))
        except Exception:
            # Host handlers can raise. Never turn a sink error into a bad sample.
            self.debug = False

    def line(self, message: str, *, elapsed: float | None = None) -> None:
        if not self.console:
            return
        try:
            stream = sys.stderr
            label = text.LABELS[self.operation]
            if elapsed is not None:
                minutes, seconds = divmod(int(elapsed), 60)
                label = f"{minutes:02}:{seconds:02}"
            prefix = f"{label:<12} "
            message = text.one_line(message)
            encoding = getattr(stream, "encoding", None)
            if encoding:
                try:
                    message.encode(encoding)
                except UnicodeEncodeError:
                    message = text.ascii_line(message)
            line = _terminal_line(prefix, message, _terminal_width(stream))
            stream.write(line + "\n")
            stream.flush()
        except Exception:
            # A closed pipe disables this destination for the rest of this call.
            self.console = self.progress = False

    @_presentation
    def describe(self, args, kwargs) -> None:
        if self.console:
            self.subject = text.subject(self.operation, args, kwargs)
        self.start()

    def start(self) -> None:
        if self.progress and self.operation in text.LONG:
            self.line(self.subject + "Started")

    @_presentation
    def search(self, a, b, limit: int) -> None:
        if self.console:
            self.pair = text.pair(a, b)
        if self.progress:
            self.line(f"{self.pair} · index ≤ {limit}")

    @_presentation
    def phase(self, message: str, *args) -> None:
        if not self.progress or len(self.phases) >= 4 or message in self.phases:
            return
        now = monotonic()
        if now - self.last_phase >= 2:
            self.last_phase = now
            self.phases.add(message)
            self.line(message.format(*args), elapsed=now - self.started)

    @_presentation
    def checkpoint(self, message: str, *args) -> None:
        """Call only at completed units of work, never on an independent timer."""
        if not self.progress:
            return
        now = monotonic()
        if now - self.last_update >= 30:
            self.last_update = now
            self.line(message.format(*args), elapsed=now - self.started)

    @_presentation
    def optimizer_step(self, optimizer, stage: str) -> None:
        self.checkpoint("{} · {} optimizer steps finished", stage, optimizer.nsteps)

    @_presentation
    def problem(self, stage: str, position: str, exc: Exception) -> None:
        key = stage, type(exc).__name__
        if key in self.problems:
            self.problems[key][0] += 1
        elif len(self.problems) < 3:
            self.problems[key] = [1, position]
            if self.debug:
                self.diagnostic(stage, position=position, exception=exc)
            if self.progress and len(self.problems) == 1:
                self.line(f"{position} · {stage} failed ({key[1]})")
        else:
            self.omitted += 1

    @_presentation
    def finish(self, result) -> None:
        if self.debug:
            self.diagnostic("returned", status=text.status(self.operation, result),
                            recorded=self.published, issues=sum(v[0] for v in self.problems.values()) + self.omitted)
        if not self.console:
            return
        parts = [self.subject + text.outcome(self, result, compact=bool(_terminal_width(sys.stderr)))]
        for (stage, error), (total, first) in self.problems.items():
            noun = "failure" if total == 1 else "failures"
            label = "reference" if stage == "references" else stage
            parts.append(f"{total} {label} {noun} ({error}), first at {first}")
        if self.omitted:
            parts.append(f"{self.omitted} more failures")
        if self.reuse:
            parts.append(self.reuse)
        if self.published:
            parts.append("Recorded")
        parts.append(f"{monotonic() - self.started:.2f} s")
        self.line(" · ".join(parts))

    @_presentation
    def stopped(self, exc: BaseException) -> None:
        if self.debug:
            self.diagnostic("stopped", exception=exc)
        if self.console:
            terminal = _terminal_width(sys.stderr)
            if self.returned and not self.published:
                message = "Operation finished. Recording unconfirmed. Check project history before retrying"
            elif type(exc).__name__ == "IncompleteSearchError":
                message = text.incomplete_search(exc.settings, exc.diagnostic)
            elif self.operation in ("export", "export_manifest"):
                message = "Export stopped. Check requested files before retrying"
            # The search supplies its pair only after validating both cuts
            # and the settings. A kernel or provider can also raise ValueError.
            elif (self.operation == "search_interfaces" and not self.pair
                  and isinstance(exc, (TypeError, ValueError))):
                message = "Invalid input · Check the surfaces and search bounds"
            elif (terminal or self.operation == "search_interfaces") and isinstance(exc, Exception):
                message = "Failed · Inspect the exception before retrying"
            else:
                message = "Stopped"
            self.line(f"{self.subject}{message} ({type(exc).__name__})")


def reported(operation: Callable[..., _T]) -> Callable[..., _T]:
    """Present the outcome only after the operation and its observer return."""
    @wraps(operation)
    def invoke(*args, **kwargs):
        owner = _owner()
        parent = _boundary.get()
        if parent is not None and parent.owner == owner:
            return operation(*args, **kwargs)
        mode = _mode(owner)
        debug = _log.isEnabledFor(logging.DEBUG)
        report = None if mode == "quiet" and not debug else _Report(operation.__name__, mode, debug)
        scope = _Scope(owner, report)
        token = _boundary.set(scope)
        try:
            if report is None:
                return operation(*args, **kwargs)
            report.describe(args, kwargs)
            try:
                result = operation(*args, **kwargs)
            except BaseException as exc:
                report.stopped(exc)
                raise
            report.finish(result)
            return result
        finally:
            scope.close()
            _boundary.reset(token)

    return invoke
