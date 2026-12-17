"""A local observer at operation boundaries, independent of project storage."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import os
from threading import get_ident
from typing import Callable, Iterator, TypeVar


def _owner() -> tuple:
    # Async tasks copy context variables, and a fork copies the entire context.
    # Neither should inherit a live observer.
    from asyncio import current_task

    try:
        task = current_task()
    except RuntimeError:
        task = None
    return os.getpid(), get_ident(), task


class _Scope:
    def __init__(self, observer: Callable):
        self.owner = _owner()
        self.observer = observer


_active: ContextVar[_Scope | None] = ContextVar("calm_observer", default=None)
_T = TypeVar("_T")


@contextmanager
def observe_with(observer: Callable) -> Iterator[None]:
    """Install one observer for the current process, thread and task."""
    previous = _active.get()
    if (
        previous is not None
        and previous.owner == _owner()
        and previous.observer is not None
    ):
        raise RuntimeError("Nested recording scopes are not supported.")
    scope = _Scope(observer)
    token = _active.set(scope)
    try:
        yield
    finally:
        scope.observer = None
        _active.reset(token)


@contextmanager
def suspended() -> Iterator[None]:
    """Keep codec validation and reconstruction outside observation."""
    token = _active.set(None)
    try:
        yield
    finally:
        _active.reset(token)


def observed(operation: Callable[..., _T]) -> Callable[..., _T]:
    @wraps(operation)
    def invoke(*args, **kwargs):
        scope = _active.get()
        if scope is None or scope.observer is None or scope.owner != _owner():
            return operation(*args, **kwargs)
        return scope.observer(operation, args, kwargs)

    return invoke


class ObservableInput:
    """Allow weak identity tracking without retaining a scientific input."""

    __slots__ = ("__weakref__",)
