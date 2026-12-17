"""Matched SQLite replay and validation. All paths belong to a temporary study."""

from __future__ import annotations

from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import sqlite3
import sys
from statistics import median
from time import perf_counter
from unittest.mock import patch

from . import evidence as chunks
from .layouts import LAYOUTS, Reader, Writer, connect_readonly, encode, initialize, one
from .workload import evidence, expected, geometry, target


def peak_rss_bytes() -> int:
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def worker(start, operation, *args) -> dict:

    ready = perf_counter()
    result = operation(*args)
    elapsed = perf_counter() - ready
    return dict(
        result=result,
        startup_s=ready - start,
        operation_s=elapsed,
        peak_rss_bytes=peak_rss_bytes(),
    )


def footprint(path: Path) -> dict:
    """Stream byte totals so SQLite never sorts a population of large payloads."""
    with closing(connect_readonly(path)) as db:
        sizes = Counter()
        for name, page_size in db.execute("SELECT name,pgsize FROM dbstat"):
            sizes[name] += page_size
        indexes = {
            row[0]
            for row in db.execute("SELECT name FROM sqlite_schema WHERE type='index'")
        }
        payload = Counter()
        for kind, length in db.execute(
            "SELECT kind,length(CAST(payload AS BLOB)) FROM snapshots"
        ):
            payload[kind] += length
        parts = Counter()
        if "parts" in sizes:
            for kind, length in db.execute("SELECT kind,length(data) FROM parts"):
                payload[kind] += length
                parts[kind] += 1
        chunk_count = 0
        largest_chunk = 0
        if "population_chunks" in sizes:
            for (length,) in db.execute("SELECT length(data) FROM population_chunks"):
                payload["population_chunks"] += length
                chunk_count += 1
                largest_chunk = max(largest_chunk, length)
        return dict(
            population_chunks=chunk_count,
            largest_stored_chunk_bytes=largest_chunk,
            file_bytes=path.stat().st_size,
            pages_by_object_bytes=dict(sizes),
            index_bytes=sum(sizes[key] for key in indexes),
            payload_bytes=dict(payload),
            parts=dict(parts),
            free_pages=one(db, "PRAGMA freelist_count")[0],
        )


DEFAULT_BATCH = 128
# Applies to staged rows. Population chunks go straight into the transaction.
BATCH_BYTES = 2 * 1024 * 1024


def stream_graph(control: sqlite3.Connection, writer: Writer, batch_size: int) -> dict:
    """Stream across statement batches. The caller owns the atomic transaction."""
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    nodes = []
    rows = chunks.source_rows(control)
    buffered = batches = max_rows = max_bytes = 0
    input_s = encode_s = insert_s = 0.0

    def drain():
        nonlocal buffered, batches, max_rows, max_bytes, insert_s
        max_rows = max(max_rows, len(nodes))
        max_bytes = max(max_bytes, buffered)
        start = perf_counter()
        writer.flush(nodes)
        insert_s += perf_counter() - start
        batches += 1
        buffered = 0

    while True:
        start = perf_counter()
        row = rows.fetchone()
        if row is None:
            break
        rowid, cid, kind, version, sid, raw = row
        if kind in chunks.FIELDS:
            payload, storage_s = chunks.split(control, rowid, writer, cid, kind)
            encode_s += storage_s
            input_s += perf_counter() - start - storage_s
            length = len(encode(payload))
        else:
            length = len(raw)
            payload = json.loads(raw)
            input_s += perf_counter() - start
        if nodes and buffered + length > BATCH_BYTES:
            drain()
        ready = perf_counter()
        nodes.append(writer.row(cid, kind, version, sid, payload))
        del payload, row, raw
        encode_s += perf_counter() - ready
        buffered += length
        if len(nodes) == batch_size or buffered >= BATCH_BYTES:
            drain()
    if nodes:
        drain()

    # All node IDs now exist, including forward references. Publish names last.
    memberships = 0
    for table, parameters in (("snapshot_edges", "?,?,?,?"), ("names", "?,?")):
        cursor = control.execute(f"SELECT * FROM {table} ORDER BY rowid")
        while True:
            start = perf_counter()
            batch = cursor.fetchmany(batch_size)
            if not batch:
                break
            input_s += perf_counter() - start
            if table == "snapshot_edges":
                memberships += sum(edge[1] == "candidate" for edge in batch)
            start = perf_counter()
            writer.db.executemany(f"INSERT INTO {table} VALUES ({parameters})", batch)
            insert_s += perf_counter() - start
    return dict(
        input_s=input_s,
        encode_s=encode_s,
        insert_s=insert_s,
        memberships=memberships,
        batches=batches,
        max_batch_rows=max_rows,
        max_batch_payload_bytes=max_bytes,
    )


