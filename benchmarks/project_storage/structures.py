"""Disposable P01 final-state records. Never ask a calculator for extra properties."""

from __future__ import annotations

from hashlib import sha256
import sqlite3
from typing import NamedTuple
import zlib

import numpy as np

from .layouts import encode, one

# All authoritative real arrays are little-endian binary64. Cells have ASE rows.
# The last four fields may be stored as independent zlib streams.
SCHEMA = """
CREATE TABLE final_states(
    ordinal INTEGER PRIMARY KEY,
    structure_id TEXT NOT NULL,
    parent TEXT REFERENCES snapshots(content_id),
    status TEXT NOT NULL,
    termination TEXT,
    calculator_uid TEXT,
    energy_eV REAL,
    natoms INTEGER NOT NULL CHECK(natoms>0),
    cell_A BLOB NOT NULL,
    pbc BLOB NOT NULL,
    stress_eV_A3 BLOB,
    numbers BLOB NOT NULL,
    side_b BLOB NOT NULL,
    positions_A BLOB NOT NULL,
    forces_eV_A BLOB,
    digest BLOB NOT NULL
)
"""
INSERT = "INSERT INTO final_states VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"


class State(NamedTuple):
    """Uncompressed row. Optional arrays use SQL NULL, including missing stress."""

    ordinal: int
    structure_id: str
    parent: str | None
    status: str
    termination: str | None
    calculator_uid: str | None
    energy_eV: float | None
    natoms: int
    cell: bytes
    pbc: bytes
    stress: bytes | None
    numbers: bytes
    side_b: bytes
    positions: bytes
    forces: bytes | None

    def digest(self) -> bytes:
        h = sha256(encode(self[:8]).encode())
        for block in self[8:]:
            h.update(b"0" if block is None else b"1" + block)
        return h.digest()

    def as_built(self) -> State:
        return self._replace(
            status="built",
            termination=None,
            calculator_uid=None,
            energy_eV=None,
            forces=None,
            stress=None,
        )


def floats(value, shape) -> bytes:
    array = np.asarray(value, dtype="<f8")
    if array.shape != shape or not np.isfinite(array).all():
        raise ValueError(f"Expected finite values with shape {shape}")
    return array.tobytes()


def capture(
    ordinal,
    structure_id,
    atoms,
    side_b,
    *,
    parent=None,
    status="built",
    termination=None,
    calculator_uid=None,
    results=None,
) -> State:
    """Capture raw cached ASE data. Stress uses xx, yy, zz, yz, xz, xy in eV/Å³."""
    n = len(atoms)
    mask = np.asarray(side_b)
    if mask.shape != (n,) or not np.isin(mask, [0, 1]).all() or not 0 < mask.sum() < n:
        raise ValueError("Invalid ordered side mask")
    cache = {} if results is None else results
    energy = cache.get("energy")
    if energy is not None and not np.isfinite(float(energy)):
        raise ValueError("Non-finite total energy")
    return State(
        ordinal,
        structure_id,
        parent,
        status,
        termination,
        calculator_uid,
        None if energy is None else float(energy),
        n,
        floats(atoms.cell.array, (3, 3)),
        np.asarray(atoms.pbc, dtype="u1").tobytes(),
        None if cache.get("stress") is None else floats(cache["stress"], (6,)),
        np.asarray(atoms.numbers, dtype="<u2").tobytes(),
        mask.astype("u1").tobytes(),
        floats(atoms.positions, (n, 3)),
        None if cache.get("forces") is None else floats(cache["forces"], (n, 3)),
    )


def initialize_states(db: sqlite3.Connection, codec: str) -> None:
    if codec not in ("zlib", "labels", "raw"):
        raise ValueError("Unknown state encoding")
    db.execute(SCHEMA)
    db.execute(
        "CREATE INDEX state_parent ON final_states(parent) WHERE parent IS NOT NULL"
    )
    db.execute(
        "CREATE TABLE state_format(version INTEGER PRIMARY KEY, encoding TEXT NOT NULL)"
    )
    db.execute("INSERT INTO state_format VALUES (1,?)", (codec,))


def pack(state: State, codec: str) -> tuple:
    if codec == "labels":
        return (
            *state[:-4],
            zlib.compress(state.numbers),
            zlib.compress(state.side_b),
            state.positions,
            state.forces,
            state.digest(),
        )
    if codec == "raw":
        return (*state, state.digest())
    if codec != "zlib":
        raise ValueError("Unknown state encoding")
    return (
        *state[:-4],
        *(zlib.compress(x) if x is not None else None for x in state[-4:]),
        state.digest(),
    )


def unpack(row, codec: str) -> State:
    state = State(*row[:-1])
    try:
        if codec == "labels":
            state = state._replace(
                numbers=zlib.decompress(state.numbers),
                side_b=zlib.decompress(state.side_b),
            )
        elif codec == "zlib":
            state = State(
                *state[:-4],
                *(zlib.decompress(x) if x is not None else None for x in state[-4:]),
            )
        elif codec != "raw":
            raise ValueError("Unknown state encoding")
    except zlib.error as exc:
        raise ValueError("Corrupt final-state block") from exc
    n = state.natoms
    sizes = (72, 3, 48, 2 * n, n, 24 * n, 24 * n)
    if any(
        block is not None and len(block) != size
        for block, size in zip(state[8:], sizes, strict=True)
    ):
        raise ValueError("Incorrect final-state block size")
    if state.digest() != row[-1]:
        raise ValueError("Changed final-state digest")
    return state


def read_state(db: sqlite3.Connection, ordinal: int) -> State:
    version, codec = one(db, "SELECT version,encoding FROM state_format")
    if version != 1 or codec not in ("raw", "zlib", "labels"):
        raise ValueError("Unknown final-state encoding")
    return unpack(one(db, "SELECT * FROM final_states WHERE ordinal=?", ordinal), codec)
