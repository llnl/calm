"""Private P01 transport fixture. Workers receive only their own job file."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from functools import cached_property
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import Struct
from time import perf_counter

import numpy as np

POLICIES = ("end", "result", "periodic")
STATUSES = ("completed", "interrupted", "failed", "unconverged")
WIDTH = 100
# Fixed synthetic payload: raw energy, ASE cell, six stresses, positions and forces.
# The 500-atom composition and side order are shared in the declaration.
VALUES = 1 + 9 + 6 + 500 * 6
HEADER = Struct("<III")  # start within job, number of items, payload bytes
DIGEST_SIZE = sha256().digest_size
ITEM = Struct("<IIB")  # global item, attempt number, status
MAGIC = b"P01-job-v1\n"


@dataclass(frozen=True)
class Job:
    index: int
    items: tuple[int, ...]
    attempt: int = 1
    model: str = "synthetic-v1"
    settings: str = "fixed-cell-v1"
    revision: str = "Cu250-Ni250-ordered-v1"
    seed: int = 20261216
    version: int = 1

    def __post_init__(self):
        if (
            type(self.version) is not int
            or self.version != 1
            or type(self.index) is not int
            or self.index < 0
            or type(self.attempt) is not int
            or self.attempt < 1
            or type(self.seed) is not int
            or self.seed < 0
            or not all(
                isinstance(x, str) and x
                for x in (self.model, self.settings, self.revision)
            )
            or not isinstance(self.items, tuple)
            or not 0 < len(self.items) <= WIDTH
            or any(type(i) is not int or i < 0 for i in self.items)
            or len(set(self.items)) != len(self.items)
        ):
            raise ValueError("Invalid job declaration")

    def data(self) -> bytes:
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":")).encode()

    @classmethod
    def read(cls, path):
        raw = path.read_bytes()
        data = json.loads(raw)
        data["items"] = tuple(data["items"])
        job = cls(**data)
        if job.data() != raw:
            raise ValueError("Changed job encoding")
        return job

    @cached_property
    def binding(self):
        return MAGIC + sha256(self.data()).digest()


def jobs(count: int) -> list[Job]:
    if count < WIDTH or count % WIDTH:
        raise ValueError("Expected whole 100-item jobs")
    return [
        Job(start // WIDTH, tuple(range(start, start + WIDTH)))
        for start in range(0, count, WIDTH)
    ]


def outcome(item: int) -> str:
    """Disperse the specified 80/10/6/4 status mix within each job."""
    slot = item * 37 % WIDTH
    if slot < 80:
        return "completed"
    if slot < 90:
        return "interrupted"
    return "failed" if slot < 96 else "unconverged"


def result(job: Job, item: int) -> tuple[str, bytes]:
    """Inexpensive deterministic storage inputs, with no calculator or project."""
    status = outcome(item) if job.attempt == 1 else "completed"
    if status in ("failed", "interrupted"):
        return status, b""
    rng = np.random.default_rng([job.seed, item, job.attempt])
    values = rng.standard_normal(VALUES).astype("<f8", copy=False)
    values[1:10] = np.diag([12.5, 12.5, 36.9]).ravel()
    return status, values.tobytes()


def frame(job: Job, start: int, records: list[bytes]) -> bytes:
    body = b"".join(records)
    header = HEADER.pack(start, len(records), len(body))
    # Check the length before using it to classify an incomplete final write.
    prefix = header + sha256(job.binding + header).digest()
    return prefix + body + sha256(job.binding + header + body).digest()


def execute(job: Job, path: Path, policy: str) -> dict:
    """Write a new append-only job file. Clock ticks model item cost for reproducibility."""
    if policy not in POLICIES:
        raise ValueError("Unknown checkpoint policy")
    sizes = []
    pending = []
    elapsed = 0
    flush_s = compute_s = 0.0
    offset = 0
    with path.open("xb") as stream:
        stream.write(job.binding)
        for position, item in enumerate(job.items, 1):
            before = perf_counter()
            status, data = result(job, item)
            pending.append(ITEM.pack(item, job.attempt, STATUSES.index(status)) + data)
            compute_s += perf_counter() - before
            # First 40 items cost one logical second each, later items cost three.
            elapsed += 1 if position <= 40 else 3
            due = policy == "result" or (
                policy == "periodic" and (elapsed >= 30 or len(pending) >= 20)
            )
            if not due and position < len(job.items):
                continue
            before = perf_counter()
            chunk = frame(job, offset, pending)
            stream.write(chunk)
            stream.flush()
            os.fsync(stream.fileno())
            sizes.append(len(chunk))
            flush_s += perf_counter() - before
            offset = position
            pending.clear()
            elapsed = 0
    return dict(
        bytes=path.stat().st_size, frames=sizes, flush_s=flush_s, compute_s=compute_s
    )


def checkpoints(stream, job: Job):
    """Yield only complete verified frames. A torn tail leaves its prefix usable."""
    if stream.read(len(job.binding)) != job.binding:
        raise ValueError("Foreign or invalid job")
    start = 0
    while start < len(job.items):
        header = stream.read(HEADER.size)
        if len(header) < HEADER.size:
            return
        signature = stream.read(DIGEST_SIZE)
        if len(signature) < DIGEST_SIZE:
            return
        if signature != sha256(job.binding + header).digest():
            raise ValueError("Checkpoint header checksum mismatch")
        offset, n, length = HEADER.unpack(header)
        if (
            offset != start
            or not 1 <= n <= len(job.items) - start
            or not ITEM.size * n <= length <= (ITEM.size + VALUES * 8) * n
        ):
            raise ValueError("Invalid checkpoint header")
        body = stream.read(length)
        digest = stream.read(DIGEST_SIZE)
        if len(body) != length or len(digest) != DIGEST_SIZE:
            return
        if digest != sha256(job.binding + header + body).digest():
            raise ValueError("Checkpoint checksum mismatch")
        records = []
        cursor = 0
        for expected in job.items[start : start + n]:
            if cursor + ITEM.size > len(body):
                raise ValueError("Missing checkpoint item")
            item, attempt, code = ITEM.unpack_from(body, cursor)
            cursor += ITEM.size
            if item != expected or attempt != job.attempt or code >= len(STATUSES):
                raise ValueError("Unexpected item, attempt or status")
            status = STATUSES[code]
            size = VALUES * 8 if status in ("completed", "unconverged") else 0
            data = body[cursor : cursor + size]
            if len(data) != size or not np.isfinite(np.frombuffer(data, "<f8")).all():
                raise ValueError("Invalid final result")
            cursor += size
            records.append((item, attempt, status, data))
        if cursor != len(body):
            raise ValueError("Trailing checkpoint data")
        yield records
        start += n
    if stream.read(1):
        raise ValueError("Unexpected data after job")


def torn_copy(source: Path, destination: Path, job: Job, position: int):
    """Reproduce a short write halfway into the specified one-based record."""
    if not 1 <= position <= len(job.items):
        raise ValueError("Bad interruption position")
    with source.open("rb") as stream:
        end = len(job.binding)
        for records in checkpoints(stream, job):
            if position > len(records):
                position -= len(records)
                end = stream.tell()
                continue
            size = (
                end
                + HEADER.size
                + DIGEST_SIZE
                + sum(ITEM.size + len(r[3]) for r in records[: position - 1])
            )
            size += (ITEM.size + len(records[position - 1][3])) // 2
            stream.seek(0)
            with destination.open("xb") as out:
                out.write(stream.read(size))
                out.flush()
                os.fsync(out.fileno())
            return
    raise ValueError("Incomplete source job")
