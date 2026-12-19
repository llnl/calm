"""Disposable physical layouts over identical, already validated snapshot graphs."""

from __future__ import annotations

from contextlib import closing
from hashlib import sha256
import json
import sqlite3
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path

from calm.project.storage.codecs import decode_stored_record
from calm.project.storage.store import StoredSnapshot, _normalize

from . import evidence

LAYOUTS = ("snapshot", "shared", "blocks")
EXTRA_SCHEMA = """
CREATE TABLE parts(id INTEGER PRIMARY KEY, kind TEXT NOT NULL,
                   digest BLOB NOT NULL, data BLOB NOT NULL);
CREATE INDEX part_digest ON parts(digest);
CREATE TABLE occurrences(
    content_id TEXT PRIMARY KEY REFERENCES snapshots,
    recipe INTEGER NOT NULL REFERENCES parts,
    surfaces INTEGER NOT NULL REFERENCES parts,
    rank INTEGER NOT NULL, strain REAL NOT NULL, orientation TEXT NOT NULL
);
CREATE INDEX strain_filter ON occurrences(strain);
CREATE INDEX orientation_filter ON occurrences(orientation);
CREATE INDEX downstream ON snapshot_edges(dependency_id);
CREATE INDEX intrinsic ON snapshots(scientific_id);
"""
# The candidate codec fixes both rotation matrices and the strain pair at f8.
ARRAYS = {"rotation_a": [2, 2], "rotation_b": [2, 2], "principal_strains": [2]}
NUMBERS = struct.Struct("<10d")


def connect_readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def encode(value) -> str:
    # Real inputs have passed production validation. Synthetic rows use the same JSON encoding.
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def flat_reference(project, root: Path) -> Path:
    """Expand the small, validated CALM fixture for the original P01 replay inputs.

    Only the disposable reference uses flat JSON. The production control
    stays in its own project and is always reopened through CALM.
    """
    folder = root / "control.calm"
    folder.mkdir(exist_ok=True)
    target = folder / "calm.sqlite"
    target.touch(exist_ok=False)
    with (
        closing(connect_readonly(project.path / "calm.sqlite")) as source,
        closing(sqlite3.connect(target)) as dest,
        dest,
    ):
        # Keep the benchmark's original flat schema independent of the
        # permanent project scope added to production databases in v3.
        dest.execute("""CREATE TABLE schema_info (
            singleton INTEGER PRIMARY KEY CHECK (singleton=1),
            schema_id VARCHAR NOT NULL, writer_version VARCHAR NOT NULL
        )""")
        for (ddl,) in source.execute(
            "SELECT sql FROM sqlite_schema WHERE type='table' AND name IN "
            "('snapshots','snapshot_edges','names','campaign_runs','campaign_checkpoints')"
        ):
            dest.execute(ddl)
        dest.execute("PRAGMA foreign_keys=ON")
        dest.execute("INSERT INTO schema_info VALUES (1,'disposable.p01.flat','1')")
        seen = set()
        for name in project.names():
            record = project._store.read_snapshot(name)
            for cid, node in record["graph"].items():
                if cid in seen:
                    continue
                seen.add(cid)
                dest.execute(
                    "INSERT INTO snapshots VALUES (?,?,?,?,?)",
                    (
                        cid,
                        node["kind"],
                        node["codec_version"],
                        node["scientific_id"],
                        encode(node["payload"]),
                    ),
                )
                dest.executemany(
                    "INSERT INTO snapshot_edges VALUES (?,?,?,?)",
                    [(cid, *edge) for edge in node["dependencies"]],
                )
            dest.execute("INSERT INTO names VALUES (?,?)", (name, record["content_id"]))
    return target


def copy_schema(
    db: sqlite3.Connection, control: sqlite3.Connection, schema: str
) -> None:
    """Copy only DDL from the newly generated control."""
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=DELETE")
    db.execute("PRAGMA synchronous=FULL")
    for (ddl,) in control.execute(
        "SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY rowid"
    ):
        db.execute(ddl)
    _, _, version = control.execute("SELECT * FROM schema_info").fetchone()
    with db:
        db.execute("INSERT INTO schema_info VALUES (1,?,?)", (schema, version))


