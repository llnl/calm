"""P01 structure and final-result storage benchmark on disposable databases."""

from __future__ import annotations

import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from .emt import prepare_control, verify_control
from .layouts import connect_readonly, initialize, one
from .measure import DEFAULT_BATCH, MEMBERS, footprint, peak_rss_bytes, replay, samples
from .populations import generate, token, verify
from .structures import (
    INSERT,
    State,
    floats,
    initialize_states,
    pack,
    read_state,
    unpack,
)

MIXED = ("mixed", "mixed-labels")
CASES = ("raw", "geometry", "labels", "partial", "blocks", *MIXED)


def encoding(case: str) -> str:
    if case in ("labels", "mixed-labels"):
        return "labels"
    return "raw" if case == "raw" else "zlib"


SEED = 20261216


def seed_states(root: Path, template: State, count: int, seed: int) -> dict:
    """Perturb a real 500-atom in-plane repeat to create synthetic storage inputs."""
    positions = np.frombuffer(template.positions, "<f8").reshape(-1, 3)
    cell = np.frombuffer(template.cell, "<f8").reshape(3, 3)
    if template.natoms != 500:
        raise ValueError("Expected 500 atoms in the structure fixture")
    rng = np.random.default_rng(seed)
    digest = sha256()
    source = root / "input.sqlite"
    source.touch(exist_ok=False)
    with (
        closing(connect_readonly(root / "control.calm" / "calm.sqlite")) as control,
        closing(sqlite3.connect(source)) as db,
    ):
        initialize(db, control, "blocks")
        with db:
            initialize_states(db, "raw")
            for i in range(count):
                # Deliberately synthetic displacements, strains and final quantities.
                scale = rng.uniform(0.99, 1.01, 3)
                limited = i % 10 == 9
                state = State(
                    i,
                    token("structure", i, seed),
                    None,
                    "nonconverged" if limited else "completed",
                    "maximum_steps_reached" if limited else "converged",
                    token("calculator", 0, seed),
                    float(rng.normal(32, 1)),
                    template.natoms,
                    floats(cell * scale, (3, 3)),
                    template.pbc,
                    floats(rng.normal(0, 0.01, 6), (6,)),
                    template.numbers,
                    template.side_b,
                    floats(
                        positions * scale + rng.normal(0, 0.025, (500, 3)),
                        (500, 3),
                    ),
                    floats(
                        rng.normal(0, 0.05 if limited else 0.003, (500, 3)), (500, 3)
                    ),
                )
                row = pack(state, "raw")
                digest.update(row[-1])
                db.execute(INSERT, row)
    return dict(
        count=count,
        atoms=500,
        seed=seed,
        sha256=digest.hexdigest(),
        input_bytes=source.stat().st_size,
    )


def retained(state: State, case: str, seed: int) -> State:
    """Apply a matched storage policy without computing any extra quantities."""
    if case == "geometry":
        return state.as_built()
    if case in MIXED:
        return state._replace(parent=token("node", state.ordinal, seed))
    if case == "partial":
        subset = state.ordinal % 4
        if subset == 0:
            return state.as_built()
        if subset == 1:
            return state._replace(
                status="completed", termination=None, forces=None, stress=None
            )
        if subset == 2:
            return state._replace(stress=None)
    if case not in CASES:
        raise ValueError("Unknown structure case")
    return state


def copy_states(source, db, case, seed):
    """One transaction, with at most one batch of source and encoded rows."""
    codec = encoding(case)
    start = perf_counter()
    read_s = encode_s = insert_s = 0.0
    count = 0
    with db:
        initialize_states(db, codec)
        cursor = source.execute("SELECT * FROM final_states ORDER BY ordinal")
        while True:
            before = perf_counter()
            rows = cursor.fetchmany(DEFAULT_BATCH)
            if not rows:
                break
            fetched = perf_counter()
            payload = [
                pack(retained(unpack(row, "raw"), case, seed), codec) for row in rows
            ]
            ready = perf_counter()
            db.executemany(INSERT, payload)
            read_s += fetched - before
            encode_s += ready - fetched
            insert_s += perf_counter() - ready
            count += len(rows)
            del rows, payload
        inserted = perf_counter()
    return dict(
        rows=count,
        copy_s=inserted - start,
        read_s=read_s,
        encode_s=encode_s,
        insert_s=insert_s,
        commit_s=perf_counter() - inserted,
    )


def write_case(root: Path, case: str, seed: int) -> dict:
    path = root / "blocks.sqlite"
    candidate = None
    if case in MIXED:
        candidate = replay(root, "blocks")
    else:
        path.touch(exist_ok=False)
    start = perf_counter()
    with (
        closing(connect_readonly(root / "input.sqlite")) as source,
        closing(connect_readonly(root / "control.calm" / "calm.sqlite")) as control,
        closing(sqlite3.connect(path)) as db,
    ):
        if candidate is None:
            initialize(db, control, "blocks")
        else:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
        settings = {
            k: one(db, f"PRAGMA {k}")[0]
            for k in (
                "journal_mode",
                "synchronous",
                "foreign_keys",
                "page_size",
                "cache_size",
            )
        }
        stats = copy_states(source, db, case, seed)
    states_s = perf_counter() - start
    peak = peak_rss_bytes()
    through_close_s = states_s + (candidate["through_close_s"] if candidate else 0.0)
    size = footprint(path)
    fields = (
        "cell_A",
        "pbc",
        "stress_eV_A3",
        "numbers",
        "side_b",
        "positions_A",
        "forces_eV_A",
    )
    with closing(connect_readonly(path)) as db:
        lengths = one(
            db,
            "SELECT "
            + ",".join(f"total(length({f}))" for f in fields)
            + " FROM final_states",
        )
    return dict(
        **stats,
        settings=settings,
        states_s=states_s,
        through_close_s=through_close_s,
        writer_peak_rss_bytes=peak,
        candidate_s=candidate["through_close_s"] if candidate else 0,
        candidate_bytes=candidate["file_bytes"] if candidate else 0,
        array_bytes=dict(zip(fields, map(int, lengths), strict=True)),
        **size,
    )


