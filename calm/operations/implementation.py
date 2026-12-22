"""Shared identity of the installed CALM scientific implementation."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from calm.operations.retention import software_versions
from calm.serialization.json import canonical_json


@lru_cache(maxsize=1)
def _versions():
    """Fail closed on implementation changes, including editable checkouts."""
    import scipy
    import spglib

    root = Path(__file__).resolve().parents[1]
    files = {
        p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*.py"))
    }
    return tuple(
        dict(
            **software_versions(),
            scipy=scipy.__version__,
            spglib=spglib.__version__,
            implementation=sha256(canonical_json(files).encode()).hexdigest(),
        ).items()
    )


def runtime():
    """Return a detached record. Cache only immutable process-wide versions."""
    return dict(_versions())
