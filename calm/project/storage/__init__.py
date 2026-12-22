"""Optional snapshot storage foundation.

Importing this package does not load SQLAlchemy. Access ``SnapshotStore`` or
``open_snapshot_store`` to load the database dependencies on demand.
"""

from __future__ import annotations

from typing import Any

__all__ = ["SnapshotStore", "open_snapshot_store"]


def __getattr__(name: str) -> Any:
    if name in __all__:
        from .store import SnapshotStore, open_snapshot_store

        values = {
            "SnapshotStore": SnapshotStore,
            "open_snapshot_store": open_snapshot_store,
        }
        globals().update(values)
        return values[name]
    raise AttributeError(name)
