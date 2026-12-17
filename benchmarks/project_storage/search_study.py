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
from benchmarks.project_storage.measure import peak_rss_bytes
from benchmarks.project_storage.workload import evidence, geometry, searches


def measure(path: Path, mode: str) -> dict:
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
    else:
        with patch(
            "calm.interface.search.find_prototypes",
            side_effect=AssertionError("Repeated matching"),
        ):
            start = perf_counter()
            with calm.open_project(path) as project:
                candidate = (
                    project.load("tutorial-20").candidates[428]
                    if mode == "full"
                    else project._load_candidate("tutorial-20", ordinal=428)
                )
            built = geometry(candidate)
            elapsed = perf_counter() - start
            peak = peak_rss_bytes()
    return dict(
        seconds=elapsed,
        peak_rss_bytes=peak,
        file_bytes=(path / "calm.sqlite").stat().st_size,
        geometry=built,
        member=evidence(candidate),
    )


def main() -> None:
    print(json.dumps(dict(schema=SCHEMA_ID, environment=environment())), flush=True)
    for trial in range(3):
        with TemporaryDirectory(prefix="calm-p02-real-") as folder:
            path = Path(folder)
            modes = ["full"]
            if SCHEMA_ID == "calm.snapshot_project.v2":
                modes.append("direct")
            if trial % 2:
                modes.reverse()
            rows = {k: fresh(measure, path, k)["result"] for k in ("write", *modes)}
            if any(
                r[k] != rows["write"][k]
                for r in rows.values()
                for k in ("member", "geometry", "file_bytes")
            ):
                raise ValueError(
                    "Member, detached build or file size changed after reopening"
                )
            print(json.dumps(rows, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
