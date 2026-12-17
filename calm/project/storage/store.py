"""Optional SQLite store for canonical stored-snapshot envelopes."""

from __future__ import annotations

import json
import math
import re
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Mapping

from calm._version import get_version
from calm.keys._canonical_v2 import (
    CanonicalIdentityDomain,
    canonical_identity_digest_v2,
)
from calm.exceptions import ProjectPersistenceError
from calm.calculators.potential import Potential
from calm.calculators.spec import CalculatorSpec
from calm.project.scope import ProjectScope
from calm.project.storage import compact
from calm.serialization.json import canonical_json, json_native

SCHEMA_ID = "calm.snapshot_project.v3"
QUERY_KIND = "query_definition"
SELECTION_KIND = "selection_snapshot"
RETIRED_KIND = "retired_name"
SNAPSHOT_SCHEMA = "calm.stored_snapshot"
SNAPSHOT_VERSION = 1
CODEC_VERSION = 1
_CONTENT_ID = re.compile(r"snapshot:v1:[0-9a-f]{64}\Z")


def _finite_json(value: Any, *, path: str = "$") -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"JSON value at {path} must be finite.")
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise TypeError(f"JSON mapping keys at {path} must be strings.")
        return {key: _finite_json(item, path=f"{path}.{key}") for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_finite_json(item, path=f"{path}[{index}]") for index, item in enumerate(value)]
    return json_native(value, path=path)


class SnapshotNameConflictError(ProjectPersistenceError):
    """An immutable name already refers to different snapshot content."""


class SnapshotSchemaError(ProjectPersistenceError):
    """Existing SQLite content is not a supported snapshot project."""


@dataclass(frozen=True, slots=True)
class StoredSnapshot:
    """Synthetic or typed snapshot envelope accepted by the storage foundation."""

    kind: str
    payload: Mapping[str, Any]
    scientific_id: str | None = None
    codec_version: int = CODEC_VERSION
    dependencies: tuple[tuple[str, int, str], ...] = ()


def _scope_binding(kind: str, name: str, cid: str) -> bytes:
    """Keep the existing query domain and distinguish named membership snapshots."""
    domain = "calm.query.binding" if kind == QUERY_KIND else "calm.selection.binding"
    return sha256(canonical_json([domain, 1, name, cid]).encode()).digest()


def _validate_name(name: str) -> str:
    if not isinstance(name, str) or not name or name != name.strip() or "\x00" in name:
        raise ValueError("Snapshot name must be non-empty UTF-8 without outer whitespace or NUL.")
    name.encode("utf-8", errors="strict")
    return name


def _normalize(snapshot: StoredSnapshot) -> tuple[dict[str, Any], tuple[tuple[str, int, str], ...], str]:
    if not isinstance(snapshot, StoredSnapshot):
        raise TypeError("snapshot must be a StoredSnapshot envelope.")
    if not isinstance(snapshot.kind, str) or not snapshot.kind.strip():
        raise ValueError("Snapshot kind must be a non-empty string.")
    if isinstance(snapshot.codec_version, bool) or snapshot.codec_version != CODEC_VERSION:
        raise ValueError(f"Unsupported snapshot codec version {snapshot.codec_version!r}.")
    payload = json_native(snapshot.payload, path="$.payload")
    if not isinstance(payload, dict):
        raise TypeError("Snapshot payload must be a JSON object.")
    if snapshot.scientific_id is not None and (
        not isinstance(snapshot.scientific_id, str) or not snapshot.scientific_id
    ):
        raise ValueError("scientific_id must be a non-empty string or None.")
    ordered: list[tuple[str, int, str]] = []
    seen: set[tuple[str, int]] = set()
    for dependency in snapshot.dependencies:
        if not isinstance(dependency, (tuple, list)) or len(dependency) != 3:
            raise ValueError("Dependencies must be (role, ordinal, content_id) triples.")
        role, ordinal, content_id = dependency
        if not isinstance(role, str) or not role or role != role.strip() or "\x00" in role:
            raise ValueError("Dependency role must be a non-empty exact string.")
        if isinstance(ordinal, bool) or not isinstance(ordinal, int) or ordinal < 0:
            raise ValueError("Dependency ordinal must be a nonnegative integer.")
        if not isinstance(content_id, str) or not _CONTENT_ID.fullmatch(content_id):
            raise ValueError("Dependency content ID is malformed.")
        key = (role, ordinal)
        if key in seen:
            raise ValueError(f"Duplicate dependency role/ordinal {key!r}.")
        seen.add(key)
        ordered.append((role, ordinal, content_id))
    dependencies = tuple(sorted(ordered, key=lambda item: (item[0], item[1])))
    envelope = {
        "schema": SNAPSHOT_SCHEMA,
        "version": SNAPSHOT_VERSION,
        "kind": snapshot.kind,
        "codec_version": CODEC_VERSION,
        "scientific_id": snapshot.scientific_id,
        "payload": payload,
        "dependencies": dependencies,
    }
    digest = canonical_identity_digest_v2(
        envelope, domain=CanonicalIdentityDomain.CONTENT_FINGERPRINT
    )
    return payload, dependencies, f"snapshot:v1:{digest}"


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}.")
        result[key] = value
    return result


