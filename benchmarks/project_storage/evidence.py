"""Stream CALM's canonical JSON evidence into independently checked array slices.

The parent snapshot carries a versioned manifest per array. Its ordered
references bind the physical bytes to that owner's field and slice. Full
scientific reads additionally check the original CALM content fingerprint.
"""

from __future__ import annotations

from contextlib import contextmanager
from hashlib import sha256
import json
import sqlite3
from time import perf_counter
import zlib

CHUNK_SIZE = 128
READ_BYTES = 64 * 1024
SCHEMA = """
CREATE TABLE population_chunks(
    id INTEGER PRIMARY KEY, digest BLOB NOT NULL, data BLOB NOT NULL
);
"""
TUPLE = "__calm_identity_tuple_v1__"
FIELDS = {
    "interface_search_result": {
        ("population_witness",): "admitted",
        ("identity_payload", "admitted_population_witness", TUPLE): "typed",
        ("identity_payload", "retained_candidate_ids", TUPLE): "retained",
    },
    "candidate_collection": {("search_evidence", "witness"): "collection"},
}


def source_rows(db: sqlite3.Connection):
    """Defer population payloads to incremental reads by row ID."""
    return db.execute(
        """SELECT rowid, content_id, kind, codec_version, scientific_id,
           CASE WHEN kind IN (?,?) THEN NULL ELSE payload END
           FROM snapshots ORDER BY rowid""",
        tuple(FIELDS),
    )


@contextmanager
def source_bytes(db: sqlite3.Connection, rowid: int):
    """Read the ASCII snapshot incrementally, including on Python 3.10."""
    if hasattr(db, "blobopen"):
        with db.blobopen("snapshots", "payload", rowid, readonly=True) as blob:
            yield blob.read
    else:
        offset = 1

        def read(n):
            nonlocal offset
            (data,) = db.execute(
                "SELECT substr(CAST(payload AS BLOB),?,?) FROM snapshots WHERE rowid=?",
                (offset, n, rowid),
            ).fetchone()
            offset += len(data)
            return data

        yield read


class CanonicalInput:
    """Read compact JSON with the standard decoder, one array item at a time."""

    def __init__(self, read):
        self.read = read
        self.buffer = ""
        self.pos = 0
        self.decoder = json.JSONDecoder()

    def refill(self) -> bool:
        data = self.read(READ_BYTES)
        self.buffer = self.buffer[self.pos :] + data.decode("ascii")
        self.pos = 0
        return bool(data)

    def peek(self) -> str:
        if self.pos == len(self.buffer) and not self.refill():
            raise ValueError("Truncated population evidence")
        return self.buffer[self.pos]

    def take(self, char: str) -> None:
        if self.peek() != char:
            raise ValueError(f"Expected {char!r} in canonical snapshot")
        self.pos += 1

    def value(self):
        # A number can have a valid prefix at the end of a buffer. Require
        # its complete delimiter before accepting any token.
        while True:
            try:
                item, end = self.decoder.raw_decode(self.buffer, self.pos)
            except json.JSONDecodeError:
                if self.refill():
                    continue
                raise
            if end < len(self.buffer) and self.buffer[end] in ",:]}":
                self.pos = end
                return item
            if not self.refill():
                raise ValueError("Missing delimiter in population evidence")

    def chunks(self):
        self.take("[")
        batch = []
        if self.peek() != "]":
            while True:
                batch.append(self.value())
                if len(batch) == CHUNK_SIZE:
                    yield batch
                    batch = []
                if self.peek() == "]":
                    break
                self.take(",")
        self.take("]")
        if batch:
            yield batch

    def header(self, fields, save, path=()) -> dict:
        """Descend only into wrappers that contain one of the four arrays."""
        self.take("{")
        result = {}
        while self.peek() != "}":
            if result:
                self.take(",")
            key = self.value()
            if not isinstance(key, str) or key in result:
                raise ValueError("Invalid or duplicate snapshot field")
            self.take(":")
            here = (*path, key)
            if here in fields:
                result[key] = save(fields[here], self.chunks())
            elif any(p[: len(here)] == here for p in fields) and self.peek() == "{":
                result[key] = self.header(fields, save, here)
            else:
                result[key] = self.value()
        self.take("}")
        return result


def checksum(owner: str, field: str, index: int, total: int, digest: bytes) -> str:
    binding = json.dumps(["p01-v1", owner, field, index, total, CHUNK_SIZE]).encode()
    return sha256(binding + digest).hexdigest()


