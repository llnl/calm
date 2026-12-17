"""Verify and plan explicit cleanup against one committed project view."""

from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

from calm.exceptions import ProjectPersistenceError
from calm.project.storage import compact, discovery, selections
from calm.project.storage.store import (
    QUERY_KIND,
    RETIRED_KIND,
    SELECTION_KIND,
    SnapshotSchemaError,
    SnapshotStore,
    StoredSnapshot,
    _normalize,
    _validate_name,
)


class StorageUsage(NamedTuple):
    """Physical payload sizes exclude indexes, links and SQLite page overhead."""

    category: str
    count: int
    payload_bytes: int


class ProtectedReference(NamedTuple):
    """A surviving consumer and the number of distinct inputs it protects."""

    kind: str
    reference: str
    count: int


@dataclass(frozen=True, slots=True)
class CleanupPreview:
    """Immutable dry run for one database. A blocked batch cannot be applied."""

    names: tuple[str, ...]
    blocked: tuple[str, ...]
    protected: tuple[ProtectedReference, ...]
    affected: tuple[StorageUsage, ...]
    space: tuple[StorageUsage, ...] = field(repr=False)
    database_bytes: int
    free_bytes: int
    _database: tuple[Path, int, int] = field(repr=False)
    _generation: tuple = field(repr=False)
    _fingerprint: bytes = field(repr=False)

    @property
    def estimated_reclaimable_bytes(self) -> int:
        """Free pages plus exclusive payloads. File savings depend on page layout."""
        if self.blocked:
            return 0
        return self.free_bytes + sum(row.payload_bytes for row in self.affected)


@dataclass(frozen=True, slots=True)
class CleanupResult:
    """Committed changes and measured file sizes after attempting compaction."""

    names: tuple[str, ...]
    before_bytes: int
    after_bytes: int | None
    compaction_error: str | None = None

    @property
    def reclaimed_bytes(self) -> int | None:
        """Net file size decrease in bytes. Small cleanups can save zero bytes."""
        return (
            None if self.after_bytes is None else self.before_bytes - self.after_bytes
        )


def _sizes(conn) -> tuple[int, int]:
    page_size = conn.exec_driver_sql("PRAGMA page_size").scalar_one()
    pages = conn.exec_driver_sql("PRAGMA page_count").scalar_one()
    free = conn.exec_driver_sql("PRAGMA freelist_count").scalar_one()
    return pages * page_size, free * page_size


def _database(store: SnapshotStore) -> tuple[Path, int, int]:
    info = store.path.stat()
    return store.path, info.st_dev, info.st_ino


def _usage(conn, *, affected=False) -> tuple[StorageUsage, ...]:
    snapshots = "JOIN cleanup_remove USING(content_id)" if affected else ""
    blocks = "JOIN cleanup_blocks USING(digest)" if affected else ""
    history = (
        ""
        if affected
        else """
        UNION ALL
        SELECT 'checkpoint', count(*), sum(length(CAST(diagnostics AS BLOB)))
        FROM campaign_checkpoints HAVING count(*) > 0
    """
    )
    return tuple(
        StorageUsage(*row)
        for row in conn.exec_driver_sql(f"""
            SELECT kind, count(*), sum(length(CAST(payload AS BLOB)))
            FROM snapshots {snapshots} GROUP BY kind
            UNION ALL
            SELECT 'block.' || kind, count(*), sum(length(data))
            FROM snapshot_blocks {blocks} GROUP BY kind
            {history} ORDER BY 1
        """)
    )


def _check_database(conn) -> None:
    if conn.exec_driver_sql("PRAGMA foreign_key_check").first():
        raise SnapshotSchemaError("Cleanup found invalid project references.")
    if conn.exec_driver_sql("PRAGMA integrity_check").scalars().all() != ["ok"]:
        raise SnapshotSchemaError("Cleanup failed SQLite integrity checks.")
    if conn.exec_driver_sql("SELECT 1 FROM sqlite_master WHERE type='trigger'").first():
        raise SnapshotSchemaError(
            "Cannot safely clean a database with custom triggers."
        )


