"""Lossless physical encoding of search records in a scoped snapshot project.

Scientific fingerprints cover the original logical snapshots. The physical
codec preserves typed population evidence, shares exact immutable parts and
keeps rank, Pareto context, source witnesses and build restrictions local to
each occurrence. All operations use the caller's SQLite transaction.
"""

from __future__ import annotations

from hashlib import sha256
import json
from math import isfinite
import struct
from typing import Any, Iterator
import zlib

from calm.interface._candidate_view import strain_norm
from calm.serialization.json import canonical_json

SEARCH = "interface_search_result"
COLLECTION = "candidate_collection"
CANDIDATE = "interface_candidate"
VERSION = 1
WIDTH = 128
BATCH_BYTES = 2 * 1024 * 1024
_TUPLE = "__calm_identity_tuple_v1__"
# Two 2x2 rotations in row-major order and two dimensionless principal
# Hencky strains. Exact integer maps stay in the canonical recipe.
_ARRAYS = (("rotation_a", [2, 2]), ("rotation_b", [2, 2]), ("principal_strains", [2]))
_NUMBERS = struct.Struct("<10d")


def _bytes(value: Any) -> bytes:
    # Inputs have already passed the snapshot JSON normalization boundary.
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _unpack(data: bytes) -> bytes:
    stream = zlib.decompressobj()
    raw = stream.decompress(data)
    if not stream.eof or stream.unused_data:
        raise ValueError("Incomplete or trailing compressed snapshot data.")
    return raw


def same_payload(left: bytes, right: bytes) -> bool:
    """Compression level and library version do not determine content identity."""
    return _unpack(left) == _unpack(right)


def _key(kind: str, data: bytes) -> bytes:
    return sha256(f"calm.block.{VERSION}.{kind}\0".encode() + data).digest()


def _verify_block(row: Any, key: bytes, kind: str) -> bytes:
    if row is None or row.version != VERSION or row.kind != kind:
        raise ValueError(f"Missing or incompatible {kind} block.")
    return _verified_data(row.data, key, kind)


def _verified_data(compressed: bytes, key: bytes, kind: str) -> bytes:
    data = _unpack(compressed)
    if _key(kind, data) != key:
        raise ValueError(f"Invalid {kind} block checksum.")
    return data


def recipe_projection(digest: bytes, data: bytes) -> tuple[dict, bytes]:
    """Verify a recipe for scalar queries without reconstructing the candidate."""
    if data is None:
        raise ValueError("Missing candidate recipe.")
    binary = _verified_data(data, digest, "recipe")
    recipe = json.loads(binary[_NUMBERS.size:])
    return recipe, binary[:_NUMBERS.size]


def recipe_value(projection, key):
    """Project the same integer maps, fields and principal strains used on load."""
    recipe, packed = projection
    if key in ("supercell_a", "supercell_b"):
        return json.dumps(recipe[key]["N_tot"], separators=(",", ":"))
    if key == "strain_norm":
        return strain_norm(_NUMBERS.unpack(packed)[-2:])
    return recipe[key] if key in recipe else recipe["metrics"][key]


def _read_block(conn: Any, key: bytes, kind: str) -> bytes:
    row = conn.exec_driver_sql(
        "SELECT version,kind,data FROM snapshot_blocks WHERE digest=?", (key,)
    ).first()
    return _verify_block(row, key, kind)


def _intern(conn: Any, blocks: dict[bytes, tuple[str, bytes]]) -> None:
    """Share a block only after comparing the actual bytes, even across saves."""
    if not blocks:
        return
    marks = ",".join("?" for _ in blocks)
    for row in conn.exec_driver_sql(
        f"SELECT * FROM snapshot_blocks WHERE digest IN ({marks})", tuple(blocks)
    ):
        kind, raw = blocks.pop(row.digest)
        if _verify_block(row, row.digest, kind) != raw:
            raise ValueError("Shared snapshot block digest collision.")
    if blocks:
        conn.exec_driver_sql(
            "INSERT INTO snapshot_blocks(digest,kind,version,data) VALUES (?,?,?,?)",
            [
                (key, role, VERSION, zlib.compress(raw))
                for key, (role, raw) in blocks.items()
            ],
        )