def replay(root: Path, layout: str, batch_size: int = DEFAULT_BATCH) -> dict:
    """Replay one ordered graph in bounded batches under one durable commit."""
    if layout not in LAYOUTS or batch_size < 1:
        raise ValueError("Unknown layout or nonpositive batch size")
    path = root / f"{layout}.sqlite"
    path.touch(exist_ok=False)
    source = root / "control.calm" / "calm.sqlite"
    start = perf_counter()
    with (
        closing(connect_readonly(source)) as control,
        closing(sqlite3.connect(path)) as db,
    ):
        ready = perf_counter()
        initialize(db, control, layout)
        created = perf_counter()
        with db:
            stats = stream_graph(control, Writer(db, layout), batch_size)
            inserted = perf_counter()
        committed = perf_counter()
        settings = {
            key: one(db, f"PRAGMA {key}")[0]
            for key in (
                "journal_mode",
                "synchronous",
                "foreign_keys",
                "page_size",
                "cache_size",
            )
        }
    closed = perf_counter()
    writer_peak = peak_rss_bytes()
    write_s = committed - created - stats["input_s"]
    n = stats["memberships"]
    size = footprint(path)
    return dict(
        **stats,
        batch_size=batch_size,
        writer_peak_rss_bytes=writer_peak,
        occurrences_per_second=n / (closed - start),
        bytes_per_membership=size["file_bytes"] / n if n else None,
        schema_s=created - ready,
        commit_s=committed - inserted,
        write_s=write_s,
        through_close_s=closed - start,
        settings=settings,
        **size,
    )


def samples(operation, reference, repeats: int) -> dict:
    """Time result materialization, excluding the comparison with the independent oracle."""
    timings = []
    for _ in range(repeats + 1):
        start = perf_counter()
        result = operation()
        timings.append((perf_counter() - start) * 1000)
        if result != reference:
            raise ValueError(
                f"Query result differs from standalone selection: {str(result)[:120]}"
            )
    return distribution(timings)


def distribution(timings: list[float]) -> dict:
    """Summarize one first call followed by repeated timings in milliseconds."""
    first, *warm = timings
    return dict(
        first_ms=first,
        n=len(warm),
        median_ms=median(warm),
        p95_ms=sorted(warm)[ceil(0.95 * len(warm)) - 1],
    )


MEMBERS = """
 FROM names n JOIN snapshot_edges s ON s.owner_id=n.content_id
 AND s.role='candidate_collection' AND s.ordinal=0
 JOIN snapshot_edges m ON m.owner_id=s.dependency_id AND m.role='candidate'
 JOIN snapshots c ON c.content_id=m.dependency_id
"""


def queries(db: sqlite3.Connection, layout: str, oracle: dict, repeats: int) -> dict:
    """Equal SQL output fields, bound parameters, ordinal order and query workloads."""
    if layout == "snapshot":
        rank = "json_extract(c.payload,'$.rank')"
        strain = """max(abs(json_extract(c.payload,'$.recipe.principal_strains.values[0]')),
                     abs(json_extract(c.payload,'$.recipe.principal_strains.values[1]')))"""
        orientation = """json_array(json_extract(c.payload,'$.recipe.miller_a'),
                                    json_extract(c.payload,'$.recipe.miller_b'))"""
        joins = MEMBERS
    else:
        rank, strain, orientation = "o.rank", "o.strain", "o.orientation"
        joins = MEMBERS + " JOIN occurrences o ON o.content_id=c.content_id"
    rows = [
        (name, i, r.scientific_id, r.rank, r.strain, encode([r.miller_a, r.miller_b]))
        for name, ref in sorted(oracle.items())
        for i, r in enumerate(ref["rows"])
    ]
    target = max(oracle, key=lambda name: len(oracle[name]["rows"]))
    population = [r for r in rows if r[0] == target]
    query = (
        f"SELECT n.name,m.ordinal,c.scientific_id,{rank},{strain},{orientation} {joins}"
    )
    order = " ORDER BY n.name,m.ordinal"
    costs = {}

    def measure(label, sql, args, reference):
        costs[label] = dict(
            count=len(reference),
            **samples(lambda: list(db.execute(sql, args)), reference, repeats),
        )
        costs[label]["plan"] = [
            r[-1] for r in db.execute("EXPLAIN QUERY PLAN " + sql, args)
        ]

    for label, offset in (("page", 0), ("late_page", max(0, len(population) - 10))):
        measure(
            label,
            query + " WHERE n.name=? AND m.ordinal>=?" + order + " LIMIT 10",
            (target, offset),
            population[offset : offset + 10],
        )
    bound = population[0][4]
    measure(
        "strain",
        query + f" WHERE {strain}<=?" + order,
        (bound,),
        [r for r in rows if r[4] <= bound],
    )
    hkl = population[-1][-1]
    measure(
        "orientation",
        query + f" WHERE {orientation}=?" + order,
        (hkl,),
        [r for r in rows if r[5] == hkl],
    )
    measure(
        "groups",
        "SELECT c.scientific_id,count(*)"
        + MEMBERS
        + " GROUP BY c.scientific_id ORDER BY c.scientific_id",
        (),
        sorted(Counter(r[2] for r in rows).items()),
    )
    sid = max(Counter(r[2] for r in rows).items(), key=lambda pair: pair[1])[0]
    measure(
        "reverse",
        "SELECT n.name,m.ordinal" + MEMBERS + " WHERE c.scientific_id=?" + order,
        (sid,),
        [r[:2] for r in rows if r[2] == sid],
    )
    measure("all_projections", query + order, (), rows)
    return costs