def _create_tables(metadata: Any) -> dict[str, Any]:
    from sqlalchemy import (
        CheckConstraint,
        Column,
        ForeignKey,
        Integer,
        Index,
        Float,
        LargeBinary,
        MetaData,
        String,
        Table,
        Text,
        UniqueConstraint,
    )

    if metadata is None:
        metadata = MetaData()
    schema_info = Table(
        "schema_info", metadata,
        Column("singleton", Integer, primary_key=True),
        Column("schema_id", String, nullable=False),
        Column("writer_version", String, nullable=False),
        Column("project_scope", Text, nullable=False),
        Column("scope_digest", String, nullable=False),
        CheckConstraint("singleton = 1", name="ck_schema_info_singleton"),
    )
    snapshots = Table(
        "snapshots", metadata,
        Column("content_id", String, primary_key=True),
        Column("kind", String, nullable=False),
        Column("codec_version", Integer, nullable=False),
        Column("scientific_id", String, nullable=True),
        Column("payload", Text, nullable=False),
    )
    snapshot_edges = Table(
        "snapshot_edges", metadata,
        Column("owner_id", String, ForeignKey("snapshots.content_id"), primary_key=True),
        Column("role", String, primary_key=True),
        Column("ordinal", Integer, primary_key=True),
        Column("dependency_id", String, ForeignKey("snapshots.content_id"), nullable=False),
        CheckConstraint("ordinal >= 0", name="ck_snapshot_edges_ordinal"),
    )
    names = Table(
        "names", metadata,
        Column("name", String(collation="BINARY"), primary_key=True),
        Column("content_id", String, ForeignKey("snapshots.content_id"), nullable=False),
    )
    blocks = Table(
        "snapshot_blocks", metadata,
        Column("digest", LargeBinary, primary_key=True),
        Column("kind", String, nullable=False),
        Column("version", Integer, nullable=False),
        Column("data", LargeBinary, nullable=False),
    )
    occurrences = Table(
        "candidate_occurrences", metadata,
        Column("content_id", String, ForeignKey("snapshots.content_id"), primary_key=True),
        Column("recipe", LargeBinary, ForeignKey("snapshot_blocks.digest"), nullable=False),
        Column("surfaces", LargeBinary, ForeignKey("snapshot_blocks.digest"), nullable=False),
        Column("occurrence_id", String, nullable=False),
        Column("rank", Integer, nullable=False),
        Column("score", Float, nullable=False),
        Column("strain", Float, nullable=False),
        Column("orientation", String, nullable=False),
        Column("buildable", Integer, nullable=False),
    )
    bindings = Table(
        "search_bindings", metadata,
        Column("name", String, ForeignKey("names.name"), primary_key=True),
        Column("digest", LargeBinary, nullable=False),
    )
    Index("name_content", names.c.content_id)
    Index("snapshot_science", snapshots.c.scientific_id)
    Index("snapshot_attempts", snapshots.c.kind, sqlite_where=snapshots.c.kind == "operation_attempt")
    Index("snapshot_downstream", snapshot_edges.c.dependency_id)
    Index("candidate_strain", occurrences.c.strain)
    Index("candidate_orientation", occurrences.c.orientation)
    campaign_runs = Table(
        "campaign_runs", metadata,
        Column("run_id", String, primary_key=True),
        Column("campaign_id", String, ForeignKey("snapshots.content_id"), nullable=False),
        Column("attempt", Integer, nullable=False),
        Column("started_at", String, nullable=False),
        Column("ended_at", String, nullable=True),
        Column("status", String, nullable=False),
        CheckConstraint("attempt > 0", name="ck_campaign_runs_attempt"),
        UniqueConstraint("campaign_id", "attempt", name="uq_campaign_attempt"),
    )
    campaign_checkpoints = Table(
        "campaign_checkpoints", metadata,
        Column("run_id", String, ForeignKey("campaign_runs.run_id"), primary_key=True),
        Column("case_ordinal", Integer, primary_key=True),
        Column("stage", String, primary_key=True),
        Column("item_ordinal", Integer, primary_key=True),
        Column("status", String, nullable=False),
        Column("input_declaration_id", String, ForeignKey("snapshots.content_id"), nullable=True),
        Column("input_content_id", String, ForeignKey("snapshots.content_id"), nullable=True),
        Column("output_content_id", String, ForeignKey("snapshots.content_id"), nullable=True),
        Column("diagnostics", Text, nullable=False),
        CheckConstraint("case_ordinal >= 0", name="ck_campaign_case_ordinal"),
        CheckConstraint("item_ordinal >= 0", name="ck_campaign_item_ordinal"),
    )
    return {
        "schema_info": schema_info,
        "snapshots": snapshots,
        "snapshot_edges": snapshot_edges,
        "names": names,
        "snapshot_blocks": blocks,
        "candidate_occurrences": occurrences,
        "search_bindings": bindings,
        "campaign_runs": campaign_runs,
        "campaign_checkpoints": campaign_checkpoints,
    }