def _projection(payload: dict, recipe: dict) -> tuple:
    return (
        payload["occurrence_id"],
        payload["rank"],
        payload["origin"]["score"],
        max(map(abs, recipe["principal_strains"]["values"])),
        canonical_json([recipe["miller_a"], recipe["miller_b"]]),
        int(recipe["buildable"]),
    )


def _split_candidate(body: dict) -> tuple[bytes, bytes, tuple]:
    recipe = body.pop("recipe")
    fields = _projection(body, recipe)
    source = _bytes(recipe.pop("source_provenance"))
    if source != _bytes(body["origin"]["source_provenance"]) or source != _bytes(
        body["occurrence"].pop("source_witness")
    ):
        raise ValueError("Inconsistent occurrence source witnesses.")
    body["context"] = {
        k: recipe.pop(k)
        for k in tuple(recipe)
        if k.startswith("pareto_") or k in ("buildable", "buildability_reason")
    }
    pair = recipe["identity_recipe"]
    surfaces = {
        k: pair.pop(k)
        for k in tuple(pair)
        if k.startswith(("material_", "surface_")) or k == "contact_roles"
    }
    numbers = []
    for field, shape in _ARRAYS:
        array = recipe.pop(field)
        values = array["values"]
        if (
            set(array) != {"dtype", "shape", "values"}
            or array["dtype"] != "<f8"
            or array["shape"] != shape
            or len(values) != (4 if len(shape) == 2 else 2)
            or any(type(v) is not float or not isfinite(v) for v in values)
        ):
            raise ValueError(f"Invalid binary64 field {field}.")
        numbers.extend(values)
    return _NUMBERS.pack(*numbers) + _bytes(recipe), _bytes(surfaces), fields


def _restore_candidate(conn: Any, cid: str, body: dict) -> None:
    row = conn.exec_driver_sql(
        "SELECT recipe,surfaces,occurrence_id,rank,score,strain,orientation,buildable "
        "FROM candidate_occurrences WHERE content_id=?",
        (cid,),
    ).first()
    if row is None:
        raise ValueError("Missing occurrence evidence.")
    data = _read_block(conn, row.recipe, "recipe")
    recipe = json.loads(data[_NUMBERS.size :])
    numbers = iter(_NUMBERS.unpack_from(data))
    for field, shape in _ARRAYS:
        recipe[field] = dict(
            dtype="<f8",
            shape=shape,
            values=[next(numbers) for _ in range(4 if len(shape) == 2 else 2)],
        )
    recipe["identity_recipe"].update(
        json.loads(_read_block(conn, row.surfaces, "surfaces"))
    )
    recipe.update(body.pop("context"))
    source = body["origin"]["source_provenance"]
    recipe["source_provenance"] = body["occurrence"]["source_witness"] = source
    if tuple(row[2:]) != _projection(body, recipe):
        raise ValueError("Candidate projection disagrees with the stored recipe.")
    body["recipe"] = recipe


def _arrays(kind: str, body: dict) -> Iterator[tuple[str, dict, str, int]]:
    if kind == SEARCH:
        identity = body["identity_payload"]
        yield "admitted", body, "population_witness", body["n_admitted"]
        yield (
            "typed",
            identity["admitted_population_witness"],
            _TUPLE,
            body["n_admitted"],
        )
        yield (
            "retained",
            identity["retained_candidate_ids"],
            _TUPLE,
            body["member_count"],
        )
    elif kind == COLLECTION and body["search_evidence"] is not None:
        evidence = body["search_evidence"]
        yield "collection", evidence, "witness", evidence["population_size"]


def _bound_key(cid: str, role: str, offset: int, count: int, digest: bytes) -> str:
    return sha256(
        _bytes([VERSION, cid, role, offset, WIDTH, count]) + digest
    ).hexdigest()


def _chunk(conn: Any, cid: str, role: str, count: int, refs: list, index: int) -> list:
    digest, checksum = refs[index]
    key = bytes.fromhex(digest)
    if checksum != _bound_key(cid, role, index * WIDTH, count, key):
        raise ValueError("Population chunk binding changed.")
    values = json.loads(_read_block(conn, key, "population"))
    if not isinstance(values, list) or len(values) != min(WIDTH, count - index * WIDTH):
        raise ValueError("Incorrect population chunk length.")
    return values


