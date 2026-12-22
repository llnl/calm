"""Request less output only from the specific backend call being made."""

from __future__ import annotations

import inspect
from typing import Any


def request_quiet(factory: Any, options: dict[str, Any], *, adapter: bool = False) -> None:
    """Set one explicit Boolean switch in a private constructor kwargs copy.

    Accepting arbitrary kwargs is insufficient. A backend may forward them
    to a different constructor or interpret them as model parameters.
    """
    if "quiet" in options or "verbose" in options:
        return
    try:
        parameters = inspect.signature(factory).parameters
    except (TypeError, ValueError):
        return
    switches = (("quiet", True),) if adapter else (("quiet", True), ("verbose", False))
    for name, value in switches:
        parameter = parameters.get(name)
        if (
            parameter is not None
            and parameter.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
            and isinstance(parameter.default, bool)
        ):
            options[name] = value
            return