class SnapshotStore:
    """Transactional snapshot store with a versioned physical search codec."""

    def __init__(self, path: str | Path, *, busy_timeout_ms: int = 5000, read_only: bool = False, potential: Potential | CalculatorSpec | None = None):
        try:
            from sqlalchemy import create_engine, event
            from sqlalchemy.engine import URL
        except ImportError as exc:
            raise ImportError(
                "CALM snapshot storage requires SQLAlchemy. Install with "
                '`python -m pip install "calm[project]"`.'
            ) from exc

        database = Path(path)
        # A database file shared between directories would also have two
        # different journal and project lock paths.
        if database.is_symlink() or (database.is_file() and database.stat().st_nlink > 1):
            raise ProjectPersistenceError("Refusing to open a linked database file.")
        self.path = database.resolve()
        if type(busy_timeout_ms) is not int or not 0 <= busy_timeout_ms <= 2**31 - 1:
            raise ValueError("busy_timeout_ms must be a nonnegative 32-bit integer.")
        if type(read_only) is not bool:
            raise TypeError("read_only must be a boolean.")
        self.read_only = read_only
        self.busy_timeout_ms = busy_timeout_ms
        if not read_only:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        initialized = self._validate_existing_readonly(self.path.exists())
        if read_only and not initialized:
            raise SnapshotSchemaError(f"No initialized snapshot database at {self.path}.")
        if not initialized:
            self.scope = ProjectScope.create(potential)
        self._tables = _create_tables(None)
        self._metadata = self._tables["schema_info"].metadata
        # Keep filename characters out of SQLAlchemy's URL parser. SQLite
        # decodes the file URI exactly once in either mode.
        url = URL.create(
            "sqlite", database=self.path.as_uri(),
            query={"mode": "ro" if read_only else "rwc", "uri": "true"},
        )
        self._engine = create_engine(url, connect_args={"timeout": busy_timeout_ms / 1000.0})
        event.listen(self._engine, "connect", self._enable_foreign_keys)
        try:
            if not initialized:
                with self._engine.begin() as connection:
                    connection.exec_driver_sql("BEGIN IMMEDIATE")
                    self._metadata.create_all(connection)
                    connection.execute(
                        self._tables["schema_info"].insert().values(
                            singleton=1,
                            schema_id=SCHEMA_ID,
                            writer_version=get_version(),
                            project_scope=self.scope.declaration,
                            scope_digest=self.scope.digest,
                        )
                    )
            else:
                self._validate_constraints()
            self._validate_open()
            if initialized and potential is not None:
                self.scope.check_potential(potential)
        except Exception:
            self._engine.dispose()
            raise
        self._closed = False

    @staticmethod
    def _enable_foreign_keys(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def _validate_existing_readonly(self, existing: bool) -> bool:
        if not existing:
            return False
        import sqlite3

        try:
            # A plain mode=ro connection can create -wal and -shm files even
            # for an incompatible database. Inspect only the file's marker
            # and layout here. Recheck the live schema with normal locking
            # in _validate_open before accepting the handle.
            connection = sqlite3.connect(f"{self.path.as_uri()}?mode=ro&immutable=1", uri=True)
            try:
                connection.execute("PRAGMA query_only=ON")
                tables = {
                    row[0] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                    )
                }
                # Historical project tables may coexist but are never
                # reinterpreted as snapshot content or modified by this store.
                if "schema_version" in tables:
                    raise SnapshotSchemaError(
                        "Legacy CALM project database is not a snapshot store; refusing to modify it."
                    )
                if tables != set(_TABLE_NAMES):
                    raise SnapshotSchemaError(
                        "Existing SQLite database is not a calm.snapshot_project.v3 store; refusing to modify it."
                    )
                row = connection.execute(
                    "SELECT schema_id FROM schema_info WHERE singleton=1"
                ).fetchone()
                if row is None or row[0] != SCHEMA_ID:
                    raise SnapshotSchemaError(
                        f"Unsupported snapshot schema marker {None if row is None else row[0]!r}."
                    )
                required = {
                    name: {col[1] for col in connection.execute(f'PRAGMA table_info("{name}")')}
                    for name in _TABLE_NAMES
                }
                for name, columns in _REQUIRED_COLUMNS.items():
                    if not columns <= required[name]:
                        raise SnapshotSchemaError(f"Snapshot table {name!r} is structurally incomplete.")
                return True
            finally:
                connection.close()
        except SnapshotSchemaError:
            raise
        except Exception as exc:
            raise SnapshotSchemaError(f"Could not inspect existing snapshot database: {exc}") from exc

    def _validate_constraints(self) -> None:
        """Check existing schema constraints read-only before opening writes."""
        from sqlalchemy import inspect

        inspector = inspect(self._engine)
        expected_primary_keys = {
            "schema_info": ["singleton"],
            "snapshots": ["content_id"],
            "snapshot_edges": ["owner_id", "role", "ordinal"],
            "names": ["name"],
            "snapshot_blocks": ["digest"],
            "candidate_occurrences": ["content_id"],
            "search_bindings": ["name"],
            "campaign_runs": ["run_id"],
            "campaign_checkpoints": ["run_id", "case_ordinal", "stage", "item_ordinal"],
        }
        expected_foreign_keys = {
            "snapshot_edges": {("owner_id", "snapshots", "content_id"), ("dependency_id", "snapshots", "content_id")},
            "names": {("content_id", "snapshots", "content_id")},
            "candidate_occurrences": {
                ("content_id", "snapshots", "content_id"),
                ("recipe", "snapshot_blocks", "digest"),
                ("surfaces", "snapshot_blocks", "digest"),
            },
            "search_bindings": {("name", "names", "name")},
            "campaign_runs": {("campaign_id", "snapshots", "content_id")},
            "campaign_checkpoints": {
                ("run_id", "campaign_runs", "run_id"),
                ("input_declaration_id", "snapshots", "content_id"),
                ("input_content_id", "snapshots", "content_id"),
                ("output_content_id", "snapshots", "content_id"),
            },
        }
        for name, columns in expected_primary_keys.items():
            if inspector.get_pk_constraint(name).get("constrained_columns") != columns:
                raise SnapshotSchemaError(f"Snapshot table {name!r} has incompatible primary-key constraints.")
        for name, expected in expected_foreign_keys.items():
            found = {
                (fk["constrained_columns"][0], fk["referred_table"], fk["referred_columns"][0])
                for fk in inspector.get_foreign_keys(name)
                if len(fk["constrained_columns"]) == len(fk["referred_columns"]) == 1
            }
            if found != expected:
                raise SnapshotSchemaError(f"Snapshot table {name!r} has incompatible foreign-key constraints.")
        expected_checks = {
            "schema_info": {"ck_schema_info_singleton"},
            "snapshot_edges": {"ck_snapshot_edges_ordinal"},
            "campaign_runs": {"ck_campaign_runs_attempt"},
            "campaign_checkpoints": {"ck_campaign_case_ordinal", "ck_campaign_item_ordinal"},
        }
        for name, required in expected_checks.items():
            found = {check.get("name") for check in inspector.get_check_constraints(name)}
            if not required <= found:
                raise SnapshotSchemaError(f"Snapshot table {name!r} is missing required check constraints.")
        if not any(
            set(item["column_names"]) == {"campaign_id", "attempt"}
            for item in inspector.get_unique_constraints("campaign_runs")
        ):
            raise SnapshotSchemaError("Campaign run attempt uniqueness constraint is missing.")

    def _validate_open(self) -> None:
        from sqlalchemy import inspect, text

        inspector = inspect(self._engine)
        tables = set(inspector.get_table_names())
        if tables != set(_TABLE_NAMES):
            raise SnapshotSchemaError("Snapshot database does not have the expected v3 schema.")
        actual = {
            name: {column["name"] for column in inspector.get_columns(name)}
            for name in _TABLE_NAMES
        }
        for name, columns in _REQUIRED_COLUMNS.items():
            if not columns <= actual[name]:
                raise SnapshotSchemaError(f"Snapshot table {name!r} is structurally incomplete.")
        with self._engine.connect() as connection:
            row = connection.execute(
                text("SELECT schema_id,project_scope,scope_digest FROM schema_info WHERE singleton=1")
            ).first()
            marker_count = connection.execute(
                text("SELECT count(*) FROM schema_info")
            ).scalar_one()
            if row is None or row[0] != SCHEMA_ID or marker_count != 1:
                raise SnapshotSchemaError("Snapshot schema marker is missing or incompatible.")
            try:
                self.scope = ProjectScope.restore(row.project_scope, row.scope_digest)
            except Exception as exc:
                raise SnapshotSchemaError(f"Invalid project scope: {exc}") from exc
            fk = connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one()
            if fk != 1:
                raise SnapshotSchemaError("SQLite foreign-key enforcement is not enabled.")

    def check_integrity(self) -> None:
        """Explicitly scan SQLite pages and foreign keys independently of a local read."""
        self._ensure_open()
        with self._engine.connect() as connection:
            violations = connection.exec_driver_sql("PRAGMA foreign_key_check").all()
            if violations:
                raise SnapshotSchemaError("Snapshot database contains foreign-key violations.")
            integrity = connection.exec_driver_sql("PRAGMA integrity_check").scalars().all()
            if integrity != ["ok"]:
                raise SnapshotSchemaError("Snapshot database failed SQLite integrity_check.")

    def _ensure_open(self) -> None:
        if self._closed:
            raise ProjectPersistenceError("Snapshot store is closed.")

    @property
    def tables(self) -> tuple[str, ...]:
        return _TABLE_NAMES

    @property
    def closed(self) -> bool:
        return self._closed

    def contains_snapshot(self, content_id: str) -> bool:
        """Return whether a snapshot exists without loading its dependency graph."""
        self._ensure_open()
        from sqlalchemy import select

        with self._engine.connect() as connection:
            return connection.execute(
                select(self._tables["snapshots"].c.content_id).where(
                    self._tables["snapshots"].c.content_id == content_id
                )
            ).first() is not None

    def close(self) -> None:
        if not self._closed:
            self._engine.dispose()
            self._closed = True

    def __enter__(self) -> "SnapshotStore":
        self._ensure_open()
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def ensure_writable(self) -> None:
        self._ensure_open()
        if self.read_only:
            raise ProjectPersistenceError("This project is open read-only.")

    @contextmanager
    def _writer(self):
        """Reserve the writer before reading any state used to decide a write."""
        from sqlalchemy.exc import OperationalError

        self.ensure_writable()
        try:
            with self._engine.begin() as conn:
                conn.exec_driver_sql("BEGIN IMMEDIATE")
                marker = conn.exec_driver_sql(
                    "SELECT schema_id,project_scope,scope_digest FROM schema_info WHERE singleton=1"
                ).first()
                if marker != (SCHEMA_ID, self.scope.declaration, self.scope.digest):
                    raise SnapshotSchemaError("Project scope or database changed while open.")
                yield conn
        except OperationalError as exc:
            if "locked" in str(exc.orig) or "busy" in str(exc.orig):
                raise ProjectPersistenceError(
                    f"Project database locked by another connection (timeout {self.busy_timeout_ms} ms)."
                ) from exc
            raise

    def write_snapshot(self, snapshot: StoredSnapshot, *, name: str | None = None) -> str:
        """Insert a snapshot whose dependencies have already been stored."""
        self._ensure_open()
        if name is not None:
            _validate_name(name)
        payload, edges, cid = _normalize(snapshot)
        with self._writer() as conn:
            for _, _, child in edges:
                if child == cid or conn.exec_driver_sql(
                    "SELECT 1 FROM snapshots WHERE content_id=?", (child,)
                ).first() is None:
                    raise ProjectPersistenceError(f"Missing dependency snapshot {child!r}.")
            with self._publication(conn) as publish:
                publish(snapshot, payload, edges, cid)
            if name is not None:
                self._bind_name(conn, cid, name)
        return cid

    @staticmethod
    def _write_snapshot_row(connection: Any, tables: dict[str, Any], content_id: str,
                            snapshot: StoredSnapshot, payload: str | bytes) -> bool:
        """Write one non-batched snapshot and report whether it already existed."""
        snapshots = tables["snapshots"]
        row = connection.execute(
            snapshots.select().where(snapshots.c.content_id == content_id)
        ).first()
        if row is None:
            connection.execute(
                snapshots.insert().values(
                    content_id=content_id, kind=snapshot.kind,
                    codec_version=CODEC_VERSION, scientific_id=snapshot.scientific_id,
                    payload=payload,
                )
            )
        elif (
            row.kind != snapshot.kind or row.codec_version != CODEC_VERSION
            or row.scientific_id != snapshot.scientific_id
            or (not compact.same_payload(row.payload, payload)
                if isinstance(payload, bytes) else row.payload != payload)
        ):
            raise ProjectPersistenceError(f"Snapshot content-ID collision for {content_id!r}.")
        return row is not None

    @staticmethod
    def _bind_name(conn: Any, cid: str, name: str) -> None:
        kind = conn.exec_driver_sql(
            "SELECT kind FROM snapshots WHERE content_id=?", (cid,)
        ).scalar_one_or_none()
        if kind is None:
            raise ProjectPersistenceError("Cannot name an unstored snapshot content ID.")
        previous = conn.exec_driver_sql(
            "SELECT n.content_id,s.kind FROM names n JOIN snapshots s USING(content_id) WHERE name=?", (name,)
        ).first()
        if previous is not None:
            if previous.kind == RETIRED_KIND:
                raise SnapshotNameConflictError(f"Name {name!r} was retired by cleanup. Choose a new name.")
            if previous.content_id != cid:
                raise SnapshotNameConflictError(f"Name {name!r} is already bound to different snapshot content. Choose a new name.")
            if kind in (compact.SEARCH, QUERY_KIND, SELECTION_KIND):
                SnapshotStore.resolve_name(conn, name)
            return
        conn.exec_driver_sql("INSERT INTO names(name,content_id) VALUES (?,?)", (name, cid))
        if kind == compact.SEARCH:
            compact.bind(conn, name, cid)
        elif kind in (QUERY_KIND, SELECTION_KIND):
            conn.exec_driver_sql("INSERT INTO search_bindings(name,digest) VALUES (?,?)",
                                 (name, _scope_binding(kind, name, cid)))

    @contextmanager
    def _publication(self, conn: Any):
        """Accept normalized nodes in dependency order, flushing before each parent."""
        candidates = compact.CandidateBatch(conn)
        pending: dict[str, tuple] = {}
        reused: set[str] = set()

        def flush() -> None:
            if not pending:
                return
            candidates.flush()
            marks = ",".join("?" for _ in pending)
            # An existing parent with no surviving edges must not be silently repaired.
            existing: dict[str, list] = {cid: [] for cid in reused}
            for owner, role, ordinal, child in conn.exec_driver_sql(
                f"SELECT owner_id,role,ordinal,dependency_id FROM snapshot_edges "
                f"WHERE owner_id IN ({marks}) ORDER BY owner_id,role,ordinal", tuple(pending)
            ):
                existing.setdefault(owner, []).append((role, ordinal, child))
            batch = []
            sql = "INSERT INTO snapshot_edges(owner_id,role,ordinal,dependency_id) VALUES (?,?,?,?)"
            for owner, edges in pending.items():
                if owner in existing:
                    if tuple(existing[owner]) != edges:
                        raise ProjectPersistenceError("Existing stored edges conflict with snapshot graph.")
                    continue
                for edge in edges:
                    batch.append((owner, *edge))
                    if len(batch) == compact.WIDTH:
                        conn.exec_driver_sql(sql, batch)
                        batch = []
            if batch:
                conn.exec_driver_sql(sql, batch)
            pending.clear()
            reused.clear()

        def publish(snapshot: StoredSnapshot, body: dict, edges: tuple, cid: str) -> None:
            kind = snapshot.kind
            self.scope.check_node(kind, body)
            if kind == compact.CANDIDATE:
                candidates.add(cid, snapshot.scientific_id, snapshot.codec_version, body)
            else:
                flush()
                if kind in (compact.COLLECTION, compact.SEARCH):
                    payload = compact.encode_parent(conn, cid, kind, body, edges)
                else:
                    payload = canonical_json(body)
                if self._write_snapshot_row(conn, self._tables, cid, snapshot, payload):
                    reused.add(cid)
            pending[cid] = edges
            if len(pending) >= compact.WIDTH:
                flush()

        yield publish
        flush()

    def write_search(self, capture: Any, *, name: str) -> None:
        """Publish a validated scientific search without staging every candidate."""
        self._ensure_open()
        _validate_name(name)
        with self._writer() as conn:
            with self._publication(conn) as publish:
                root = capture(publish)
            self._bind_name(conn, root, name)

    @contextmanager
    def _reader(self):
        self._ensure_open()
        with self._engine.connect() as conn:
            # SQLite's legacy transaction mode does not begin on SELECT.
            conn.exec_driver_sql("BEGIN")
            yield conn

    @staticmethod
    def resolve_name(conn: Any, name: str, *, verify: bool = True) -> dict:
        return SnapshotStore.name_binding(conn, name, verify=verify)[0]

    @staticmethod
    def name_binding(conn: Any, name: str, *, verify: bool = True) -> tuple[dict, str]:
        """Resolve the exact target and its kind before choosing a decoder."""
        _validate_name(name)
        row = conn.exec_driver_sql(
            "SELECT s.content_id,s.kind,b.digest FROM names n JOIN snapshots s ON s.content_id=n.content_id "
            "LEFT JOIN search_bindings b ON b.name=n.name WHERE n.name=?", (name,)
        ).first()
        if row is None or row.kind == RETIRED_KIND:
            raise KeyError(name)
        if verify and row.kind in (QUERY_KIND, SELECTION_KIND):
            if row.digest != _scope_binding(row.kind, name, row.content_id):
                label = "query" if row.kind == QUERY_KIND else "selection"
                raise SnapshotSchemaError(f"Named {label} binding failed its integrity check.")
        elif verify and (row.kind == compact.SEARCH or row.digest is not None):
            try:
                compact.verify_binding(conn, name, row.content_id)
            except ValueError as exc:
                raise SnapshotSchemaError(str(exc)) from exc
        binding = dict(name=name, content_id=row.content_id, label=row.kind.replace("_", " ").title() + " · " + name)
        return binding, row.kind

    def read_named(self, name: str) -> dict:
        with self._reader() as conn:
            binding = self.resolve_name(conn, name)
            record = self._read_graph(conn, binding["content_id"])
            record["binding"] = binding
            return record

    def read_content(self, content_id: str) -> dict:
        """Resolve a frozen dependency without interpreting its ID as a user name."""
        with self._reader() as conn:
            return self._read_graph(conn, content_id)

    def read_snapshot(self, content_id_or_name: str) -> dict[str, Any]:
        """Validate every reachable node, including all ordered population chunks."""
        self._ensure_open()
        if not isinstance(content_id_or_name, str):
            raise TypeError("Snapshot name or content ID must be a string.")
        if _CONTENT_ID.fullmatch(content_id_or_name):
            return self.read_content(content_id_or_name)
        return self.read_named(content_id_or_name)

    def read_candidate(self, name: str, ordinal: int) -> dict[str, Any]:
        """Resolve only an exact saved search name and a zero-based retained ordinal."""
        self._ensure_open()
        _validate_name(name)
        if type(ordinal) is not int or ordinal < 0:
            raise ValueError("Candidate ordinal must be a nonnegative integer.")
        with self._reader() as conn:
            binding = self.resolve_name(conn, name, verify=False)
            return self.read_member(conn, binding, ordinal)

    @classmethod
    def read_member(cls, conn: Any, binding: dict, ordinal: int) -> dict:
        """Read one member of a named or campaign-produced search in this transaction."""
        name = binding.get("name")
        root = binding["content_id"]
        kind = conn.exec_driver_sql("SELECT kind FROM snapshots WHERE content_id=?", (root,)).scalar_one_or_none()
        if kind is None:
            raise SnapshotSchemaError("The selected search is missing from this project.")
        if kind != compact.SEARCH:
            raise TypeError(f"Saved name {name!r} is not an interface search.")
        try:
            cid, sid, surfaces, search = compact.member(conn, name, root, ordinal)
            record = cls._read_graph(conn, cid)
            record["binding"] = binding
            payload = record["payload"]
            origin = payload["origin"]
            if (
                record["kind"] != compact.CANDIDATE or record["scientific_id"] != sid
                or payload["scientific_id"] != sid or record["dependencies"] != surfaces
                or origin["ordinal"] != ordinal or origin["search_id"] != search["scientific_id"]
                or payload["search_request_id"] != search["search_request_id"]
                or origin["retained_count"] != search["member_count"]
                or origin["population_digest"] != search["admitted_population_digest"]
            ):
                raise ValueError("Candidate origin disagrees with its saved search.")
            return record
        except (SnapshotSchemaError, IndexError):
            raise
        except Exception as exc:
            raise SnapshotSchemaError(f"Invalid candidate membership: {exc}") from exc

    @staticmethod
    def _verified_node(conn: Any, cid: str, node: Any) -> dict[str, Any]:
        """Check a single stored envelope and its ordered edges without descending."""
        edges = tuple(tuple(edge) for edge in conn.exec_driver_sql(
            "SELECT role,ordinal,dependency_id FROM snapshot_edges "
            "WHERE owner_id=? ORDER BY role,ordinal", (cid,)
        ))
        try:
            if node.kind in (compact.CANDIDATE, compact.COLLECTION, compact.SEARCH):
                payload = compact.restore(conn, cid, node.kind, node.payload, edges)
            else:
                payload = json.loads(node.payload, object_pairs_hook=_strict_object)
        except Exception as exc:
            raise SnapshotSchemaError(
                f"Stored snapshot {cid!r} has invalid JSON or compact evidence: {exc}"
            ) from exc
        try:
            snapshot = StoredSnapshot(node.kind, payload, node.scientific_id, node.codec_version, edges)
            payload, _, computed = _normalize(snapshot)
        except Exception as exc:
            raise SnapshotSchemaError(f"Stored snapshot {cid!r} is invalid: {exc}") from exc
        if computed != cid:
            raise SnapshotSchemaError(f"Stored snapshot {cid!r} failed its content fingerprint.")
        return dict(content_id=cid, kind=node.kind, codec_version=node.codec_version,
                      scientific_id=node.scientific_id, payload=payload, dependencies=edges)

    @staticmethod
    def _read_graph(conn: Any, root: str) -> dict[str, Any]:
        memo: dict[str, dict[str, Any]] = {}
        visiting: set[str] = set()

        def validate_node(cid: str, *, metadata_only: bool = False) -> dict[str, Any]:
            if cid in memo:
                return memo[cid]
            if cid in visiting:
                raise SnapshotSchemaError("Stored snapshot dependency graph contains a cycle.")
            visiting.add(cid)
            node = conn.exec_driver_sql(
                "SELECT kind,codec_version,scientific_id,payload FROM snapshots WHERE content_id=?",
                (cid,),
            ).first()
            if node is None:
                if cid == root:
                    raise KeyError(cid)
                raise SnapshotSchemaError(f"Stored dependency {cid!r} is missing.")
            result = SnapshotStore._verified_node(conn, cid, node)
            edges = result["dependencies"]
            for role, _, child in edges:
                # Include the query definition for exports without visiting
                # past snapshots or an entire originating search population.
                selection = node.kind == SELECTION_KIND
                if metadata_only or (selection and role in ("source:previous", "source:search")):
                    continue
                validate_node(child, metadata_only=selection and role == "source:query")
            visiting.remove(cid)
            memo[cid] = result
            return result

        record = validate_node(root)
        record["graph"] = memo
        return record

    def write_snapshot_graph(
        self, snapshots: tuple[StoredSnapshot, ...], *, root_content_id: str, name: str | None = None,
    ) -> str:
        """Atomically write a complete pre-encoded dependency closure and root name."""
        self._ensure_open()

        if not snapshots:
            raise ValueError("Snapshot graph must contain at least its root snapshot.")
        # Capture the exact payload and ordered edges used for each fingerprint.
        # A frozen StoredSnapshot can still contain mutable nested values.
        prepared = {}
        for snapshot in snapshots:
            payload, dependencies, content_id = _normalize(snapshot)
            prepared[content_id] = snapshot, payload, dependencies
        if root_content_id not in prepared:
            raise ValueError("Root content ID is missing from snapshot graph.")
        if name is not None:
            _validate_name(name)
        ids: set[str] = set()
        ordered_ids: list[str] = []

        def visit(content_id: str, active: set[str]) -> None:
            if content_id in active:
                raise ProjectPersistenceError("Snapshot dependency graph contains a cycle.")
            if content_id in ids:
                return
            if content_id not in prepared:
                raise ProjectPersistenceError(f"Snapshot dependency {content_id!r} is not in the supplied graph.")
            active.add(content_id)
            _, _, dependencies = prepared[content_id]
            for _role, _ordinal, dependency_id in dependencies:
                visit(dependency_id, active)
            active.remove(content_id)
            ids.add(content_id)
            ordered_ids.append(content_id)

        visit(root_content_id, set())
        with self._writer() as conn:
            with self._publication(conn) as publish:
                for cid in ordered_ids:
                    publish(*prepared[cid], cid)
            if name is not None:
                self._bind_name(conn, root_content_id, name)
        return root_content_id

    def names(self) -> tuple[str, ...]:
        self._ensure_open()
        with self._engine.connect() as connection:
            return tuple(connection.exec_driver_sql(
                "SELECT name FROM names JOIN snapshots USING(content_id) WHERE kind!=? ORDER BY name",
                (RETIRED_KIND,),
            ).scalars())

    def bind_existing_snapshot_name(self, content_id: str, name: str) -> None:
        """Atomically bind a new exact name to an existing immutable snapshot."""
        self._ensure_open()
        _validate_name(name)
        with self._writer() as conn:
            self._bind_name(conn, content_id, name)

    def write_campaign_run(
        self,
        *,
        run_id: str,
        campaign_id: str,
        attempt: int,
        started_at: str,
        status: str,
        ended_at: str | None = None,
    ) -> None:
        """Write raw run-schema evidence only; no campaign execution is provided."""
        self._ensure_open()
        if (
            not isinstance(run_id, str)
            or not run_id
            or not isinstance(campaign_id, str)
            or not _CONTENT_ID.fullmatch(campaign_id)
            or not isinstance(started_at, str)
            or not started_at.strip()
            or not isinstance(status, str)
            or not status
        ):
            raise ValueError("Campaign run identifiers, start time, and status are required.")
        if isinstance(attempt, bool) or not isinstance(attempt, int) or attempt < 1:
            raise ValueError("Campaign attempt must be a positive integer.")
        table = self._tables["campaign_runs"]
        try:
            with self._writer() as connection:
                connection.execute(
                    table.insert().values(
                        run_id=run_id,
                        campaign_id=campaign_id,
                        attempt=attempt,
                        started_at=started_at,
                        ended_at=ended_at,
                        status=status,
                    )
                )
        except Exception as exc:
            raise ProjectPersistenceError(f"Could not insert campaign run row: {exc}") from exc

    def campaign_runs(self, campaign_id: str) -> tuple[dict[str, Any], ...]:
        """Return attempts for one declaration in ascending attempt order."""
        self._ensure_open()
        from sqlalchemy import select
        table = self._tables["campaign_runs"]
        with self._engine.connect() as connection:
            rows = connection.execute(select(table).where(table.c.campaign_id == campaign_id)
                                      .order_by(table.c.attempt)).all()
        return tuple(dict(row._mapping) for row in rows)

    def campaign_checkpoints(self, run_id: str) -> tuple[dict[str, Any], ...]:
        """Return the committed checkpoint rows for one attempt in stable order."""
        self._ensure_open()
        from sqlalchemy import select
        table = self._tables["campaign_checkpoints"]
        with self._engine.connect() as connection:
            rows = connection.execute(select(table).where(table.c.run_id == run_id)
                                      .order_by(table.c.case_ordinal, table.c.stage, table.c.item_ordinal)).all()
        values = []
        for row in rows:
            result = dict(row._mapping)
            result["diagnostics"] = json.loads(result["diagnostics"])
            values.append(result)
        return tuple(values)

    def campaign_checkpoints_by_stage(self, run_id: str, case_ordinal: int, stage: str) -> tuple[dict[str, Any], ...]:
        self._ensure_open()
        from sqlalchemy import select
        table = self._tables["campaign_checkpoints"]
        with self._engine.connect() as connection:
            rows = connection.execute(select(table).where(
                table.c.run_id == run_id,
                table.c.case_ordinal == case_ordinal,
                table.c.stage == stage,
            ).order_by(table.c.item_ordinal)).all()
        result = []
        for row in rows:
            value = dict(row._mapping)
            value["diagnostics"] = json.loads(value["diagnostics"])
            result.append(value)
        return tuple(result)

    def write_campaign_stage_checkpoint(
        self, *, run_id: str, case_ordinal: int, stage: str,
        checkpoints: tuple[dict[str, Any], ...],
    ) -> None:
        """Insert an ordered stage checkpoint batch in one transaction."""
        self._ensure_open()
        from sqlalchemy import select
        for row in checkpoints:
            if row.get("run_id") != run_id or row.get("case_ordinal") != case_ordinal or row.get("stage") != stage:
                raise ValueError("Stage checkpoint batch contains an inconsistent scope.")
        table = self._tables["campaign_checkpoints"]
        try:
            with self._writer() as connection:
                exists = connection.execute(select(table.c.run_id).where(
                    table.c.run_id == run_id, table.c.case_ordinal == case_ordinal,
                    table.c.stage == stage,
                )).first()
                if exists:
                    raise ProjectPersistenceError("Campaign stage checkpoint is already immutable.")
                for row in checkpoints:
                    connection.execute(table.insert().values(
                        run_id=run_id, case_ordinal=case_ordinal, stage=stage,
                        item_ordinal=row["item_ordinal"], status=row["status"],
                        input_declaration_id=row.get("input_declaration_id"),
                        input_content_id=row.get("input_content_id"),
                        output_content_id=row.get("output_content_id"),
                        diagnostics=canonical_json(_finite_json(row.get("diagnostics", {}))),
                    ))
        except ProjectPersistenceError:
            raise
        except Exception as exc:
            raise ProjectPersistenceError(f"Could not insert campaign stage checkpoint: {exc}") from exc

    def finish_campaign_run(self, *, run_id: str, status: str, ended_at: str) -> None:
        self._ensure_open()
        from sqlalchemy import update
        table = self._tables["campaign_runs"]
        with self._writer() as connection:
            result = connection.execute(update(table).where(table.c.run_id == run_id).values(
                status=status, ended_at=ended_at,
            ))
            if result.rowcount != 1:
                raise KeyError(run_id)

    def write_campaign_checkpoint(
        self,
        *,
        run_id: str,
        case_ordinal: int,
        stage: str,
        item_ordinal: int,
        status: str,
        diagnostics: Any,
        input_declaration_id: str | None = None,
        input_content_id: str | None = None,
        output_content_id: str | None = None,
    ) -> None:
        """Write one finite JSON checkpoint row without executing a workflow."""
        self._ensure_open()
        for label, value in (("case_ordinal", case_ordinal), ("item_ordinal", item_ordinal)):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{label} must be a nonnegative integer.")
        if not isinstance(run_id, str) or not run_id or not isinstance(stage, str) or not stage or not isinstance(status, str) or not status:
            raise ValueError("Checkpoint stage and status are required.")
        for label, content_id in (
            ("input_declaration_id", input_declaration_id),
            ("input_content_id", input_content_id),
            ("output_content_id", output_content_id),
        ):
            if content_id is not None and (
                not isinstance(content_id, str) or not _CONTENT_ID.fullmatch(content_id)
            ):
                raise ValueError(f"{label} must be a snapshot content ID or None.")
        diagnostics_json = canonical_json(_finite_json(diagnostics, path="$.diagnostics"))
        table = self._tables["campaign_checkpoints"]
        try:
            with self._writer() as connection:
                connection.execute(
                    table.insert().values(
                        run_id=run_id,
                        case_ordinal=case_ordinal,
                        stage=stage,
                        item_ordinal=item_ordinal,
                        status=status,
                        input_declaration_id=input_declaration_id,
                        input_content_id=input_content_id,
                        output_content_id=output_content_id,
                        diagnostics=diagnostics_json,
                    )
                )
        except Exception as exc:
            raise ProjectPersistenceError(f"Could not insert campaign checkpoint row: {exc}") from exc

