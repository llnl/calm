"""Compare public project saves and detached LiF/Li2O builds in fresh processes."""

from __future__ import annotations

from itertools import islice
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import calm
from calm.project.storage.store import SCHEMA_ID
from benchmarks.project_storage.__main__ import environment, fresh
from benchmarks.project_storage.measure import peak_rss_bytes, samples
from benchmarks.project_storage.workload import evidence, geometry, searches


def measure(path: Path, mode: str) -> dict:
    oracle = None
    if mode == "write":
        items = list(islice(searches(), 3))
        if [len(result) for _, result in items] != [60, 24, 429]:
            raise ValueError("Expected the three LiF/Li2O qualification searches")
        start = perf_counter()
        with calm.open_project(path) as project:
            for name, search in items:
                project.save(search, name=name)
        elapsed = perf_counter() - start
        peak = peak_rss_bytes()
        candidate = items[-1][1].candidates[428]
        built = geometry(candidate)
        if SCHEMA_ID == "calm.snapshot_project.v3":
            oracle = {
                name: tuple(evidence(c) for c in search.candidates)
                for name, search in items
            }
    else:
        with patch(
            "calm.interface.search.find_prototypes",
            side_effect=AssertionError("Repeated matching"),
        ):
            start = perf_counter()
            with calm.open_project(path) as project:
                if mode == "full":
                    candidate = project.load("tutorial-20").candidates[428]
                elif mode == "inventory":
                    query = project.candidates(search="tutorial-20")
                    (entry,) = query.page(offset=428, limit=1)
                    candidate = project.load(entry)
                else:
                    candidate = project._load_candidate("tutorial-20", ordinal=428)
            built = geometry(candidate)
            elapsed = perf_counter() - start
            peak = peak_rss_bytes()
    return dict(
        oracle=oracle,
        seconds=elapsed,
        peak_rss_bytes=peak,
        file_bytes=(path / "calm.sqlite").stat().st_size,
        geometry=built,
        member=evidence(candidate),
    )


def browse(path, oracle):
    """Exercise the public inventories without decoding a search or candidate."""
    from calm.project.storage import codecs

    wide = oracle["tutorial-20"]
    identities = {row.scientific_id for rows in oracle.values() for row in rows}
    occurrences = {row.occurrence_id for rows in oracle.values() for row in rows}
    threshold = wide[128].strain
    with (
        patch.object(
            codecs,
            "decode_candidate",
            side_effect=AssertionError("Unexpected candidate decode"),
        ),
        patch.object(
            codecs,
            "decode_search_result",
            side_effect=AssertionError("Unexpected search decode"),
        ),
        TemporaryDirectory(prefix="calm-p11-exports-") as output,
    ):
        start = perf_counter()
        with calm.open_project(path, read_only=True) as reader:
            opened = perf_counter() - start

            def counts():
                result = reader.summary()
                return result["candidates"], result["candidate_occurrences"]

            result = dict(
                open_s=opened,
                summary=samples(counts, (len(identities), len(occurrences)), 21),
            )
            source = reader.candidates(search="tutorial-20")
            for key, offset in (("first", 0), ("last", len(wide) - 10)):

                def page(offset=offset):
                    return [
                        row.details["occurrence_id"]
                        for row in source.page(offset=offset, limit=10)
                    ]

                result[key] = samples(
                    page, [c.occurrence_id for c in wide[offset : offset + 10]], 21
                )
            filtered = source.where("miller_a", "==", (1, 0, 0)).where(
                "strain", "<=", threshold
            )
            result["filter"] = samples(
                filtered.count,
                sum(
                    1 for c in wide if c.miller_a == (1, 0, 0) and c.strain <= threshold
                ),
                21,
            )
            result["group"] = samples(reader.candidates().count, len(identities), 21)
            positions = (428, 128, 127, 128)
            rows = [source.page(offset=i, limit=1)[0] for i in positions]
            start = perf_counter()
            graph = reader.lineage(rows[0], direction="downstream")
            result["reverse_s"] = perf_counter() - start
            assert any("tutorial-20" in node["names"] for node in graph.nodes)
            start = perf_counter()
            target = reader.export_manifest(Path(output) / "full.jsonl.gz")
            result["export_s"] = perf_counter() - start
            result["export_bytes"] = target.stat().st_size
            assert calm.verify_manifest(target)["status"] == "match"
        with calm.open_project(path) as project:
            start = perf_counter()
            fixed = project.create_selection("picked", rows)
            saved = fixed.page()
            result["selection_s"] = perf_counter() - start
            assert [entry.details["occurrence_id"] for entry in saved] == [
                wide[i].occurrence_id for i in positions
            ]
    return result


def main() -> None:
    if not __debug__:
        raise RuntimeError("Search study checks require assertions enabled.")
    print(json.dumps(dict(schema=SCHEMA_ID, environment=environment())), flush=True)
    for trial in range(3):
        with TemporaryDirectory(prefix="calm-p02-real-") as folder:
            path = Path(folder)
            modes = ["full"]
            if SCHEMA_ID in {"calm.snapshot_project.v2", "calm.snapshot_project.v3"}:
                modes.append("direct")
            if SCHEMA_ID == "calm.snapshot_project.v3":
                modes.append("inventory")
            offset = trial % len(modes)
            modes = modes[offset:] + modes[:offset]
            rows = {}
            for mode in ("write", *modes):
                measured = fresh(measure, path, mode)
                rows[mode] = dict(measured["result"], startup_s=measured["startup_s"])
            if any(
                r[k] != rows["write"][k]
                for r in rows.values()
                for k in ("member", "geometry", "file_bytes")
            ):
                raise ValueError(
                    "Member, detached build or file size changed after reopening"
                )
            oracle = rows["write"].pop("oracle")
            for mode in modes:
                rows[mode].pop("oracle")
            if oracle is not None:
                rows["browse"] = fresh(browse, path, oracle)
            print(json.dumps(rows, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