def _audit(conn) -> None:
    """Authenticate dependencies individually, without building any scientific objects."""
    _check_database(conn)
    for row in conn.exec_driver_sql("SELECT * FROM snapshots"):
        cid = row.content_id
        if row.kind == QUERY_KIND:
            discovery.read_query(conn, cid)
        elif row.kind == SELECTION_KIND:
            selections.read(conn, cid)
        else:
            SnapshotStore._verified_node(conn, cid, row)
    for (name,) in conn.exec_driver_sql(
        "SELECT name FROM names JOIN snapshots USING(content_id) WHERE kind!=?",
        (RETIRED_KIND,),
    ):
        SnapshotStore.resolve_name(conn, name)


def _fingerprint(conn, *, survivors: bool) -> bytes:
    """Compare actual survivor rows before and after deletion, including history."""
    digest = sha256()
    for table, column, exclusion in (
        ("schema_info", None, None),
        ("snapshots", "content_id", "cleanup_remove"),
        ("snapshot_edges", "owner_id", "cleanup_remove"),
        ("candidate_occurrences", "content_id", "cleanup_remove"),
        ("snapshot_blocks", "digest", "cleanup_blocks"),
        ("names", "name", "cleanup_names"),
        ("search_bindings", "name", "cleanup_names"),
        ("campaign_runs", None, None),
        ("campaign_checkpoints", None, None),
    ):
        where = ""
        if survivors and exclusion:
            where = f"WHERE {column} NOT IN (SELECT * FROM {exclusion})"
        digest.update(table.encode())
        for row in conn.exec_driver_sql(
            f"SELECT * FROM {table} {where} ORDER BY rowid"
        ):
            for value in row:
                data = value if isinstance(value, bytes) else repr(value).encode()
                digest.update(type(value).__name__.encode())
                digest.update(len(data).to_bytes(8, "big"))
                digest.update(data)
    return digest.digest()


def _scope(conn, names: tuple[str, ...]) -> None:
    """Limit eligibility to the explicitly requested roots and their dependencies."""
    sql = conn.exec_driver_sql
    sql("CREATE TEMP TABLE cleanup_names (name TEXT PRIMARY KEY)")
    if names:
        sql("INSERT INTO cleanup_names VALUES (?)", [(name,) for name in names])
    sql("CREATE TEMP TABLE cleanup_scope (cid TEXT PRIMARY KEY)")
    sql("""
        INSERT INTO cleanup_scope
        WITH RECURSIVE scope(cid) AS (
            SELECT content_id FROM names JOIN cleanup_names USING(name)
            UNION SELECT e.dependency_id FROM scope
                JOIN snapshot_edges e ON e.owner_id=scope.cid
        ) SELECT cid FROM scope
    """)
    # A boundary link can start at an unnamed result or an operation attempt.
    # Checkpoint diagnostics carry additional inputs beyond the first FK.
    sql("""
        CREATE TEMP TABLE cleanup_guards AS
        WITH refs(cid,kind,reference) AS (
            SELECT content_id,'name',name FROM names WHERE name NOT IN cleanup_names
            UNION ALL
            SELECT e.dependency_id,s.kind,coalesce(n.name,
                CASE WHEN s.kind='interface_candidate' THEN 'unnamed candidate occurrences'
                     ELSE e.owner_id END)
            FROM cleanup_scope target
            JOIN snapshot_edges e ON e.dependency_id=target.cid
            JOIN snapshots s ON s.content_id=e.owner_id
            LEFT JOIN names n ON n.content_id=e.owner_id
            WHERE e.owner_id NOT IN cleanup_scope
            UNION ALL SELECT campaign_id,'campaign_run',run_id FROM campaign_runs
            UNION ALL SELECT input_declaration_id,'checkpoint',run_id FROM campaign_checkpoints
            UNION ALL SELECT input_content_id,'checkpoint',run_id FROM campaign_checkpoints
            UNION ALL SELECT output_content_id,'checkpoint',run_id FROM campaign_checkpoints
            UNION ALL SELECT j.value,'checkpoint',c.run_id
                FROM campaign_checkpoints c, json_tree(c.diagnostics) j WHERE j.type='text'
        )
        SELECT refs.* FROM refs JOIN cleanup_scope USING(cid)
    """)
    # Match the implicit provenance links in history.scientific_graph. A
    # surviving exact candidate requires its original search. A retained
    # terminal interface also needs its relaxation and input structure.
    sql("CREATE TEMP TABLE cleanup_remove (content_id TEXT PRIMARY KEY)")
    sql("""
        INSERT INTO cleanup_remove
        WITH RECURSIVE keep(cid) AS (
            SELECT cid FROM cleanup_guards
            UNION SELECT e.dependency_id FROM keep k
                JOIN snapshot_edges e ON e.owner_id=k.cid
            UNION SELECT h.owner_id FROM keep k
                JOIN snapshot_edges m ON m.dependency_id=k.cid AND m.role='candidate'
                JOIN snapshot_edges h ON h.dependency_id=m.owner_id AND h.role='candidate_collection'
                WHERE h.owner_id IN cleanup_scope
            UNION SELECT t.owner_id FROM keep k
                JOIN snapshot_edges t ON t.dependency_id=k.cid AND t.role='terminal_interface'
                WHERE t.owner_id IN cleanup_scope
        ) SELECT cid FROM cleanup_scope EXCEPT SELECT cid FROM keep
    """)