def _page_digest(cid: str, start: int, edges: tuple) -> str:
    return sha256(_bytes([VERSION, cid, start, WIDTH, edges])).hexdigest()


def _pages(cid: str, edges: tuple, count: int) -> list[str]:
    if len(edges) != count or any(
        role != "candidate" or ordinal != i
        for i, (role, ordinal, _) in enumerate(edges)
    ):
        raise ValueError("Candidate edges must cover the collection in order.")
    return [_page_digest(cid, i, edges[i : i + WIDTH]) for i in range(0, count, WIDTH)]


def encode_parent(conn: Any, cid: str, kind: str, body: dict, edges: tuple) -> bytes:
    """Replace arrays of a private normalized snapshot with ordered references."""
    for role, parent, key, count in _arrays(kind, body):
        items = parent[key]
        if type(count) is not int or not isinstance(items, list) or len(items) != count:
            raise ValueError(f"Invalid {role} population count.")
        refs = []
        for start in range(0, count, WIDTH):
            data = _bytes(items[start : start + WIDTH])
            digest = _key("population", data)
            _intern(conn, {digest: ("population", data)})
            refs.append([digest.hex(), _bound_key(cid, role, start, count, digest)])
        parent[key] = dict(count=count, width=WIDTH, chunks=refs)
    pages = _pages(cid, edges, body["member_count"]) if kind == COLLECTION else []
    return zlib.compress(_bytes([VERSION, body, pages]))


def _header(kind: str, data: bytes) -> tuple[dict, list]:
    version, body, pages = json.loads(_unpack(data))
    if type(version) is not int or version != VERSION or not isinstance(body, dict):
        raise ValueError("Incompatible compact snapshot version.")
    if not isinstance(pages, list) or (kind != COLLECTION and pages):
        raise ValueError("Invalid membership pages.")
    for role, parent, key, count in _arrays(kind, body):
        manifest = parent[key]
        if (
            type(count) is not int
            or count < 0
            or set(manifest) != {"count", "width", "chunks"}
            or type(manifest["count"]) is not int
            or manifest["count"] != count
            or type(manifest["width"]) is not int
            or manifest["width"] != WIDTH
            or not isinstance(manifest["chunks"], list)
            or len(manifest["chunks"]) != (count + WIDTH - 1) // WIDTH
        ):
            raise ValueError(f"Invalid {role} population manifest.")
    return body, pages


def population_blocks(kind: str, data: bytes) -> Iterator[bytes]:
    """List the population blocks referenced by an authenticated parent."""
    body, _ = _header(kind, data)
    for _, parent, key, _ in _arrays(kind, body):
        for digest, _ in parent[key]["chunks"]:
            yield bytes.fromhex(digest)


def restore(conn: Any, cid: str, kind: str, data: bytes, edges: tuple) -> dict:
    """Reconstruct the canonical payload before checking its logical fingerprint."""
    body, pages = _header(kind, data)
    if kind == CANDIDATE:
        _restore_candidate(conn, cid, body)
    if kind == COLLECTION and pages != _pages(cid, edges, body["member_count"]):
        raise ValueError("Collection membership digest changed.")
    for role, parent, key, count in _arrays(kind, body):
        refs = parent[key]["chunks"]
        parent[key] = [
            item
            for i in range(len(refs))
            for item in _chunk(conn, cid, role, count, refs, i)
        ]
    return body