def manifests(kind: str, header: dict):
    """Validate counts against the correct admitted or retained population."""
    if kind == "candidate_collection" and header["search_evidence"] is None:
        return
    for path, field in FIELDS[kind].items():
        parent = header
        for key in path[:-1]:
            parent = parent[key]
        record = parent[path[-1]]
        if field == "collection":
            total = parent["population_size"]
        else:
            total = header["member_count" if field == "retained" else "n_admitted"]
        if (
            type(total) is not int
            or total < 0
            or not isinstance(record, dict)
            or any(
                type(record.get(k)) is not int for k in ("version", "width", "count")
            )
            or record.get("version") != 1
            or record.get("width") != CHUNK_SIZE
            or record.get("count") != total
            or not isinstance(record.get("chunks"), list)
            or len(record["chunks"]) != (total + CHUNK_SIZE - 1) // CHUNK_SIZE
        ):
            raise ValueError(f"Invalid {field} population manifest")
        yield field, parent, path[-1]


def store_chunk(db: sqlite3.Connection, layout: str, data: bytes, digest: bytes) -> int:
    if layout != "snapshot":
        for index, stored in db.execute(
            "SELECT id,data FROM population_chunks WHERE digest=?", (digest,)
        ):
            if stored == data:
                return index
    return db.execute(
        "INSERT INTO population_chunks(digest,data) VALUES (?,?)", (digest, data)
    ).lastrowid


def split(control: sqlite3.Connection, rowid: int, writer, cid: str, kind: str):
    """Return a small parent record and the time spent encoding and storing chunks."""
    storage_s = 0.0

    def save(field, batches):
        nonlocal storage_s
        refs = []
        count = 0
        for batch in batches:
            start = perf_counter()
            raw = json.dumps(
                batch, sort_keys=True, separators=(",", ":"), allow_nan=False
            ).encode()
            data = zlib.compress(raw) if writer.layout == "blocks" else raw
            digest = sha256(data).digest()
            part_id = store_chunk(writer.db, writer.layout, data, digest)
            refs.append((part_id, digest))
            count += len(batch)
            storage_s += perf_counter() - start
        chunks = [
            [part_id, checksum(cid, field, i, count, digest)]
            for i, (part_id, digest) in enumerate(refs)
        ]
        return dict(version=1, width=CHUNK_SIZE, count=count, chunks=chunks)

    with source_bytes(control, rowid) as read:
        stream = CanonicalInput(read)
        header = stream.header(FIELDS[kind], save)
        if stream.buffer[stream.pos :] or read(1):
            raise ValueError("Trailing data in population snapshot")
    list(manifests(kind, header))
    return header, storage_s


def checked_chunk(reader, cid: str, field: str, manifest: dict, index: int) -> list:
    """Verify a single reference without fetching any other array elements."""
    if type(index) is not int or not 0 <= index < len(manifest["chunks"]):
        raise IndexError("Population chunk outside manifest")
    ref = manifest["chunks"][index]
    if not isinstance(ref, list) or len(ref) != 2 or type(ref[0]) is not int:
        raise ValueError("Invalid population chunk reference")
    row = reader.db.execute(
        "SELECT digest,data FROM population_chunks WHERE id=?", (ref[0],)
    ).fetchone()
    if row is None:
        raise ValueError("Missing population chunk")
    digest, data = row
    count = manifest["count"]
    if (
        sha256(data).digest() != digest
        or checksum(cid, field, index, count, digest) != ref[1]
    ):
        raise ValueError("Population chunk checksum mismatch")
    values = json.loads(reader.unpack(data))
    if not isinstance(values, list) or len(values) != min(
        CHUNK_SIZE, count - index * CHUNK_SIZE
    ):
        raise ValueError("Incorrect population chunk length")
    return values


def restore(reader, cid: str, kind: str, header: dict) -> None:
    """Only an explicit full decode needs the complete arrays."""
    for field, parent, key in manifests(kind, header):
        manifest = parent[key]
        parent[key] = [
            item
            for i in range(len(manifest["chunks"]))
            for item in checked_chunk(reader, cid, field, manifest, i)
        ]


def compare_source(
    control, rowid: int, reader, cid: str, kind: str, header: dict
) -> None:
    """Audit canonical bytes against the input, independently of the splitter."""
    arrays = {id(parent[key]): field for field, parent, key in manifests(kind, header)}

    def pieces(value):
        field = arrays.get(id(value))
        if field is not None:
            yield b"["
            for i in range(len(value["chunks"])):
                if i:
                    yield b","
                batch = checked_chunk(reader, cid, field, value, i)
                yield json.dumps(batch, sort_keys=True, separators=(",", ":")).encode()[
                    1:-1
                ]
            yield b"]"
        elif isinstance(value, dict):
            yield b"{"
            for i, key in enumerate(sorted(value)):
                if i:
                    yield b","
                yield json.dumps(key).encode() + b":"
                yield from pieces(value[key])
            yield b"}"
        else:
            yield json.dumps(value, sort_keys=True, separators=(",", ":")).encode()

    with source_bytes(control, rowid) as read:
        if any(read(len(piece)) != piece for piece in pieces(header)) or read(1):
            raise ValueError(f"Changed population record {cid}")