def _exclusive_blocks(conn) -> None:
    """Only reclaim blocks used by removed records and no surviving record."""
    sql = conn.exec_driver_sql
    sql("CREATE TEMP TABLE cleanup_blocks (digest BLOB PRIMARY KEY)")
    sql("""
        INSERT INTO cleanup_blocks
        SELECT recipe FROM candidate_occurrences JOIN cleanup_remove USING(content_id)
        UNION SELECT surfaces FROM candidate_occurrences JOIN cleanup_remove USING(content_id)
        EXCEPT SELECT recipe FROM candidate_occurrences WHERE content_id NOT IN cleanup_remove
        EXCEPT SELECT surfaces FROM candidate_occurrences WHERE content_id NOT IN cleanup_remove
    """)
    # Population references live in compact manifests, outside SQLite's FKs.
    for remove in (1, 0):
        for row in sql(
            """
            SELECT kind,payload FROM snapshots WHERE kind IN (?,?)
                AND (content_id IN cleanup_remove)=?
        """,
            (compact.SEARCH, compact.COLLECTION, remove),
        ):
            refs = [(key,) for key in compact.population_blocks(row.kind, row.payload)]
            if refs:
                sql(
                    "INSERT OR IGNORE INTO cleanup_blocks VALUES (?)"
                    if remove
                    else "DELETE FROM cleanup_blocks WHERE digest=?",
                    refs,
                )


def _plan(store: SnapshotStore, conn, names: tuple[str, ...]) -> CleanupPreview:
    sql = conn.exec_driver_sql
    for name in names:
        SnapshotStore.resolve_name(conn, name)
    _scope(conn, names)
    _exclusive_blocks(conn)
    blocked = tuple(
        sql("""
        SELECT name FROM names JOIN cleanup_names USING(name)
        WHERE content_id NOT IN cleanup_remove ORDER BY name
    """).scalars()
    )
    protected = tuple(
        ProtectedReference(*row)
        for row in sql("""
        SELECT kind,reference,count(DISTINCT cid) FROM cleanup_guards
        GROUP BY kind,reference ORDER BY 1,2
    """)
    )
    fingerprint = sha256(repr(names).encode() + _fingerprint(conn, survivors=False))
    return CleanupPreview(
        names,
        blocked,
        protected,
        () if blocked else _usage(conn, affected=True),
        _usage(conn),
        *_sizes(conn),
        _database(store),
        discovery.generation(conn),
        fingerprint.digest(),
    )


def preview(store: SnapshotStore, names) -> CleanupPreview:
    if isinstance(names, (str, bytes)):
        raise TypeError(
            "Pass a collection of exact names, for example names=['trial']."
        )
    targets = tuple(sorted({_validate_name(name) for name in names}))
    with store._reader() as conn:
        # The reader rolls back its transaction, including scratch tables.
        _audit(conn)
        return _plan(store, conn, targets)


