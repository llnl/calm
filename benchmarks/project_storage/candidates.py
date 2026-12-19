"""Qualification of the selected compressed layout using disposable P01 data."""

from __future__ import annotations

from collections import Counter
from contextlib import closing
import csv
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from .layouts import Reader, connect_readonly, encode, one
from .measure import MEMBERS, samples
from .populations import token


def projected_rows(fixture):
    """Reconstruct expected projections from the fixture parameters alone."""
    seed = fixture["seed"]
    width = fixture["width"]
    pairs = fixture["orientations"]
    step = width - fixture["overlap"]
    for search in range(fixture["searches"]):
        cycle, pair = divmod(search, len(pairs))
        orientation = encode(pairs[pair]["millers"])
        base = pair * fixture["memberships"] + cycle * step
        for ordinal in range(width):
            sid = token("candidate", base + ordinal, seed)
            components = bytes.fromhex(sid[-16:])
            strain = max(
                abs(int.from_bytes(b, "big") / 2**32 * 0.3 - 0.15)
                for b in (components[:4], components[4:])
            )
            yield (
                f"synthetic-{search:06}",
                ordinal,
                token("node", search * width + ordinal, seed),
                sid,
                ordinal,
                strain,
                orientation,
            )


def export_projections(db, path, fixture):
    """Stream a complete ordered candidate table and check every field on disk."""
    sql = (
        "SELECT n.name,m.ordinal,c.content_id,c.scientific_id,o.rank,o.strain,o.orientation "
        + MEMBERS
        + " JOIN occurrences o ON o.content_id=c.content_id ORDER BY n.name,m.ordinal"
    )
    columns = (
        "search",
        "ordinal",
        "content_id",
        "scientific_id",
        "rank",
        "strain",
        "orientation",
    )
    start = perf_counter()
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(db.execute(sql))
        stream.flush()
        os.fsync(stream.fileno())
    elapsed = perf_counter() - start

    # Use the first occurrence as the inclusive boundary, including exact ties.
    bound = next(projected_rows(fixture))[5]
    selected = rows = 0
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader) != list(columns):
            raise ValueError("Projection export header mismatch")
        for actual, expected in zip(reader, projected_rows(fixture), strict=True):
            if actual != list(map(str, expected)):
                raise ValueError(f"Changed export at occurrence {rows}")
            rows += 1
            selected += expected[5] <= bound
    return (
        dict(seconds=elapsed, rows=rows, file_bytes=path.stat().st_size),
        bound,
        selected,
    )


def rewrite(db, path):
    """Measure a compact full SQLite copy, then compare all records and indexes."""
    start = perf_counter()
    db.execute("VACUUM INTO ?", (str(path),))
    elapsed = perf_counter() - start
    schema = "SELECT type,name,sql FROM sqlite_schema ORDER BY type,name"
    with closing(connect_readonly(path)) as copy:
        if (
            one(copy, "PRAGMA integrity_check") != ("ok",)
            or copy.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Invalid rewritten database")
        objects = list(db.execute(schema))
        if objects != list(copy.execute(schema)):
            raise ValueError("Changed schema after rewrite")
        counts = {}
        for kind, table, _ in objects:
            if kind != "table":
                continue
            quoted = table.replace('"', '""')
            query = f'SELECT * FROM "{quoted}" ORDER BY rowid'
            counts[table] = 0
            for a, b in zip(db.execute(query), copy.execute(query), strict=True):
                if a != b:
                    raise ValueError(f"Changed {table} after rewrite")
                counts[table] += 1
    return dict(seconds=elapsed, file_bytes=path.stat().st_size, counts=counts)


def qualify_blocks(root: Path, fixture: dict, repeats: int) -> dict:
    """Check one retained-ID chunk, filters, sharing, a full export and rewrite."""
    with (
        closing(connect_readonly(root / "blocks.sqlite")) as db,
        TemporaryDirectory(dir=root, prefix="exports-") as directory,
    ):
        dest = Path(directory)
        width = fixture["width"]
        search = fixture["searches"] - 1
        ordinal = width - 1
        name = f"synthetic-{search:06}"
        reader = Reader(db, "blocks")
        cycle, pair = divmod(search, len(fixture["orientations"]))
        final_key = (
            pair * fixture["memberships"]
            + cycle * (width - fixture["overlap"])
            + ordinal
        )
        seed = fixture["seed"]
        reference = (
            token("node", fixture["memberships"] - 1, seed),
            token("search", search, seed),
            token("candidate", final_key, seed),
        )
        membership = samples(
            lambda: reader.member_reference(name, ordinal), reference, repeats
        )
        if reader.candidates:
            raise ValueError("Reference check materialized scientific candidates")
        membership["decompressed_per_read"] = reader.decompressed // (repeats + 1)
        # The synthetic ID is deliberately outside the scientific codec.
        # Compare the selected packed occurrence's own origin independently.
        (data,) = one(
            db, "SELECT payload FROM snapshots WHERE content_id=?", reference[0]
        )
        payload = json.loads(reader.unpack(data))
        reader.restore(reference[0], "interface_candidate", payload)
        origin = payload["origin"]
        if (origin["search_id"], origin["ordinal"], payload["scientific_id"]) != (
            reference[1],
            ordinal,
            reference[2],
        ):
            raise ValueError("Selected occurrence changed")

        start = perf_counter()
        groups = dict(
            db.execute("""
            SELECT multiplicity,count(*) FROM (
              SELECT count(*) AS multiplicity FROM snapshots
              WHERE kind='interface_candidate' GROUP BY scientific_id
            ) GROUP BY multiplicity
        """)
        )
        grouping_s = perf_counter() - start
        # Compute the histogram from coverage of the sliding search windows.
        coverage = Counter()
        stride = width - fixture["overlap"]
        orientations = len(fixture["orientations"])
        for j in range(orientations):
            windows = len(range(j, fixture["searches"], orientations))
            if stride == 0:
                coverage[windows] += width
                continue
            for k in range(width + (windows - 1) * stride):
                first = max(0, (k - width) // stride + 1)
                last = min(windows - 1, k // stride)
                coverage[last - first + 1] += 1
        if groups != coverage:
            raise ValueError("Cross-search grouping mismatch")

        export, bound, selected = export_projections(
            db, dest / "candidates.csv", fixture
        )
        strain = samples(
            lambda: one(db, "SELECT count(*) FROM occurrences WHERE strain<=?", bound)[
                0
            ],
            selected,
            repeats,
        )
        return dict(
            membership=membership,
            strain=dict(bound=bound, rows=selected, **strain),
            grouping_s=grouping_s,
            multiplicities=groups,
            export=export,
            rewrite=rewrite(db, dest / "copy.sqlite"),
        )