_TABLE_NAMES = (
    "schema_info", "snapshots", "snapshot_edges", "names", "campaign_runs", "campaign_checkpoints",
    "snapshot_blocks", "candidate_occurrences", "search_bindings",
)
_REQUIRED_COLUMNS = {
    "schema_info": {"singleton", "schema_id", "writer_version", "project_scope", "scope_digest"},
    "snapshots": {"content_id", "kind", "codec_version", "scientific_id", "payload"},
    "snapshot_edges": {"owner_id", "dependency_id", "role", "ordinal"},
    "names": {"name", "content_id"},
    "snapshot_blocks": {"digest", "kind", "version", "data"},
    "candidate_occurrences": {"content_id", "recipe", "surfaces", "occurrence_id", "rank",
                              "score", "strain", "orientation", "buildable"},
    "search_bindings": {"name", "digest"},
    "campaign_runs": {"run_id", "campaign_id", "attempt", "started_at", "ended_at", "status"},
    "campaign_checkpoints": {"run_id", "case_ordinal", "stage", "item_ordinal", "status", "input_declaration_id", "input_content_id", "output_content_id", "diagnostics"},
}


def open_snapshot_store(path: str | Path, *, busy_timeout_ms: int = 5000, read_only: bool = False, potential: Potential | CalculatorSpec | None = None) -> SnapshotStore:
    """Open or initialize a snapshot store without touching incompatible files."""
    return SnapshotStore(path, busy_timeout_ms=busy_timeout_ms, read_only=read_only, potential=potential)
