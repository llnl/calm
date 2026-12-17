"""Append-only, job-bound result frames. Checksums detect damage, not authorship."""

from __future__ import annotations

from hashlib import sha256
import json
import os
from struct import Struct
from tempfile import SpooledTemporaryFile
import zlib

from calm.project.batch.plan import pack
from calm.project.storage.store import _strict_object

_MAGIC = b"CALMJOB1"
_FIELDS = Struct(">QQQ32s")


class Incomplete(ValueError):
    """The last expected frame was never fully written."""


def binding(plan_id, job):
    return _MAGIC + sha256(pack([plan_id, job])).digest()


class Writer:
    """Spill large pending frames locally while sending only committed increments."""

    def __init__(self, stream, plan_id, job, scratch):
        self.stream = stream
        self.key = binding(plan_id, job)
        stream.write(self.key)
        stream.flush()
        self.buffer = SpooledTemporaryFile(max_size=4 * 1024**2, dir=scratch)
        self.sizes = []
        self.start = 0
        self._reset()

    def _reset(self):
        self.buffer.seek(0)
        self.buffer.truncate()
        self.count = 0
        self.digest = sha256()
        self.compressor = zlib.compressobj(level=3)

    def _write(self, data):
        self.digest.update(data)
        self.buffer.write(data)

    def append(self, row):
        self._write(self.compressor.compress(pack(row) + b"\n"))
        self.count += 1

    def flush(self):
        if not self.count:
            return
        self._write(self.compressor.flush())
        size = self.buffer.tell()
        fields = _FIELDS.pack(self.start, self.count, size, self.digest.digest())
        self.stream.write(fields + sha256(self.key + fields).digest())
        self.buffer.seek(0)
        for block in iter(lambda: self.buffer.read(1024**2), b""):
            self.stream.write(block)
        self.stream.flush()
        os.fsync(self.stream.fileno())
        self.sizes.append(len(fields) + 32 + size)
        self.start += self.count
        self._reset()


_LIMIT = 4 * 1024**2


def _decode(read_exact, size, checksum, file):
    """Validate a frame without holding the full compressed or expanded data."""
    digest = sha256()
    decoder = zlib.decompressobj()
    while size:
        part = read_exact(min(size, 65536))
        digest.update(part)
        size -= len(part)
        try:
            while part:
                file.write(decoder.decompress(part, 65536))
                if decoder.unused_data:
                    raise ValueError("Trailing compressed checkpoint data.")
                part = decoder.unconsumed_tail
        except zlib.error as exc:
            raise ValueError("Invalid checkpoint compression or checksum.") from exc
    if digest.digest() != checksum:
        raise ValueError("Invalid checkpoint checksum.")
    if not decoder.eof:
        raise ValueError("Incomplete compressed checkpoint.")


def _validated_rows(file, indices, start, count):
    # Validate all positions before handing a checkpoint to the collector.
    large = file.tell() > _LIMIT
    file.seek(0)
    rows = []
    for expected in indices[start : start + count]:
        row = json.loads(file.readline(), object_pairs_hook=_strict_object)
        if (
            not isinstance(row, dict)
            or type(row.get("index")) is not int
            or row["index"] != expected
        ):
            raise ValueError("Invalid checkpoint membership.")
        if not large:
            rows.append(row)
    if file.read(1):
        raise ValueError("Invalid checkpoint record count.")
    if large:
        file.seek(0)
        size = 0
        for line in file:
            rows.append(json.loads(line, object_pairs_hook=_strict_object))
            size += len(line)
            if size >= _LIMIT:
                yield rows
                size = 0
                rows = []
    if rows:
        yield rows


def frames(stream, plan_id, job, indices):
    """Yield bounded batches from fully verified checkpoints. A short tail leaves earlier frames usable."""

    def read_exact(n):
        if n > os.fstat(stream.fileno()).st_size - stream.tell():
            raise Incomplete("Short checkpoint.")
        block = stream.read(n)
        if len(block) != n:
            raise Incomplete("Short checkpoint.")
        return block

    key = binding(plan_id, job)
    if read_exact(len(key)) != key:
        raise ValueError("Foreign job or batch.")
    offset = 0
    while offset < len(indices):
        fields = read_exact(_FIELDS.size)
        if read_exact(32) != sha256(key + fields).digest():
            raise ValueError("Invalid checkpoint header checksum.")
        start, count, size, checksum = _FIELDS.unpack(fields)
        if offset != start or not 0 < count <= len(indices) - start:
            raise ValueError("Invalid checkpoint position.")
        with SpooledTemporaryFile(max_size=_LIMIT) as file:
            _decode(read_exact, size, checksum, file)
            yield from _validated_rows(file, indices, start, count)
        offset += count
    if stream.read(1):
        raise ValueError("Unexpected bytes after final checkpoint.")