class CandidateBatch:
    """Batch physical rows while leaving publication and rollback to the caller."""

    def __init__(self, conn: Any):
        self.conn = conn
        self.blocks: dict[bytes, tuple[str, bytes]] = {}
        self.nodes: dict[str, tuple] = {}
        self.projections: dict[str, tuple] = {}
        self.size = 0

    def add(self, cid: str, sid: str, version: int, body: dict) -> None:
        recipe, surfaces, fields = _split_candidate(body)
        payload = zlib.compress(_bytes([VERSION, body, []]))
        size = len(payload) + len(recipe) + len(surfaces)
        if self.nodes and (len(self.nodes) >= WIDTH or self.size + size > BATCH_BYTES):
            self.flush()
        refs = []
        for kind, raw in (("recipe", recipe), ("surfaces", surfaces)):
            key = _key(kind, raw)
            if self.blocks.setdefault(key, (kind, raw)) != (kind, raw):
                raise ValueError("Shared snapshot block digest collision.")
            refs.append(key)
        node = (cid, CANDIDATE, version, sid, payload)
        projection = (cid, *refs, *fields)
        if (
            self.nodes.setdefault(cid, node) != node
            or self.projections.setdefault(cid, projection) != projection
        ):
            raise ValueError("Conflicting candidate content.")
        self.size += size

    def flush(self) -> None:
        if not self.nodes:
            return
        conn = self.conn
        marks = ",".join("?" for _ in self.nodes)
        for row in conn.exec_driver_sql(
            f"SELECT * FROM snapshots WHERE content_id IN ({marks})", tuple(self.nodes)
        ):
            cid = row.content_id
            previous = conn.exec_driver_sql(
                "SELECT * FROM candidate_occurrences WHERE content_id=?", (cid,)
            ).first()
            expected = self.nodes.pop(cid)
            if (
                tuple(row[:4]) != expected[:4]
                or not same_payload(row.payload, expected[4])
                or previous is None
                or tuple(previous) != self.projections.pop(cid)
            ):
                raise ValueError(
                    "Existing candidate snapshot conflicts with its fingerprint."
                )
        _intern(conn, self.blocks)
        if self.nodes:
            conn.exec_driver_sql(
                "INSERT INTO snapshots(content_id,kind,codec_version,scientific_id,payload) "
                "VALUES (?,?,?,?,?)",
                list(self.nodes.values()),
            )
            conn.exec_driver_sql(
                "INSERT INTO candidate_occurrences(content_id,recipe,surfaces,occurrence_id,"
                "rank,score,strain,orientation,buildable) VALUES (?,?,?,?,?,?,?,?,?)",
                list(self.projections.values()),
            )
        self.nodes.clear()
        self.projections.clear()
        self.blocks.clear()
        self.size = 0


def _parents(conn: Any, name: str, root: str) -> tuple:
    """Read the two headers and ordered root edges, without traversing a search."""
    row = conn.exec_driver_sql(
        """SELECT r.scientific_id,r.codec_version,r.payload,c.content_id,c.codec_version,
                  c.scientific_id,c.payload
           FROM snapshots r JOIN snapshot_edges e ON e.owner_id=r.content_id
           JOIN snapshots c ON c.content_id=e.dependency_id
           WHERE r.content_id=? AND r.kind='interface_search_result'
             AND e.role='candidate_collection' AND e.ordinal=0 AND c.kind='candidate_collection'""",
        (root,),
    ).first()
    if row is None:
        raise ValueError("Missing ordered search collection.")
    edges = [
        tuple(e)
        for e in conn.exec_driver_sql(
            "SELECT role,ordinal,dependency_id FROM snapshot_edges WHERE owner_id=? "
            "ORDER BY role,ordinal",
            (root,),
        )
    ]
    if [(r, i) for r, i, _ in edges] != [
        ("candidate_collection", 0),
        ("surface_a", 0),
        ("surface_b", 0),
    ]:
        raise ValueError("Inconsistent search dependency roles.")
    sid, version, header, collection, cv, csid, other = row
    digest = sha256(
        _bytes(
            [
                "calm.search.binding",
                VERSION,
                name,
                root,
                sid,
                version,
                sha256(header).hexdigest(),
                edges,
                collection,
                cv,
                csid,
                sha256(other).hexdigest(),
            ]
        )
    ).digest()
    return digest, sid, header, collection, other, tuple(edges[1:])


def bind(conn: Any, name: str, root: str) -> None:
    digest = _parents(conn, name, root)[0]
    conn.exec_driver_sql(
        "INSERT INTO search_bindings(name,digest) VALUES (?,?)", (name, digest)
    )


def verify_binding(conn: Any, name: str, root: str) -> tuple:
    digest, *parents = _parents(conn, name, root)
    expected = conn.exec_driver_sql(
        "SELECT digest FROM search_bindings WHERE name=?", (name,)
    ).scalar_one_or_none()
    if digest != expected:
        raise ValueError("Named search binding failed its integrity check.")
    return tuple(parents)