def audit(db: sqlite3.Connection, source: Path, reader: Reader, oracle: dict) -> dict:
    """Untimed immutable graph comparison, plus a timed full typed decode."""
    if list(db.execute("PRAGMA foreign_key_check")) or one(
        db, "PRAGMA integrity_check"
    ) != ("ok",):
        raise ValueError("SQLite integrity check failed")
    with closing(connect_readonly(source)) as control:
        for sql in (
            "SELECT * FROM names ORDER BY name",
            "SELECT * FROM snapshot_edges ORDER BY owner_id,role,ordinal",
            "SELECT content_id,kind,codec_version,scientific_id FROM snapshots ORDER BY content_id",
        ):
            if list(db.execute(sql)) != list(control.execute(sql)):
                raise ValueError("Changed names, identities or edges")
    elapsed = {}
    for name, ref in oracle.items():
        (cid,) = one(db, "SELECT content_id FROM names WHERE name=?", name)
        start = perf_counter()
        result = reader.decode(cid)
        elapsed[name] = perf_counter() - start
        if expected(result) != ref:
            raise ValueError(f"Changed search or member order for {name}")
    return elapsed


def direct_read(
    root: Path,
    layout: str,
    oracle: dict,
    builds: dict,
    trusted_digest: bytes | None = None,
) -> dict:
    """Measure a fresh detached build without a population-wide audit in this reader."""
    path = root / f"{layout}.sqlite"
    name, ordinal = target(oracle, builds)
    reference = oracle[name]["rows"][ordinal]
    start = perf_counter()
    with closing(connect_readonly(path)) as db:
        if trusted_digest is not None:
            db.execute("BEGIN")
        db.execute("SELECT count(*) FROM sqlite_schema").fetchone()
        opened = perf_counter()
        reader = Reader(db, layout)
        candidate = reader.member(name, ordinal, trusted_digest=trusted_digest)
        fetched = perf_counter()
    detached = perf_counter()
    actual = geometry(candidate)
    built = perf_counter()
    if (
        actual != builds[name, ordinal]
        or evidence(candidate) != reference
        or reader.candidates != 1
    ):
        raise ValueError("Direct selection changed or decoded additional candidates")
    return dict(
        name=name,
        ordinal=ordinal,
        pareto=reference.is_pareto,
        validated_nodes=reader.nodes,
        candidates=reader.candidates,
        decompressed_bytes=reader.decompressed,
        open_s=opened - start,
        fetch_s=fetched - opened,
        build_s=built - detached,
        total_s=built - start,
    )


def read(root: Path, layout: str, oracle: dict, builds: dict, repeats: int) -> dict:
    path = root / f"{layout}.sqlite"
    name, ordinal = target(oracle, builds)
    with closing(connect_readonly(path)) as db:
        reader = Reader(db, layout)
        costs = queries(db, layout, oracle, repeats)
        costs["lookup"] = samples(
            lambda: reader.member(name, ordinal).occurrence_id,
            oracle[name]["rows"][ordinal].occurrence_id,
            repeats,
        )
        start = perf_counter()
        shortlist = {key: reader.member(*key) for key in builds}
        shortlist_s = perf_counter() - start
    for key, candidate in shortlist.items():
        if (
            evidence(candidate) != oracle[key[0]]["rows"][key[1]]
            or geometry(candidate) != builds[key]
        ):
            raise ValueError(f"Build differs from standalone for {key}")

    with closing(connect_readonly(path)) as db:
        full = audit(
            db, root / "control.calm" / "calm.sqlite", Reader(db, layout), oracle
        )
    return dict(
        queries=costs,
        full_decode_s=full,
        shortlist_s=shortlist_s,
        builds=len(shortlist),
    )


def checked_read(operation, *args):
    """Run a fresh reader with matching disabled at the scientific entry point."""
    with patch(
        "calm.interface.search.find_prototypes",
        side_effect=AssertionError("Repeated search"),
    ):
        return operation(*args)


def describe(root: Path, oracle: dict) -> dict:
    path = root / "control.calm" / "calm.sqlite"
    rows = [r for ref in oracle.values() for r in ref["rows"]]
    ranks = {}
    for row in rows:
        ranks.setdefault(row.scientific_id, set()).add(row.rank)
    with closing(connect_readonly(path)) as db:
        ids = list(db.execute("SELECT name,content_id FROM names ORDER BY name"))
        counts = dict(db.execute("SELECT kind,count(*) FROM snapshots GROUP BY kind"))
        (edges,) = one(db, "SELECT count(*) FROM snapshot_edges")
    return dict(
        roots_sha256=sha256(encode(ids).encode()).hexdigest(),
        objects=counts,
        edges=edges,
        memberships=len(rows),
        intrinsic_ids=len(ranks),
        reranked_ids=sum(len(r) > 1 for r in ranks.values()),
        searches={
            name: dict(
                retained=len(v["rows"]),
                admitted=v["admitted"],
                truncated=v["truncated"],
            )
            for name, v in oracle.items()
        },
        **footprint(path),
    )