def initialize(
    db: sqlite3.Connection, control: sqlite3.Connection, layout: str
) -> None:
    if layout not in LAYOUTS:
        raise ValueError(layout)
    copy_schema(db, control, "disposable.p01.chunks.v1." + layout)
    db.executescript(evidence.SCHEMA)
    if layout != "snapshot":
        db.execute("CREATE INDEX chunk_digest ON population_chunks(digest)")
        db.executescript(EXTRA_SCHEMA)


def pack_recipe(recipe: dict) -> bytes:
    values = []
    for key, shape in ARRAYS.items():
        array = recipe.pop(key)
        if array["dtype"] != "<f8" or array["shape"] != shape:
            raise ValueError(f"Unexpected array format for {key}")
        values.extend(array["values"])
    return NUMBERS.pack(*values) + encode(recipe).encode()


def unpack_recipe(data: bytes) -> dict:
    values = iter(NUMBERS.unpack_from(data))
    recipe = json.loads(data[NUMBERS.size :])
    for key, shape in ARRAYS.items():
        recipe[key] = dict(
            dtype="<f8",
            shape=shape,
            values=[next(values) for _ in range(2 if len(shape) == 1 else 4)],
        )
    return recipe


def projection(recipe: dict, rank: int) -> tuple:
    return (
        rank,
        max(map(abs, recipe["principal_strains"]["values"])),
        encode([recipe["miller_a"], recipe["miller_b"]]),
    )


class Writer:
    """Stage one batch at a time in an empty disposable database."""

    def __init__(self, db: sqlite3.Connection, layout: str):
        self.db = db
        self.layout = layout
        self.seen: dict[tuple[str, bytes], int] = {}
        self.parts: list[tuple] = []
        self.occurrences: list[tuple] = []
        self.next_id = 1

    def intern(self, kind: str, data: bytes) -> int:
        key = kind, data
        if key in self.seen:
            return self.seen[key]
        # The digest narrows disk lookups. An exact byte comparison is still
        # required, including when the same recipe recurs in a later batch.
        digest = sha256(data).digest()
        for index, stored in self.db.execute(
            "SELECT id,data FROM parts WHERE digest=? AND kind=?", (digest, kind)
        ):
            if self.layout == "blocks":
                stored = zlib.decompress(stored)
            if data == stored:
                self.seen[key] = index
                return index
        index = self.next_id
        self.next_id += 1
        self.seen[key] = index
        stored = zlib.compress(data) if self.layout == "blocks" else data
        self.parts.append((index, kind, digest, stored))
        return index

    def candidate(self, cid: str, payload: dict) -> None:
        recipe = payload.pop("recipe")
        fields = projection(recipe, payload["rank"])
        # Source witnesses can change with bounds even for an identical match.
        source = recipe.pop("source_provenance")
        if not (
            encode(source)
            == encode(payload["origin"]["source_provenance"])
            == encode(payload["occurrence"].pop("source_witness"))
        ):
            raise ValueError("Inconsistent candidate source witnesses")
        payload["pareto"] = {
            k: recipe.pop(k) for k in list(recipe) if k.startswith("pareto_")
        }
        identity = recipe["identity_recipe"]
        surfaces = {
            k: identity.pop(k)
            for k in list(identity)
            if k.startswith(("surface_", "material_")) or k == "contact_roles"
        }
        surface_id = self.intern("surfaces", encode(surfaces).encode())
        data = (
            pack_recipe(recipe) if self.layout == "blocks" else encode(recipe).encode()
        )
        self.occurrences.append((cid, self.intern("recipe", data), surface_id, *fields))

    def row(
        self, cid: str, kind: str, version: int, sid: str | None, payload: dict
    ) -> tuple:
        """Consume one private JSON tree. Keep exact typed identity evidence intact."""
        if self.layout != "snapshot" and kind == "interface_candidate":
            self.candidate(cid, payload)
        data = encode(payload)
        if self.layout == "blocks":
            data = zlib.compress(data.encode())
        return cid, kind, version, sid, data

    def flush(self, nodes: list[tuple]) -> None:
        """Drain staged records without committing the surrounding transaction."""
        self.db.executemany("INSERT INTO snapshots VALUES (?,?,?,?,?)", nodes)
        if self.layout != "snapshot":
            self.db.executemany("INSERT INTO parts VALUES (?,?,?,?)", self.parts)
            self.db.executemany(
                "INSERT INTO occurrences VALUES (?,?,?,?,?,?)", self.occurrences
            )
        self.parts.clear()
        self.occurrences.clear()
        self.seen.clear()
        nodes.clear()


