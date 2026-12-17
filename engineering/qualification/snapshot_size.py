"""Measure a closed CALM snapshot database without loading scientific objects.

Supply a disposable project directory or its calm.sqlite file. Reading every
payload can take time. File bytes include free pages, indexes and other tables.
Snapshot payload totals exclude separately shared binary blocks.
"""

from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

# Keep this reader independent of CALM imports and their optional dependencies.
SUPPORTED_SCHEMA = "calm.snapshot_project.v2"


def measure(source: Path) -> dict[str, object]:
    """Summarize a closed, single-file snapshot. Return no paths or payloads."""
    path = (source / "calm.sqlite" if source.is_dir() else source).resolve(strict=True)
    if not path.is_file():
        raise ValueError("Expected a regular SQLite file.")
    if any(Path(f"{path}{suffix}").exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("SQLite sidecars present. Use a closed, consistent copy.")
    uri = path.as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
        db.execute("PRAGMA query_only = ON")
        schemas = db.execute("SELECT schema_id FROM schema_info LIMIT 2").fetchall()
        if schemas != [(SUPPORTED_SCHEMA,)]:
            raise ValueError(f"Expected exactly one {SUPPORTED_SCHEMA} schema marker.")
        page_size = db.execute("PRAGMA page_size").fetchone()[0]
        free_pages = db.execute("PRAGMA freelist_count").fetchone()[0]
        kinds = db.execute(
            "SELECT kind, COUNT(*), SUM(length(CAST(payload AS BLOB))) "
            "FROM snapshots GROUP BY kind ORDER BY kind"
        )
        blocks = db.execute(
            "SELECT kind,COUNT(*),SUM(length(data)) FROM snapshot_blocks GROUP BY kind ORDER BY kind"
        )
        return {
            "blocks": {
                kind: {"count": count, "payload_bytes": size}
                for kind, count, size in blocks
            },
            "schema": SUPPORTED_SCHEMA,
            "file_bytes": path.stat().st_size,
            "free_page_bytes": page_size * free_pages,
            "edges": db.execute("SELECT COUNT(*) FROM snapshot_edges").fetchone()[0],
            "snapshots": {
                kind: {"count": count, "payload_bytes": size}
                for kind, count, size in kinds
            },
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source", type=Path, help="Closed project directory or database"
    )
    args = parser.parse_args(argv)
    try:
        report = measure(args.source)
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(f"Cannot measure snapshot. {exc}")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