def verify_case(
    root: Path, case: str, fixture: dict, population: dict, repeats: int
) -> dict:
    """Independently reopen and compare all scalar fields, arrays and links."""
    path = root / "blocks.sqlite"
    seed = fixture["seed"]
    count = fixture["count"]
    with (
        closing(connect_readonly(root / "input.sqlite")) as source,
        closing(connect_readonly(path)) as db,
    ):
        last = retained(read_state(source, count - 1), case, seed)
        direct = samples(lambda: read_state(db, count - 1), last, repeats)
        if (
            one(db, "PRAGMA integrity_check") != ("ok",)
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Invalid state database")
        if one(db, "SELECT version,encoding FROM state_format") != (
            1,
            encoding(case),
        ):
            raise ValueError("Changed state encoding")
        sql = "SELECT * FROM final_states ORDER BY ordinal"
        digest = sha256()
        restored = sha256()
        for i, (original, stored) in enumerate(
            zip(source.execute(sql), db.execute(sql), strict=True)
        ):
            state = unpack(stored, encoding(case))
            expected = retained(unpack(original, "raw"), case, seed)
            if (
                state != expected
                or state.ordinal != i
                or state.natoms != fixture["atoms"]
            ):
                raise ValueError(f"State {i} changed")
            digest.update(original[-1])
            restored.update(stored[-1])
        if digest.hexdigest() != fixture["sha256"]:
            raise ValueError("Changed fixture")
        counts = one(
            db,
            """SELECT count(*),count(energy_eV),count(forces_eV_A),count(stress_eV_A3),
                         count(parent),sum(status='nonconverged') FROM final_states""",
        )
        if counts[0] != count or counts[4] != (count if case in MIXED else 0):
            raise ValueError("Wrong state or link count")
        if case in MIXED:
            # Reconstruct expected named membership independently of the FK.
            links = (
                "SELECT f.ordinal,n.name,m.ordinal "
                + MEMBERS
                + """
                    JOIN final_states f ON f.parent=c.content_id ORDER BY f.ordinal"""
            )
            for i, row in zip(range(count), db.execute(links), strict=True):
                s, j = divmod(i, population["width"])
                if row != (i, f"synthetic-{s:06}", j):
                    raise ValueError("Changed candidate link")
    audit = verify(root, "blocks", population) if case in MIXED else None
    return dict(
        counts=counts, sha256=restored.hexdigest(), direct=direct, candidates=audit
    )


def run(count, trials, repeats, log, cases):
    from .__main__ import environment, fresh

    metadata = environment()
    with TemporaryDirectory(prefix="calm-p01-states-") as directory:
        root = Path(directory)
        free = shutil.disk_usage(root).free
        if free < 128 * 2**20 + count * 160000:
            raise OSError("Insufficient space for structure study")
        real = root / "real"
        real.mkdir()
        control = fresh(prepare_control, real)
        states = control["result"].pop("states")
        check = fresh(verify_control, real, states)
        population = fresh(
            generate,
            root,
            real / "control.calm" / "calm.sqlite",
            count,
            count // 10,
            count // 40,
            SEED,
        )
        fixture = fresh(seed_states, root, states["repeat"], count, SEED)
        setup = dict(
            metadata=metadata,
            free_bytes=free,
            control=control,
            check=check,
            population=population,
            fixture=fixture,
        )
        print(json.dumps(setup, allow_nan=False), file=log, flush=True)
        print(
            f"Cu/Ni controls verified. Prepared {count} structures and {count} candidates.",
            file=sys.stderr,
            flush=True,
        )
        for i in range(trials):
            offset = (i * max(1, (len(cases) + 1) // 3)) % len(cases)
            for case in cases[offset:] + cases[:offset]:
                write = fresh(write_case, root, case, SEED)
                audit = fresh(
                    verify_case,
                    root,
                    case,
                    fixture["result"],
                    population["result"],
                    repeats,
                )
                print(
                    json.dumps(
                        dict(trial=i + 1, case=case, write=write, audit=audit),
                        allow_nan=False,
                    ),
                    file=log,
                    flush=True,
                )
                (root / "blocks.sqlite").unlink()
                w = write["result"]
                print(
                    f"Verified trial {i + 1} {case}, {w['through_close_s']:.3f} s, "
                    f"{w['writer_peak_rss_bytes'] / 2**20:.1f} MiB RSS, {w['file_bytes'] / 2**20:.2f} MiB file",
                    file=sys.stderr,
                    flush=True,
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--samples", type=int, default=21)
    parser.add_argument("--trial-log", type=Path, required=True)
    parser.add_argument("--cases", choices=CASES, nargs="+", default=CASES)
    args = parser.parse_args()
    if len(set(args.cases)) != len(args.cases):
        parser.error("Use distinct storage cases")
    if args.count < 40 or args.count % 10 or min(args.trials, args.samples) < 1:
        parser.error(
            "Use at least 40 structures in ten equal searches and positive trials and samples"
        )
    with args.trial_log.open("x", encoding="utf-8") as log:
        run(args.count, args.trials, args.samples, log, tuple(args.cases))


if __name__ == "__main__":
    main()