def one(db: sqlite3.Connection, sql: str, *params):
    row = db.execute(sql, params).fetchone()
    if row is None:
        raise ValueError("Missing snapshot, membership or evidence")
    return row


def membership_digest(db: sqlite3.Connection, name: str, ordinal: int) -> bytes:
    """Bind a named search's stored headers and one aligned page of ordered edges.

    The reference must come from an independently audited snapshot. Recomputing
    both sides on demand would accept a rewritten manifest. Use one SQLite read
    transaction for verification and subsequent materialization.
    """
    if not db.in_transaction:
        raise ValueError("Membership verification needs a consistent read transaction")
    if type(ordinal) is not int or ordinal < 0:
        raise ValueError("Expected a nonnegative candidate ordinal")
    root, sid, version, header, collection, csid, cversion, cheader = one(
        db,
        """
        SELECT r.content_id,r.scientific_id,r.codec_version,CAST(r.payload AS BLOB),
               c.content_id,c.scientific_id,c.codec_version,CAST(c.payload AS BLOB)
        FROM names n
        JOIN snapshots r ON r.content_id=n.content_id AND r.kind='interface_search_result'
        JOIN snapshot_edges e ON e.owner_id=r.content_id
            AND e.role='candidate_collection' AND e.ordinal=0
        JOIN snapshots c ON c.content_id=e.dependency_id AND c.kind='candidate_collection'
        WHERE n.name=?""",
        name,
    )
    width = evidence.CHUNK_SIZE
    start = ordinal // width * width
    edges = list(
        db.execute(
            """SELECT ordinal,dependency_id FROM snapshot_edges
           WHERE owner_id=? AND role='candidate' AND ordinal>=? AND ordinal<?
           ORDER BY ordinal""",
            (collection, start, start + width),
        )
    )
    binding = [
        "p01-membership-v1",
        name,
        root,
        sid,
        version,
        sha256(header).hexdigest(),
        collection,
        csid,
        cversion,
        sha256(cheader).hexdigest(),
        start,
        width,
        edges,
    ]
    return sha256(encode(binding).encode()).digest()


