"""Normalize spglib's legacy and exception-mode failure signals."""

from collections.abc import Callable
from typing import ParamSpec, TypeVar

import spglib

_P = ParamSpec("_P")
_T = TypeVar("_T")
# spglib 2.6 has no typed backend exception and returns None on failure.
_SPGLIB_ERRORS = getattr(spglib, "SpglibError", ())


def call_or_none(
    operation: Callable[_P, _T], *args: _P.args, **kwargs: _P.kwargs
) -> _T | None:
    """Keep CALM's None-based failure handling when spglib raises instead."""
    try:
        return operation(*args, **kwargs)
    except _SPGLIB_ERRORS:
        return None