def membership(conn: Any, name: str | None, root: str) -> tuple:
    """Check both compact headers, verifying a name binding whenever available."""
    if name is None:
        name = conn.exec_driver_sql(
            "SELECT name FROM names WHERE content_id=? ORDER BY name LIMIT 1", (root,)
        ).scalar_one_or_none()
    if name is None:
        _, sid, header, collection, other, surfaces = _parents(conn, "", root)
    else:
        sid, header, collection, other, surfaces = verify_binding(conn, name, root)
    search, _ = _header(SEARCH, header)
    members, pages = _header(COLLECTION, other)
    count = search["member_count"]
    if (
        members["member_count"] != count
        or len(pages) != (count + WIDTH - 1) // WIDTH
        or search["scientific_id"] != sid
    ):
        raise ValueError("Search and collection metadata disagree.")
    return collection, surfaces, search, pages


def member_page(conn: Any, root: str, headers: tuple, index: int) -> tuple:
    """Verify a page's exact ordered edges and retained scientific identities."""
    collection, _, search, pages = headers
    count = search["member_count"]
    start = index * WIDTH
    edges = tuple(
        tuple(e)
        for e in conn.exec_driver_sql(
            "SELECT role,ordinal,dependency_id FROM snapshot_edges "
            "WHERE owner_id=? AND role='candidate' AND ordinal>=? AND ordinal<? ORDER BY ordinal",
            (collection, start, start + WIDTH),
        )
    )
    if _page_digest(collection, start, edges) != pages[index]:
        raise ValueError("Selected collection membership page changed.")
    refs = search["identity_payload"]["retained_candidate_ids"][_TUPLE]["chunks"]
    retained = _chunk(conn, root, "retained", count, refs, index)
    return tuple((edge[2], sid) for edge, sid in zip(edges, retained, strict=True))


def member(conn: Any, name: str | None, root: str, ordinal: int) -> tuple:
    """Verify one ordered collection page and one retained-ID chunk."""
    headers = membership(conn, name, root)
    _, surfaces, search, _ = headers
    count = search["member_count"]
    if ordinal >= count:
        raise IndexError(
            f"Ordinal {ordinal} is outside the {count} retained candidates."
        )
    index, offset = divmod(ordinal, WIDTH)
    cid, sid = member_page(conn, root, headers, index)[offset]
    return cid, sid, surfaces, search


def verify_candidate_index(
    conn: Any, root: str | None, *, strain: bool, context: bool
) -> None:
    """Check filter inputs before a limit can hide an incorrectly excluded row.

    Read only the relevant evidence. A strain-only query needs the binary
    strain pair, while rank and score need only the occurrence header.
    """
    columns = ["c.content_id"]
    joins = ""
    where = "s.kind='interface_candidate'"
    params = ()
    if root is not None:
        joins += """ JOIN snapshot_edges m ON m.dependency_id=s.content_id AND m.role='candidate'
                     JOIN snapshot_edges h ON h.dependency_id=m.owner_id AND h.role='candidate_collection'"""
        where += " AND h.owner_id=?"
        params = (root,)
    if strain:
        columns.extend(("c.strain", "c.recipe", "b.version", "b.kind", "b.data"))
        joins += " LEFT JOIN snapshot_blocks b ON b.digest=c.recipe"
    if context:
        columns.extend(
            ("s.payload", "c.rank", "c.score", "c.occurrence_id", "c.buildable")
        )
    sql = f"""SELECT {",".join(columns)} FROM snapshots s
        LEFT JOIN candidate_occurrences c ON c.content_id=s.content_id {joins} WHERE {where}"""
    with conn.exec_driver_sql(sql, params) as rows:
        for row in rows:
            if row.content_id is None:
                raise ValueError("Missing candidate occurrence evidence.")
            if strain:
                binary = _verify_block(row, row.recipe, "recipe")
                if (
                    len(binary) < _NUMBERS.size
                    or max(map(abs, _NUMBERS.unpack_from(binary)[-2:])) != row.strain
                ):
                    raise ValueError("Indexed strain disagrees with the stored recipe.")
            if context:
                body, _ = _header(CANDIDATE, row.payload)
                if (
                    body["rank"],
                    body["origin"]["score"],
                    body["occurrence_id"],
                    body["context"]["buildable"],
                ) != (row.rank, row.score, row.occurrence_id, row.buildable):
                    raise ValueError(
                        "Candidate index disagrees with the stored occurrence."
                    )