@dataclass
class Reader:
    db: sqlite3.Connection
    layout: str
    decompressed: int = 0
    nodes: int = 0
    candidates: int = 0

    def unpack(self, data):
        if self.layout == "blocks":
            data = zlib.decompress(data)
            self.decompressed += len(data)
        return data

    def part(self, index: int, kind: str):
        (data,) = one(
            self.db, "SELECT data FROM parts WHERE id=? AND kind=?", index, kind
        )
        raw = self.unpack(data)
        if kind == "recipe" and self.layout == "blocks":
            return unpack_recipe(raw)
        return json.loads(raw)

    def restore(self, cid: str, kind: str, payload: dict) -> None:
        if kind == "interface_candidate":
            recipe_id, surfaces_id, *fields = one(
                self.db,
                "SELECT recipe,surfaces,rank,strain,orientation FROM occurrences "
                "WHERE content_id=?",
                cid,
            )
            recipe = self.part(recipe_id, "recipe")
            recipe["identity_recipe"].update(self.part(surfaces_id, "surfaces"))
            recipe.update(payload.pop("pareto"))
            payload["recipe"] = recipe
            source = payload["origin"]["source_provenance"]
            recipe["source_provenance"] = payload["occurrence"]["source_witness"] = (
                source
            )
            if tuple(fields) != projection(recipe, payload["rank"]):
                raise ValueError("Stored projection disagrees with candidate")
        elif kind in evidence.FIELDS:
            evidence.restore(self, cid, kind, payload)

    def read_population_chunk(self, cid: str, field: str, index: int) -> list:
        """Check one zero-based slice against its parent's stored manifest."""
        kind, raw = one(
            self.db, "SELECT kind,payload FROM snapshots WHERE content_id=?", cid
        )
        if kind not in evidence.FIELDS:
            raise ValueError("Expected a search or collection snapshot")
        header = json.loads(self.unpack(raw))
        for role, parent, key in evidence.manifests(kind, header):
            if role == field:
                return evidence.checked_chunk(self, cid, role, parent[key], index)
        raise KeyError(field)

    def decode(self, root: str):
        """Validate just the requested closure with CALM's existing fingerprint and codecs."""
        graph = {}

        def visit(cid: str) -> None:
            if cid in graph:
                return
            kind, version, sid, raw = one(
                self.db,
                "SELECT kind,codec_version,scientific_id,payload FROM snapshots "
                "WHERE content_id=?",
                cid,
            )
            payload = json.loads(self.unpack(raw))
            if self.layout != "snapshot" or kind in evidence.FIELDS:
                self.restore(cid, kind, payload)
            edges = tuple(
                self.db.execute(
                    "SELECT role,ordinal,dependency_id FROM snapshot_edges WHERE owner_id=? "
                    "ORDER BY role,ordinal",
                    (cid,),
                )
            )
            snapshot = StoredSnapshot(kind, payload, sid, version, edges)
            if _normalize(snapshot)[2] != cid:
                raise ValueError(f"Changed snapshot fingerprint for {cid}")
            graph[cid] = dict(
                kind=kind,
                codec_version=version,
                scientific_id=sid,
                content_id=cid,
                payload=payload,
                dependencies=edges,
            )
            self.nodes += 1
            self.candidates += int(kind == "interface_candidate")
            for _, _, child in edges:
                visit(child)

        visit(root)
        return decode_stored_record(dict(content_id=root, graph=graph))

    def member_reference(self, name: str, ordinal: int) -> tuple[str, str, str]:
        """Check the membership edge against one retained-ID chunk of its search."""
        if type(ordinal) is not int or ordinal < 0:
            raise ValueError("Expected a nonnegative candidate ordinal")
        owner, search_id, cid, sid = one(
            self.db,
            """
            SELECT r.content_id,r.scientific_id,c.content_id,c.scientific_id FROM names n
            JOIN snapshots r ON r.content_id=n.content_id AND r.kind='interface_search_result'
            JOIN snapshot_edges s ON s.owner_id=n.content_id
             AND s.role='candidate_collection' AND s.ordinal=0
            JOIN snapshot_edges m ON m.owner_id=s.dependency_id
             AND m.role='candidate' AND m.ordinal=?
            JOIN snapshots c ON c.content_id=m.dependency_id AND c.kind='interface_candidate'
            WHERE n.name=?""",
            ordinal,
            name,
        )
        index, offset = divmod(ordinal, evidence.CHUNK_SIZE)
        retained = self.read_population_chunk(owner, "retained", index)
        if offset >= len(retained) or retained[offset] != sid:
            raise ValueError("Candidate disagrees with retained search membership")
        return cid, search_id, sid

    def member(self, name: str, ordinal: int, *, trusted_digest: bytes | None = None):
        if (
            trusted_digest is not None
            and membership_digest(self.db, name, ordinal) != trusted_digest
        ):
            raise ValueError("Changed search, collection or membership page")
        cid, search_id, sid = self.member_reference(name, ordinal)
        candidate = self.decode(cid)
        if (
            candidate.scientific_id != sid
            or candidate.origin["search_id"] != search_id
            or candidate.origin["ordinal"] != ordinal
        ):
            raise ValueError("Candidate belongs to another search or ordinal")
        return candidate
