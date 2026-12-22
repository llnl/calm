"""Run a bounded P01 pilot with fresh writers and independent, read-only readers."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
from importlib.metadata import version
import json
import multiprocessing
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
import zlib

from .candidates import qualify_blocks
from .layouts import LAYOUTS
from .measure import (
    DEFAULT_BATCH,
    checked_read,
    describe,
    direct_read,
    read,
    replay,
    worker,
)
from .populations import generate, seed_project, verify
from .studies import check_replay, probe
from .workload import prepare, production_member, reopen


def fresh(operation, *args) -> dict:
    start = perf_counter()
    with ProcessPoolExecutor(
        max_workers=1, mp_context=multiprocessing.get_context("spawn")
    ) as pool:
        return pool.submit(worker, start, operation, *args).result()


def trial(
    root: Path, reduced: bool, samples: int, offset: int, batch_size: int
) -> dict:
    control = fresh(prepare, root, reduced)
    oracle = control["result"].pop("oracle")
    builds = control["result"].pop("builds")
    fixture = describe(root, oracle)
    baseline = fresh(checked_read, production_member, root, oracle, builds)
    full = fresh(checked_read, reopen, root, oracle)
    layouts = {}
    for layout in LAYOUTS[offset:] + LAYOUTS[:offset]:
        write = fresh(replay, root, layout, batch_size)
        direct = fresh(checked_read, direct_read, root, layout, oracle, builds)
        audit = fresh(checked_read, read, root, layout, oracle, builds, samples)
        layouts[layout] = dict(write=write, direct=direct, audit=audit)
    return dict(
        fixture=fixture,
        prepare=control,
        production_direct=baseline,
        production_full=full,
        layouts=layouts,
    )


def scale(args, metadata, trial_log) -> list:
    """Generate once per size and rotate writer order for independent trials."""
    selected = (args.layout,) if args.layout else LAYOUTS
    experiments = []
    with TemporaryDirectory(prefix="calm-p01-seed-") as location:
        source = seed_project(Path(location), mixed=args.mixed_orientations)
        for count in args.populations:
            with TemporaryDirectory(prefix="calm-p01-scale-") as directory:
                root = Path(directory)
                available = shutil.disk_usage(root).free
                # Reference, one replay, journal and working space. Check before
                # allocating a larger fixture and after measuring each prefix.
                if available < count * 65536 + 64 * 2**20:
                    raise OSError(f"Insufficient working space for {count} memberships")
                fixture = fresh(
                    generate, root, source, count, args.width, args.overlap, args.seed
                )
                print(
                    f"Prepared {fixture['result']['searches']} × {args.width}, "
                    f"{fixture['result']['unique_recipes']} distinct recipes",
                    file=sys.stderr,
                    flush=True,
                )
                trials = []
                for i in range(args.trials):
                    offset = i % len(selected)
                    layouts = {}
                    for layout in selected[offset:] + selected[:offset]:
                        write = fresh(replay, root, layout, args.batch_size)
                        if args.study_checks:
                            checks = fresh(
                                probe, root, layout, fixture["result"], args.samples
                            )
                            previous = (
                                trials[0][layout]["audit"]["result"] if trials else None
                            )
                            audit = fresh(
                                check_replay, root, layout, fixture["result"], previous
                            )
                            layouts[layout] = dict(
                                write=write, audit=audit, queries=checks
                            )
                            if args.layout == "blocks":
                                layouts[layout]["candidate_checks"] = fresh(
                                    qualify_blocks,
                                    root,
                                    fixture["result"],
                                    args.samples,
                                )
                        else:
                            audit = fresh(verify, root, layout, fixture["result"])
                            layouts[layout] = dict(write=write, audit=audit)
                        if trial_log is not None:
                            record = dict(
                                metadata=metadata,
                                fixture=fixture,
                                trial=i + 1,
                                layout=layout,
                                measurements=layouts[layout],
                            )
                            print(
                                json.dumps(record, allow_nan=False),
                                file=trial_log,
                                flush=True,
                            )
                        (root / f"{layout}.sqlite").unlink()
                        print(
                            f"{count} occurrences, trial {i + 1}, {layout} verified "
                            f"in {write['result']['through_close_s']:.2f} s writer time, "
                            f"{write['result']['writer_peak_rss_bytes'] / 2**20:.1f} MiB RSS, "
                            f"{write['result']['file_bytes'] / 2**30:.3f} GiB file",
                            file=sys.stderr,
                            flush=True,
                        )
                    trials.append(layouts)
                experiments.append(
                    dict(free_bytes=available, fixture=fixture, trials=trials)
                )
    return experiments


def environment() -> dict:
    return dict(
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        dirty=subprocess.check_output(
            ["git", "status", "--short"], text=True
        ).splitlines(),
        python=sys.version,
        platform=platform.platform(),
        cpus=os.cpu_count(),
        sqlite=sqlite3.sqlite_version,
        zlib=zlib.ZLIB_RUNTIME_VERSION,
        packages={
            p: version(p) for p in ("numpy", "scipy", "ase", "spglib", "sqlalchemy")
        },
        threads={
            k: os.environ.get(k)
            for k in (
                "OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "MKL_NUM_THREADS",
                "VECLIB_MAXIMUM_THREADS",
            )
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reduced", action="store_true", help="Only the nine B05 cases"
    )
    parser.add_argument(
        "--samples", type=int, default=21, help="Warm samples per query"
    )
    parser.add_argument(
        "--trials", type=int, default=1, help="Independent matched repetitions"
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH,
        help="Maximum rows per statement batch",
    )
    parser.add_argument(
        "--populations",
        nargs="+",
        type=int,
        help="Seeded storage stress counts in place of scientific controls",
    )
    parser.add_argument(
        "--width", type=int, default=1000, help="Occurrences per synthetic search"
    )
    parser.add_argument(
        "--overlap",
        type=int,
        default=250,
        help="Recipes shared by successive searches of each ordered surface pair",
    )
    parser.add_argument("--seed", type=int, default=20261216)
    parser.add_argument(
        "--layout", choices=LAYOUTS, help="Replay only this population layout"
    )
    parser.add_argument(
        "--trial-log",
        type=Path,
        help="Create a new JSON Lines file with each verified population replay",
    )
    parser.add_argument(
        "--mixed-orientations",
        action="store_true",
        help="Cycle through five ordered LiF/Li2O surface pairs for seeded populations",
    )
    parser.add_argument(
        "--study-checks",
        action="store_true",
        help="Exercise storage queries and verify identical repetitions by file digest",
    )
    args = parser.parse_args()
    if (
        args.mixed_orientations or args.study_checks or args.layout or args.trial_log
    ) and not args.populations:
        parser.error("population options require --populations")
    if args.batch_size < 1:
        parser.error("batch size must be positive")
    if args.populations and (
        args.reduced
        or args.width < 1
        or not 0 <= args.overlap <= args.width
        or any(n <= 0 or n % args.width for n in args.populations)
    ):
        parser.error("use whole synthetic searches, a valid overlap and no --reduced")
    if args.samples < 1 or args.trials < 1:
        parser.error("samples and trials must be positive")

    metadata = environment()
    if args.populations:
        with (
            args.trial_log.open("x", encoding="utf-8")
            if args.trial_log
            else nullcontext()
        ) as log:
            populations = scale(args, metadata, log)
        print(
            json.dumps(
                dict(metadata=metadata, populations=populations),
                indent=2,
                allow_nan=False,
            )
        )
        return
    trials = []
    for i in range(args.trials):
        with TemporaryDirectory(prefix="calm-p01-") as directory:
            root = Path(directory)
            metadata.setdefault("free_bytes", shutil.disk_usage(root).free)
            trials.append(
                trial(
                    root, args.reduced, args.samples, i % len(LAYOUTS), args.batch_size
                )
            )
    if len({t["fixture"]["roots_sha256"] for t in trials}) != 1:
        raise ValueError("Matched trials produced different scientific graphs")
    print(json.dumps(dict(metadata=metadata, trials=trials), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