def _remove(store: SnapshotStore, conn) -> None:
    """Remove only the reviewed closure. Keep a name reservation even for older writers."""
    sql = conn.exec_driver_sql
    retired = StoredSnapshot(RETIRED_KIND, {})
    marker = _normalize(retired)[2]
    store._write_snapshot_row(conn, store._tables, marker, retired, "{}")
    expected = _fingerprint(conn, survivors=True)
    sql("DELETE FROM search_bindings WHERE name IN cleanup_names")
    sql("UPDATE names SET content_id=? WHERE name IN cleanup_names", (marker,))
    sql("DELETE FROM snapshot_edges WHERE owner_id IN cleanup_remove")
    sql("DELETE FROM candidate_occurrences WHERE content_id IN cleanup_remove")
    # SQLite otherwise scans every surviving occurrence and checkpoint for
    # each deleted parent. Index only for this transaction, including v3
    # databases created before cleanup was available.
    indexes = []
    for table, columns in (
        (
            "campaign_checkpoints",
            ("input_declaration_id", "input_content_id", "output_content_id"),
        ),
        ("campaign_runs", ("campaign_id",)),
        ("candidate_occurrences", ("recipe", "surfaces")),
    ):
        if not sql(f"SELECT 1 FROM {table} LIMIT 1").first():
            continue
        for column in columns:
            index = f"cleanup_fk_{column}"
            sql(f"CREATE INDEX {index} ON {table}({column})")
            indexes.append(index)
    sql("DELETE FROM snapshots WHERE content_id IN cleanup_remove")
    sql("DELETE FROM snapshot_blocks WHERE digest IN cleanup_blocks")
    for index in indexes:
        sql(f"DROP INDEX {index}")
    _check_database(conn)
    if _fingerprint(conn, survivors=True) != expected:
        raise SnapshotSchemaError("Cleanup changed surviving project data.")
    for row in sql(
        "SELECT kind,payload FROM snapshots WHERE kind IN (?,?)",
        (compact.SEARCH, compact.COLLECTION),
    ):
        for key in compact.population_blocks(row.kind, row.payload):
            if not sql("SELECT 1 FROM snapshot_blocks WHERE digest=?", (key,)).first():
                raise SnapshotSchemaError(
                    "Cleanup removed a surviving population block."
                )


def _compact(store: SnapshotStore) -> None:
    # SQLite cannot VACUUM in a transaction. Changing the file in place keeps
    # other project handles on the same database and never replaces user files.
    with store._engine.connect().execution_options(
        isolation_level="AUTOCOMMIT"
    ) as conn:
        conn.exec_driver_sql("VACUUM")


def apply(store: SnapshotStore, plan: CleanupPreview) -> CleanupResult:
    from sqlalchemy.exc import SQLAlchemyError

    store.ensure_writable()
    if type(plan) is not CleanupPreview:
        raise TypeError("Confirm a preview returned by project.preview_cleanup().")
    if plan._database != _database(store):
        raise ValueError("Use the preview only in its originating project.")
    stale = "Stale cleanup preview. Review a new preview before applying cleanup."
    with store._writer() as conn:
        if discovery.generation(conn) != plan._generation:
            raise ProjectPersistenceError(stale)
        # Recompute guards, block references and a fingerprint of all rows.
        # Identical bytes retain the preview's full per-node authentication.
        if conn.exec_driver_sql(
            "SELECT 1 FROM sqlite_master WHERE type='trigger'"
        ).first():
            raise SnapshotSchemaError(
                "Cannot safely clean a database with custom triggers."
            )
        try:
            current = _plan(store, conn, plan.names)
        except KeyError as exc:
            raise ProjectPersistenceError(stale) from exc
        if current != plan:
            raise ProjectPersistenceError(stale)
        if current.blocked:
            raise ProjectPersistenceError(
                f"Protected cleanup targets {current.blocked!r}. Review preview.protected."
            )
        if current.names:
            _remove(store, conn)
        epoch = conn.exec_driver_sql("PRAGMA user_version").scalar_one()
        conn.exec_driver_sql(f"PRAGMA user_version={(epoch + 1) % 2**31}")
        for table in ("guards", "scope", "remove", "blocks", "names"):
            conn.exec_driver_sql(f"DROP TABLE temp.cleanup_{table}")

    error = None
    try:
        _compact(store)
    except (SQLAlchemyError, OSError) as exc:
        error = (
            f"Cleanup committed. Compaction failed. Retry with an empty preview. {exc}"
        )
    try:
        with store._reader() as conn:
            after, _ = _sizes(conn)
    except (SQLAlchemyError, OSError, ProjectPersistenceError) as exc:
        after = None
        error = f"{error or 'Cleanup committed.'} Final size unavailable. {exc}"
    return CleanupResult(current.names, current.database_bytes, after, error)
