"""Optional SQLite store for canonical stored-snapshot envelopes."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from calm._version import get_version
from calm.keys._canonical_v2 import (
    CanonicalIdentityDomain,
    canonical_identity_digest_v2,
)
from calm.public.errors import ProjectPersistenceError
from calm.serialization.json import canonical_json, json_native

SCHEMA_ID = "calm.snapshot_project.v1"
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


def _sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def _create_tables(metadata: Any) -> dict[str, Any]:
    from sqlalchemy import (
        CheckConstraint,
        Column,
        ForeignKey,
        Integer,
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
        "campaign_runs": campaign_runs,
        "campaign_checkpoints": campaign_checkpoints,
    }


class SnapshotStore:
    """Transactional six-table snapshot store; no scientific codecs are implied."""

    def __init__(self, path: str | Path, *, busy_timeout_ms: int = 5000, read_only: bool = False):
        try:
            from sqlalchemy import create_engine, event
        except ImportError as exc:
            raise ImportError(
                "CALM snapshot storage requires SQLAlchemy. Install with "
                '`python -m pip install "calm[project]"`.'
            ) from exc

        self.path = Path(path).resolve()
        if busy_timeout_ms < 0:
            raise ValueError("busy_timeout_ms must be nonnegative.")
        if not read_only:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        existing_nonempty = self.path.exists() and self.path.stat().st_size > 0
        initialized = self._validate_existing_readonly(existing_nonempty)
        if read_only and not initialized:
            raise SnapshotSchemaError(f"No initialized snapshot database at {self.path}.")
        self._tables = _create_tables(None)
        self._metadata = self._tables["schema_info"].metadata
        url = _sqlite_url(self.path)
        if read_only:
            url = f"sqlite:///{self.path.as_uri()}?mode=ro&uri=true"
        self._engine = create_engine(url, connect_args={"timeout": busy_timeout_ms / 1000.0})
        event.listen(self._engine, "connect", self._enable_foreign_keys)
        try:
            if not initialized:
                with self._engine.begin() as connection:
                    self._metadata.create_all(connection)
                    connection.execute(
                        self._tables["schema_info"].insert().values(
                            singleton=1,
                            schema_id=SCHEMA_ID,
                            writer_version=get_version(),
                        )
                    )
            else:
                self._validate_constraints()
            self._validate_open()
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
            # Inspect persistent contents without replaying a legacy WAL or
            # journaling state into the original database on open.
            connection = sqlite3.connect(":memory:")
            try:
                source = sqlite3.connect(f"{self.path.as_uri()}?mode=ro", uri=True)
                try:
                    source.backup(connection)
                finally:
                    source.close()
                tables = {
                    row[0] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                    )
                }
                if not tables:
                    return False
                # Historical project tables may coexist but are never
                # reinterpreted as snapshot content or modified by this store.
                if "schema_version" in tables:
                    raise SnapshotSchemaError(
                        "Legacy CALM project database is not a snapshot store; refusing to modify it."
                    )
                if tables != set(_TABLE_NAMES):
                    raise SnapshotSchemaError(
                        "Existing SQLite database is not a calm.snapshot_project.v1 store; refusing to modify it."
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
                foreign_key_violations = connection.execute("PRAGMA foreign_key_check").fetchall()
                if foreign_key_violations:
                    raise SnapshotSchemaError("Snapshot database contains foreign-key violations.")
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
            "campaign_runs": ["run_id"],
            "campaign_checkpoints": ["run_id", "case_ordinal", "stage", "item_ordinal"],
        }
        expected_foreign_keys = {
            "snapshot_edges": {("owner_id", "snapshots", "content_id"), ("dependency_id", "snapshots", "content_id")},
            "names": {("content_id", "snapshots", "content_id")},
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
            raise SnapshotSchemaError("Snapshot database does not have the exact six-table schema.")
        actual = {
            name: {column["name"] for column in inspector.get_columns(name)}
            for name in _TABLE_NAMES
        }
        for name, columns in _REQUIRED_COLUMNS.items():
            if not columns <= actual[name]:
                raise SnapshotSchemaError(f"Snapshot table {name!r} is structurally incomplete.")
        with self._engine.connect() as connection:
            row = connection.execute(
                text("SELECT schema_id FROM schema_info WHERE singleton=1")
            ).first()
            marker_count = connection.execute(
                text("SELECT count(*) FROM schema_info")
            ).scalar_one()
            if row is None or row[0] != SCHEMA_ID or marker_count != 1:
                raise SnapshotSchemaError("Snapshot schema marker is missing or incompatible.")
            fk = connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one()
            if fk != 1:
                raise SnapshotSchemaError("SQLite foreign-key enforcement is not enabled.")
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

    def write_snapshot(self, snapshot: StoredSnapshot, *, name: str | None = None) -> str:
        """Atomically insert a snapshot closure and optionally bind one exact name."""
        self._ensure_open()
        from sqlalchemy import select

        if name is not None:
            _validate_name(name)
        payload, dependencies, content_id = _normalize(snapshot)
        json_payload = canonical_json(payload)
        t = self._tables
        # Deduplicate closures by content; caller supplies dependencies by ID.
        with self._engine.begin() as connection:
            self._write_snapshot_row(connection, t, content_id, snapshot, json_payload)
            for role, ordinal, dependency_id in dependencies:
                if dependency_id == content_id:
                    raise ProjectPersistenceError("Snapshot dependency graph cannot contain a self-cycle.")
                if connection.execute(
                    t["snapshots"].select().where(t["snapshots"].c.content_id == dependency_id)
                ).first() is None:
                    raise ProjectPersistenceError(f"Missing dependency snapshot {dependency_id!r}.")
                edge_table = t["snapshot_edges"]
                edge = connection.execute(
                    edge_table.select().where(
                        edge_table.c.owner_id == content_id,
                        edge_table.c.role == role,
                        edge_table.c.ordinal == ordinal,
                    )
                ).first()
                if edge is None:
                    connection.execute(
                        edge_table.insert().values(
                            owner_id=content_id,
                            dependency_id=dependency_id,
                            role=role,
                            ordinal=ordinal,
                        )
                    )
                elif edge.dependency_id != dependency_id:
                    raise ProjectPersistenceError(
                        "Stored snapshot dependency edge conflicts with its content fingerprint."
                    )
            stored_edges = tuple(
                connection.execute(
                    t["snapshot_edges"].select()
                    .where(t["snapshot_edges"].c.owner_id == content_id)
                    .order_by(t["snapshot_edges"].c.role, t["snapshot_edges"].c.ordinal)
                ).all()
            )
            if tuple((edge.role, edge.ordinal, edge.dependency_id) for edge in stored_edges) != dependencies:
                raise ProjectPersistenceError(
                    "Stored snapshot dependency edges do not match its content fingerprint."
                )
            if name is not None:
                existing = connection.execute(
                    select(t["names"].c.content_id, t["snapshots"].c.kind)
                    .select_from(t["names"].join(
                        t["snapshots"],
                        t["names"].c.content_id == t["snapshots"].c.content_id,
                    ))
                    .where(t["names"].c.name == name)
                ).first()
                if existing is not None:
                    if existing.content_id != content_id:
                        raise ProjectPersistenceError(
                            f"Name {name!r} is already bound to different snapshot content."
                        )
                    if existing.kind != snapshot.kind:
                        raise ProjectPersistenceError(
                            f"Name {name!r} is already bound to a different snapshot kind."
                        )
                if existing is None:
                    connection.execute(t["names"].insert().values(name=name, content_id=content_id))
        return content_id

    @staticmethod
    def _write_snapshot_row(connection: Any, tables: dict[str, Any], content_id: str, snapshot: StoredSnapshot, payload: str) -> None:
        from sqlalchemy import select

        snapshots = tables["snapshots"]
        row = connection.execute(
            select(snapshots).where(snapshots.c.content_id == content_id)
        ).first()
        if row is None:
            connection.execute(
                snapshots.insert().values(
                    content_id=content_id,
                    kind=snapshot.kind,
                    codec_version=CODEC_VERSION,
                    scientific_id=snapshot.scientific_id,
                    payload=payload,
                )
            )
        elif (
            row.kind != snapshot.kind
            or row.codec_version != CODEC_VERSION
            or row.scientific_id != snapshot.scientific_id
            or row.payload != payload
        ):
            raise ProjectPersistenceError(f"Snapshot content-ID collision for {content_id!r}.")

    def read_snapshot(self, content_id_or_name: str) -> dict[str, Any]:
        """Return one validated stored snapshot, with its ordered direct edges."""
        self._ensure_open()
        if not isinstance(content_id_or_name, str):
            raise TypeError("Snapshot name or content ID must be a string.")
        from sqlalchemy import select

        t = self._tables
        with self._engine.connect() as connection:
            with connection.begin():
                name_row = connection.execute(
                    select(t["names"].c.content_id).where(t["names"].c.name == content_id_or_name)
                ).first()
                content_id = name_row[0] if name_row else content_id_or_name
                row = connection.execute(
                    select(t["snapshots"]).where(t["snapshots"].c.content_id == content_id)
                ).first()
                if row is None:
                    raise KeyError(content_id_or_name)
                memo: dict[str, dict[str, Any]] = {}
                visiting: set[str] = set()

                def validate_node(node_id: str) -> dict[str, Any]:
                    if node_id in memo:
                        return memo[node_id]
                    if node_id in visiting:
                        raise SnapshotSchemaError("Stored snapshot dependency graph contains a cycle.")
                    visiting.add(node_id)
                    node = connection.execute(
                        select(t["snapshots"]).where(t["snapshots"].c.content_id == node_id)
                    ).first()
                    if node is None:
                        raise SnapshotSchemaError(f"Stored dependency {node_id!r} is missing.")
                    try:
                        payload = json.loads(
                            node.payload,
                            object_pairs_hook=_strict_object,
                            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
                        )
                        payload = json_native(payload, path="$.payload")
                    except Exception as exc:
                        raise SnapshotSchemaError(f"Stored snapshot {node_id!r} has invalid JSON payload: {exc}") from exc
                    edges = connection.execute(
                        select(t["snapshot_edges"])
                        .where(t["snapshot_edges"].c.owner_id == node_id)
                        .order_by(t["snapshot_edges"].c.role, t["snapshot_edges"].c.ordinal)
                    ).all()
                    dependencies = tuple(
                        (edge.role, edge.ordinal, edge.dependency_id) for edge in edges
                    )
                    try:
                        snapshot = StoredSnapshot(
                            kind=node.kind,
                            codec_version=node.codec_version,
                            scientific_id=node.scientific_id,
                            payload=payload,
                            dependencies=dependencies,
                        )
                        _payload, _deps, computed_id = _normalize(snapshot)
                    except Exception as exc:
                        raise SnapshotSchemaError(f"Stored snapshot {node_id!r} is invalid: {exc}") from exc
                    if computed_id != node_id:
                        raise SnapshotSchemaError(f"Stored snapshot {node_id!r} failed its content fingerprint.")
                    result = {
                        "content_id": node_id,
                        "kind": node.kind,
                        "codec_version": node.codec_version,
                        "scientific_id": node.scientific_id,
                        "payload": payload,
                        "dependencies": dependencies,
                    }
                    for _role, _ordinal, dependency_id in dependencies:
                        validate_node(dependency_id)
                    visiting.remove(node_id)
                    memo[node_id] = result
                    return result

                record = validate_node(content_id)
                record["graph"] = memo
                return record

    def write_snapshot_graph(
        self, snapshots: tuple[StoredSnapshot, ...], *, root_content_id: str, name: str | None = None
    ) -> str:
        """Atomically write a complete pre-encoded dependency closure and root name."""
        self._ensure_open()
        from sqlalchemy import select

        if not snapshots:
            raise ValueError("Snapshot graph must contain at least its root snapshot.")
        normalized = { _normalize(item)[2]: item for item in snapshots }
        if root_content_id not in normalized:
            raise ValueError("Root content ID is missing from snapshot graph.")
        if name is not None:
            _validate_name(name)
        t = self._tables
        ids: set[str] = set()
        ordered_ids: list[str] = []

        def visit(content_id: str, active: set[str]) -> None:
            if content_id in active:
                raise ProjectPersistenceError("Snapshot dependency graph contains a cycle.")
            if content_id in ids:
                return
            snapshot = normalized.get(content_id)
            if snapshot is None:
                raise ProjectPersistenceError(f"Snapshot dependency {content_id!r} is not in the supplied graph.")
            active.add(content_id)
            _, dependencies, computed = _normalize(snapshot)
            if computed != content_id:
                raise ProjectPersistenceError("Snapshot graph content ID is inconsistent.")
            for _role, _ordinal, dependency_id in dependencies:
                visit(dependency_id, active)
            active.remove(content_id)
            ids.add(content_id)
            ordered_ids.append(content_id)

        visit(root_content_id, set())
        with self._engine.begin() as connection:
            # Insert the complete node set before its foreign-keyed edges.
            for content_id in ordered_ids:
                snapshot = normalized[content_id]
                payload, dependencies, _ = _normalize(snapshot)
                self._write_snapshot_row(
                    connection, t, content_id, snapshot, canonical_json(payload)
                )
            for content_id in ordered_ids:
                snapshot = normalized[content_id]
                _payload, dependencies, _ = _normalize(snapshot)
                edge_table = t["snapshot_edges"]
                existing_edges = connection.execute(
                    edge_table.select().where(edge_table.c.owner_id == content_id)
                ).all()
                actual = {(edge.role, edge.ordinal): edge.dependency_id for edge in existing_edges}
                expected = {(role, ordinal): dependency for role, ordinal, dependency in dependencies}
                if actual and actual != expected:
                    raise ProjectPersistenceError("Existing stored edges conflict with snapshot graph.")
                for role, ordinal, dependency_id in dependencies:
                    if not actual:
                        connection.execute(edge_table.insert().values(
                            owner_id=content_id, role=role, ordinal=ordinal,
                            dependency_id=dependency_id,
                        ))
            if name is not None:
                existing = connection.execute(
                    select(t["names"].c.content_id)
                    .where(t["names"].c.name == name)
                ).first()
                if existing is not None and existing.content_id != root_content_id:
                    raise SnapshotNameConflictError(f"Name {name!r} is already bound to different snapshot content.")
                if existing is None:
                    connection.execute(t["names"].insert().values(name=name, content_id=root_content_id))
        return root_content_id

    def names(self) -> tuple[str, ...]:
        self._ensure_open()
        from sqlalchemy import select

        with self._engine.connect() as connection:
            return tuple(connection.execute(select(self._tables["names"].c.name).order_by(self._tables["names"].c.name)).scalars())

    def bind_existing_snapshot_name(self, content_id: str, name: str) -> None:
        """Atomically bind a new exact name to an existing immutable snapshot."""
        self._ensure_open()
        _validate_name(name)
        from sqlalchemy import select

        with self._engine.begin() as connection:
            exists = connection.execute(
                select(self._tables["snapshots"].c.content_id).where(
                    self._tables["snapshots"].c.content_id == content_id
                )
            ).first()
            if exists is None:
                raise ProjectPersistenceError("Cannot name an unstored snapshot content ID.")
            previous = connection.execute(
                select(self._tables["names"].c.content_id).where(self._tables["names"].c.name == name)
            ).first()
            if previous is not None and previous.content_id != content_id:
                raise ProjectPersistenceError(f"Name {name!r} is already bound to different snapshot content.")
            if previous is None:
                connection.execute(self._tables["names"].insert().values(name=name, content_id=content_id))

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
            with self._engine.begin() as connection:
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
            with self._engine.begin() as connection:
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
        with self._engine.begin() as connection:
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
            with self._engine.begin() as connection:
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
    "schema_info", "snapshots", "snapshot_edges", "names", "campaign_runs", "campaign_checkpoints"
)
_REQUIRED_COLUMNS = {
    "schema_info": {"singleton", "schema_id", "writer_version"},
    "snapshots": {"content_id", "kind", "codec_version", "scientific_id", "payload"},
    "snapshot_edges": {"owner_id", "dependency_id", "role", "ordinal"},
    "names": {"name", "content_id"},
    "campaign_runs": {"run_id", "campaign_id", "attempt", "started_at", "ended_at", "status"},
    "campaign_checkpoints": {"run_id", "case_ordinal", "stage", "item_ordinal", "status", "input_declaration_id", "input_content_id", "output_content_id", "diagnostics"},
}


def open_snapshot_store(path: str | Path, *, busy_timeout_ms: int = 5000, read_only: bool = False) -> SnapshotStore:
    """Open or initialize a snapshot store without touching incompatible files."""
    return SnapshotStore(path, busy_timeout_ms=busy_timeout_ms, read_only=read_only)
