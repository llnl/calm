"""Read-only checks for large seeded P01 studies, separate from writer timing."""

from __future__ import annotations

from contextlib import closing
from hashlib import sha256
from pathlib import Path
from random import Random
from time import perf_counter

from .layouts import connect_readonly, encode, one
from .measure import MEMBERS, distribution, samples
from .populations import token, verify


def probe(root: Path, layout: str, fixture: dict, repeats: int) -> dict:
    """Check search pages, random IDs, grouping, filtering and reverse edges."""
    width = fixture["width"]
    count = fixture["memberships"]
    seed = fixture["seed"]
    groups = len(fixture["orientations"])
    stride = width - fixture["overlap"]
    rng = Random(seed)
    start = perf_counter()
    with closing(connect_readonly(root / f"{layout}.sqlite")) as db:
        if one(db, "SELECT count(*) FROM names")[0] != fixture["searches"]:
            raise ValueError("Changed number of search names")
        results = dict(open_summary_s=perf_counter() - start)
        page_sql = (
            "SELECT m.ordinal,c.content_id,c.scientific_id "
            + MEMBERS
            + " WHERE n.name=? AND m.ordinal>=? ORDER BY m.ordinal LIMIT ?"
        )

        def page(search, first, length):
            return list(db.execute(page_sql, (f"synthetic-{search:06}", first, length)))

        def expected(search, first, length):
            cycle, pair = divmod(search, groups)
            return [
                (
                    j,
                    token("node", search * width + j, seed),
                    token("candidate", pair * count + cycle * stride + j, seed),
                )
                for j in range(first, min(first + length, width))
            ]

        for label, offset in (("first_page", 0), ("last_page", max(0, width - 10))):
            search = fixture["searches"] - 1
            results[label] = samples(
                lambda: page(search, offset, 10), expected(search, offset, 10), repeats
            )
        choices = [divmod(rng.randrange(count), width) for _ in range(repeats + 1)]
        # Each draw has a different expected ID. Keep oracle calculation untimed.
        checks = [(s, j, expected(s, j, 1)) for s, j in choices]
        timings = []
        for s, j, reference in checks:
            start = perf_counter()
            selected = page(s, j, 1)
            timings.append(1000 * (perf_counter() - start))
            if selected != reference:
                raise ValueError("Random membership changed")
        results["random_member"] = distribution(timings)

        # The last recipe from the first search appears in every later
        # window of that orientation which still covers ordinal width-1.
        sid = token("candidate", width - 1, seed)
        reference = [
            (f"synthetic-{s:06}", width - 1 - s // groups * stride)
            for s in range(0, fixture["searches"], groups)
            if s // groups * stride < width
        ]
        start = perf_counter()
        reverse = list(
            db.execute(
                "SELECT n.name,m.ordinal "
                + MEMBERS
                + " WHERE c.scientific_id=? ORDER BY n.name,m.ordinal",
                (sid,),
            )
        )
        results["reverse_s"] = perf_counter() - start
        if reverse != reference:
            raise ValueError("Reverse membership mismatch")
        results["reverse_rows"] = len(reverse)

        start = perf_counter()
        (unique,) = one(
            db,
            "SELECT count(DISTINCT scientific_id) FROM snapshots WHERE kind='interface_candidate'",
        )
        results["distinct_s"] = perf_counter() - start
        if unique != fixture["unique_recipes"]:
            raise ValueError("Unexpected number of distinct scientific IDs")
        results["unique_ids"] = unique
        # Compare a selective orientation against an independent count of
        # searches in the corresponding round-robin group.
        if groups > 1:
            pair = groups - 1
            hkl = encode(fixture["orientations"][pair]["millers"])
            if layout == "snapshot":
                query = """SELECT count(*) FROM snapshots WHERE kind='interface_candidate'
                    AND json_array(json_extract(payload,'$.recipe.miller_a'),
                                   json_extract(payload,'$.recipe.miller_b'))=?"""
            else:
                query = "SELECT count(*) FROM occurrences WHERE orientation=?"
            start = perf_counter()
            (matched,) = one(db, query, hkl)
            results["orientation_s"] = perf_counter() - start
            if matched != len(range(pair, fixture["searches"], groups)) * width:
                raise ValueError("Orientation count mismatch")
            results["orientation_rows"] = matched
    return results


def check_replay(root: Path, layout: str, fixture: dict, previous: dict | None) -> dict:
    """A byte-identical repeat inherits the first complete graph audit."""
    digest = sha256()
    with (root / f"{layout}.sqlite").open("rb") as stream:
        while data := stream.read(1024 * 1024):
            digest.update(data)
    checksum = digest.hexdigest()
    reused = previous is not None and previous["sha256"] == checksum
    audit = previous["audit"] if reused else verify(root, layout, fixture)
    return dict(sha256=checksum, reused=reused, audit=audit)
