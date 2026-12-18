"""Private S04 artifact reader. No CALM Project registration or science replay."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import stat
import struct

import numpy as np

SCHEMA = "calm.private.finite-interface"
VERSION = 1
MAX_BYTES = 16 * 1024 * 1024
MAX_ATOMS = 50_000
MAX_ENTRY = 10**4
MAX_COMPONENT = 10**5
POSITION_ATOL_A = 2e-8
STRAIN_ATOL = 2e-9
DIGEST_RE = re.compile(r"[0-9a-f]{64}\Z")
HEX_F64_RE = re.compile(r"[0-9a-f]{16}\Z")
SIDE_FIELDS = {
    "source_sha256", "signed_frame", "cut_phase", "cut_gap_unwrapped", "repeat_count",
    "raw_cut", "finite_boundary", "integer_map_col", "rotation",
    "deformation", "witnesses",
}
GEOMETRY_FIELDS = {"cell_rows_A", "positions_A", "atomic_numbers", "pbc"}
FRAME_FIELDS = {"basis", "standardized_hkl_signed", "basis_hkl_signed", "basis_cell_rows_A", "rotation_to_slab"}
PAYLOAD_FIELDS = {
    "sides", "interface", "build_algorithm", "match_key", "strain_cap",
    "alpha", "registry_frac", "gaps_A", "contacts",
}
CONTACT_FIELDS = {"before", "after", "image_z", "top_indices", "bottom_indices", "gap_A"}


class FiniteArtifactError(ValueError):
    """The private artifact or one of its science contracts is unsupported."""


class SourceStatus(str, Enum):
    VERIFIED = "verified"
    MISSING = "missing"
    CHANGED = "changed"
    UNREADABLE = "unreadable"
    TOO_LARGE = "too_large"


@dataclass(frozen=True)
class SourceVerification:
    status: SourceStatus
    data: bytes | None = None


@dataclass(frozen=True)
class Geometry:
    cell_rows_A: tuple[tuple[float, ...], ...]
    positions_A: tuple[tuple[float, ...], ...]
    atomic_numbers: tuple[int, ...]
    pbc: tuple[bool, bool, bool]


@dataclass(frozen=True)
class Contact:
    before: str
    after: str
    periodic_image_z: int
    normal_gap_A: float
    top_indices: tuple[int, ...]
    bottom_indices: tuple[int, ...]


@dataclass(frozen=True)
class FiniteResult:
    """Owned, immutable state; original exact envelope remains available."""

    fingerprint: str
    geometry: Geometry
    side_members: tuple[tuple[int, ...], tuple[int, ...]]
    contacts: tuple[Contact, Contact]
    signed_principal_strains: tuple[tuple[float, ...], tuple[float, ...]]
    source_sha256: tuple[str, str]
    canonical_artifact: bytes


def _read_bytes(path: Path, limit: int) -> bytes:
    # Nonblocking open prevents a named pipe from hanging before fstat.
    # Use the validated descriptor rather than reopening a mutable pathname.
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)
                         | getattr(os, "O_BINARY", 0))
    with os.fdopen(descriptor, "rb") as inp:
        mode = os.fstat(inp.fileno()).st_mode
        if not stat.S_ISREG(mode):
            raise OSError("Finite evidence requires a regular file.")
        result = inp.read(limit + 1)
    if len(result) > limit:
        raise FiniteArtifactError("File exceeds the finite-artifact byte bound.")
    return result


def _json(raw: bytes):
    def pairs_fn(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise FiniteArtifactError("Duplicate key in finite artifact.")
            result[key] = value
        return result

    def bounded_int(token):
        if len(token) > 16:
            raise FiniteArtifactError("Integer wider than the JSON wire bound.")
        return int(token)

    def reject_float(_):
        raise FiniteArtifactError("Use exact hexadecimal f64, not a JSON number.")

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs_fn,
                          parse_int=bounded_int, parse_float=reject_float,
                          parse_constant=reject_float)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise FiniteArtifactError("Invalid or excessively nested finite artifact JSON.") from exc


def canonical_bytes(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                       allow_nan=False) + "\n").encode("ascii")


def envelope(payload: dict) -> bytes:
    """Create an integrity envelope. Reading always checks semantic validity."""
    body = {"schema": SCHEMA, "version": VERSION, "payload": payload}
    return canonical_bytes({**body, "sha256": sha256(canonical_bytes(body)).hexdigest()})


def f64(value: float) -> str:
    """Exact little-endian IEEE float, including signed zero."""
    if not math.isfinite(value):
        raise FiniteArtifactError("Nonfinite float.")
    return struct.pack("<d", value).hex()


def _fields(value, fields, label):
    if not isinstance(value, dict) or set(value) != fields:
        raise FiniteArtifactError(f"Unexpected {label} field set.")
    return value


def _list(value, size, label):
    if not isinstance(value, list) or len(value) != size:
        raise FiniteArtifactError(f"Invalid {label} length.")
    return value


def _text(value, pattern, label):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise FiniteArtifactError(f"Invalid {label}.")
    return value


def _int(value, abs_limit, label):
    if type(value) is not int or abs(value) > abs_limit:
        raise FiniteArtifactError(f"Invalid {label} integer.")
    return value


def _f64(value, label):
    _text(value, HEX_F64_RE, label)
    decoded = struct.unpack("<d", bytes.fromhex(value))[0]
    if not math.isfinite(decoded) or abs(decoded) > MAX_COMPONENT:
        raise FiniteArtifactError(f"Invalid magnitude in {label}.")
    return decoded


def _matrix(value, size, label, member=_f64):
    return tuple(tuple(member(item, label) for item in _list(row, size, label))
                 for row in _list(value, size, label))


def _geometry(value, label) -> Geometry:
    src = _fields(value, GEOMETRY_FIELDS, label)
    nums = src["atomic_numbers"]
    if not isinstance(nums, list) or not 0 < len(nums) <= MAX_ATOMS:
        raise FiniteArtifactError(f"Invalid {label} atomic count.")
    numbers = tuple(_int(a, 118, label) for a in nums)
    if min(numbers) <= 0:
        raise FiniteArtifactError(f"Invalid {label} atomic numbers.")
    pbc = _list(src["pbc"], 3, label)
    if any(type(v) is not bool for v in pbc) or pbc != [True, True, True]:
        raise FiniteArtifactError(f"Unsupported {label} periodic axes in v1.")
    return Geometry(
        _matrix(src["cell_rows_A"], 3, label),
        tuple(tuple(_f64(a, label) for a in _list(row, 3, label))
              for row in _list(src["positions_A"], len(numbers), label)),
        numbers,
        tuple(pbc),
    )


def _lateral_basis(geo: Geometry, label, *, normal: bool):
    cell = np.asarray(geo.cell_rows_A)
    basis = cell[:2, :2].T
    if (np.max(np.abs(cell[:2, 2])) > POSITION_ATOL_A
            or cell[2, 2] <= 0.0 or np.linalg.det(basis) <= 1e-8
            or np.linalg.cond(basis) > 1e5
            or (normal and np.max(np.abs(cell[2, :2])) > POSITION_ATOL_A)):
        raise FiniteArtifactError(f"Invalid lateral frame for {label}.")
    return basis


def _near(x, y, atol=POSITION_ATOL_A):
    return np.allclose(x, y, atol=atol, rtol=0.0)


def _same_mod_lattice(xy_residual, lattice) -> bool:
    coeff = np.linalg.solve(lattice, xy_residual.T)
    return _near(lattice @ (coeff - np.rint(coeff)), 0.0)


def _validate_boundary(raw, finite, label) -> None:
    raw_basis = _lateral_basis(raw, f"{label}: raw", normal=False)
    finite_basis = _lateral_basis(finite, f"{label}: re-embedded", normal=True)
    p_raw = np.asarray(raw.positions_A)
    p_fin = np.asarray(finite.positions_A)
    if (raw.atomic_numbers != finite.atomic_numbers
            or not _near(raw_basis, finite_basis)):
        raise FiniteArtifactError(f"{label} finite boundary changed atom order or lateral basis.")
    diff = p_fin - p_raw
    if (not _near(diff[:, 2], diff[0, 2])
            or not _same_mod_lattice(diff[:, :2], finite_basis)
            or p_fin[:, 2].min() < -POSITION_ATOL_A
            or p_fin[:, 2].max() > finite.cell_rows_A[2][2] + POSITION_ATOL_A):
        raise FiniteArtifactError(f"{label} finite boundary changed physical geometry.")


def _matrix_int(value, label):
    return _matrix(value, 2, label, lambda item, key: _int(item, MAX_ENTRY, key))


def _det(matrix):
    (a, b), (c, d) = matrix
    return a * d - b * c


def _frac(value, label):
    fraction = _f64(value, label)
    if not 0.0 <= fraction < 1.0:
        raise FiniteArtifactError(f"{label} must be in [0,1).")
    return fraction


def _singular_logs(matrix):
    return np.sort(np.log(np.linalg.svd(matrix, compute_uv=False)))


def _validate_side(side, label, interface, target_basis, registry):
    src = _fields(side, SIDE_FIELDS, label)
    fingerprint = _text(src["source_sha256"], DIGEST_RE, f"{label} source digest")
    frame = _fields(src["signed_frame"], FRAME_FIELDS, "signed Miller frame")
    def indices(value):
        result = tuple(_int(v, MAX_ENTRY, f"{label} hkl")
                       for v in _list(value, 3, "signed Miller"))
        if not any(result):
            raise FiniteArtifactError(f"{label} Miller direction cannot be zero.")
        return result
    indices(frame["standardized_hkl_signed"])
    if frame["basis"] not in ("source_cif_cartesian", "primitive_cartesian", "standardized_cartesian"):
        raise FiniteArtifactError(f"{label} invalid signed Miller frame basis.")
    frame_rotation = np.asarray(_matrix(frame["rotation_to_slab"], 3, "source rotation"))
    frame_cell = np.asarray(_matrix(frame["basis_cell_rows_A"], 3, "source frame ASE cell"))
    if abs(np.linalg.det(frame_cell)) <= 1e-8 or np.linalg.cond(frame_cell) > 1e5:
        raise FiniteArtifactError(f"{label} ill-conditioned signed Miller frame.")
    normal = np.linalg.solve(frame_cell, indices(frame["basis_hkl_signed"]))
    normal /= np.linalg.norm(normal)
    if (not _near(frame_rotation @ frame_rotation.T, np.eye(3), 1e-10)
            or not _near(np.linalg.det(frame_rotation), 1.0, 1e-10)
            or not _near(frame_rotation @ normal, (0.0, 0.0, 1.0), 2e-8)):
        raise FiniteArtifactError(f"{label} signed source normal disagrees with the rotation.")
    phase = _frac(src["cut_phase"], f"{label} phase")
    low, high = (_f64(v, "cut bounds")
                 for v in _list(src["cut_gap_unwrapped"], 2, "cut bounds"))
    if not 0.0 <= low < 1.0 or not low < high <= low + 1.0 or not (
            low < phase < high or low < phase + 1.0 < high):
        raise FiniteArtifactError(f"{label} phase is outside the recorded open gap.")
    if _int(src["repeat_count"], MAX_ENTRY, f"{label} repeats") <= 0:
        raise FiniteArtifactError(f"{label} repeats must be positive.")
    raw = _geometry(src["raw_cut"], f"{label} raw")
    finite = _geometry(src["finite_boundary"], f"{label} finite")
    _validate_boundary(raw, finite, label)

    imap = _matrix_int(src["integer_map_col"], f"{label} integer map")
    det = _det(imap)
    rotation = np.asarray(_matrix(src["rotation"], 2, f"{label} rotation"))
    deform = np.asarray(_matrix(src["deformation"], 2, f"{label} deformation"))
    if (det <= 0 or det * len(finite.atomic_numbers) > len(interface.atomic_numbers)
            or not _near(rotation @ rotation.T, np.eye(2), 1e-10)
            or not _near(np.linalg.det(rotation), 1.0, 1e-10)
            or np.linalg.det(deform) <= 1e-8 or np.linalg.cond(deform) > 1e5):
        raise FiniteArtifactError(f"{label} invalid affine or integer map.")
    source_basis = np.asarray(finite.cell_rows_A)[:2, :2].T
    native_basis = rotation @ source_basis @ np.asarray(imap)
    if not _near(deform @ native_basis, target_basis):
        raise FiniteArtifactError(f"{label} does not reach the stored common cell.")

    members = []
    expected_xyz = []
    covered = set()
    p = np.asarray(finite.positions_A)
    # One source atom per coset of Z^2 / integer_map_col Z^2.
    # adj(M) * shift (mod det(M)) is an injective label for cosets.
    (a, b), (c, d) = imap
    for entry in _list(src["witnesses"], det * len(p), f"{label} site witnesses"):
        out, parent, j, k = [_int(v, MAX_ATOMS, f"{label} site witness")
                             for v in _list(entry, 4, f"{label} witness tuple")]
        if (not 0 <= out < len(interface.atomic_numbers) or not 0 <= parent < len(p)
                or interface.atomic_numbers[out] != finite.atomic_numbers[parent]):
            raise FiniteArtifactError(f"{label} witness species or index mismatch.")
        coset = (parent, (d * j - b * k) % det, (-c * j + a * k) % det)
        if coset in covered:
            raise FiniteArtifactError(f"{label} duplicate source-site coset.")
        covered.add(coset)
        members.append(out)
        xy = deform @ rotation @ (p[parent, :2] + source_basis @ [j, k])
        expected_xyz.append((*xy, p[parent, 2]))

    if members != sorted(set(members)):
        raise FiniteArtifactError(f"{label} membership is not an ordered set.")
    results = np.asarray(interface.positions_A)[members]
    diff = results - np.asarray(expected_xyz)
    if (not _near(diff[:, 2], diff[0, 2])
            or not _same_mod_lattice(diff[:, :2] - target_basis @ registry, target_basis)):
        raise FiniteArtifactError(f"{label} species-coset placement or registry mismatch.")
    if Counter(interface.atomic_numbers[i] for i in members) != {
            num: det * count for num, count in Counter(finite.atomic_numbers).items()
    }:
        raise FiniteArtifactError(f"{label} incorrect determinant-scaled composition.")
    return tuple(members), fingerprint, native_basis, _singular_logs(deform)


def _validate_contact(value, before, after, requested, image, interface, earlier, later):
    item = _fields(value, CONTACT_FIELDS, "ordered contact")
    if (item["before"] != before or item["after"] != after
            or _int(item["image_z"], 1, "contact image") != image):
        raise FiniteArtifactError("Incorrect ordered contact faces or image.")
    pos = interface.positions_A
    top = max(pos[n][2] for n in earlier)
    bottom = min(pos[n][2] for n in later)
    measured = bottom + image * interface.cell_rows_A[2][2] - top
    actual = _f64(item["gap_A"], "measured contact gap")
    if not _near(measured, requested, 2e-9) or not _near(measured, actual, 2e-9):
        raise FiniteArtifactError("Ordered contact gap disagrees with geometry.")

    def extreme(key, side, limit):
        expected = tuple(n for n in side if abs(pos[n][2] - limit) <= POSITION_ATOL_A)
        indices = tuple(_int(v, MAX_ATOMS, key)
                        for v in _list(item[key], len(expected), key))
        if indices != expected:
            raise FiniteArtifactError(f"Incorrect ordered contact {key}.")
        return indices

    return Contact(before, after, image, actual, extreme("top_indices", earlier, top),
                   extreme("bottom_indices", later, bottom))


def _decode(payload, fingerprint, canonical) -> FiniteResult:
    p = _fields(payload, PAYLOAD_FIELDS, "finite result")
    if p["build_algorithm"] != "finite-affine-registry-v1":
        raise FiniteArtifactError("Unsupported finite build algorithm.")
    match_key = p["match_key"]
    if not isinstance(match_key, list) or not 1 <= len(match_key) <= 32:
        raise FiniteArtifactError("Invalid match key.")
    for entry in match_key:
        _int(entry, MAX_ENTRY, "match key")
    g = _geometry(p["interface"], "interface")
    target = _lateral_basis(g, "interface", normal=True)
    registry = np.asarray([_frac(v, "registry") for v in _list(p["registry_frac"], 2, "registry")])
    sides = _list(p["sides"], 2, "ordered sides")
    a, da, basis_a, eps_a = _validate_side(sides[0], "A", g, target, np.zeros(2))
    b, db, basis_b, eps_b = _validate_side(sides[1], "B", g, target, registry)
    if set(a).intersection(b) or len(a) + len(b) != len(g.atomic_numbers):
        raise FiniteArtifactError("A/B memberships must uniquely partition the interface.")

    z = [p[2] for p in g.positions_A]
    if not _near(min(z[i] for i in a), 0.0) or min(z) < -POSITION_ATOL_A:
        raise FiniteArtifactError("Interface does not use the recorded lower placement origin.")
    alpha = _f64(p["alpha"], "strain alpha")
    cap = _f64(p["strain_cap"], "strain cap")
    relative = _singular_logs(basis_b @ np.linalg.inv(basis_a))
    if (not 0 <= alpha <= 1 or not 0 <= cap <= 0.25
            or np.max(np.abs(relative)) > cap + STRAIN_ATOL
            or not _near(eps_a, np.sort(alpha * relative), STRAIN_ATOL)
            or not _near(eps_b, np.sort(-(1 - alpha) * relative), STRAIN_ATOL)):
        raise FiniteArtifactError("Strain partition or cap disagrees with ordered affine maps.")

    gaps = tuple(_f64(v, "requested gap") for v in _list(p["gaps_A"], 2, "requested gaps"))
    if min(gaps) <= 0.0:
        raise FiniteArtifactError("Private v1 requires two positive geometric gaps.")
    contacts = _list(p["contacts"], 2, "ordered contacts")
    first = _validate_contact(contacts[0], "A.top", "B.bottom", gaps[0], 0, g, a, b)
    second = _validate_contact(contacts[1], "B.top", "A.bottom", gaps[1], 1, g, b, a)
    return FiniteResult(fingerprint, g, (a, b), (first, second),
                        (tuple(map(float, eps_a)), tuple(map(float, eps_b))), (da, db), canonical)


def read_artifact(path: str | Path) -> FiniteResult:
    """Read validated frozen evidence, with no search, source read, or writes."""
    try:
        raw = _read_bytes(Path(path), MAX_BYTES)
    except OSError as exc:
        raise FiniteArtifactError("Cannot read a regular finite evidence file.") from exc
    obj = _fields(_json(raw), {"schema", "version", "payload", "sha256"}, "artifact")
    if obj["schema"] != SCHEMA or type(obj["version"]) is not int or obj["version"] != VERSION:
        raise FiniteArtifactError("Unsupported finite artifact schema or version.")
    expected = _text(obj["sha256"], DIGEST_RE, "artifact digest")
    try:
        canonical = envelope(obj["payload"])
    except (RecursionError, ValueError, TypeError) as exc:
        raise FiniteArtifactError("Invalid finite artifact encoding.") from exc
    if canonical != raw:
        raise FiniteArtifactError("Finite artifact is not canonical or failed its digest.")
    try:
        return _decode(obj["payload"], expected, canonical)
    except np.linalg.LinAlgError as exc:
        raise FiniteArtifactError("Degenerate finite geometry matrix.") from exc


def verify_replay_source(result: FiniteResult, side: str, source: str | Path) -> SourceVerification:
    """Check an explicitly selected source without parsing or executing it.

    Return the exact verified bytes so a later replay need not reopen a path
    that may have changed; a missing/changed source never changes saved state.
    """
    if side not in ("A", "B"):
        raise FiniteArtifactError("Replay source side must be A or B.")
    try:
        raw = _read_bytes(Path(source), MAX_BYTES)
    except FileNotFoundError:
        return SourceVerification(SourceStatus.MISSING)
    except FiniteArtifactError:
        return SourceVerification(SourceStatus.TOO_LARGE)
    except OSError:
        return SourceVerification(SourceStatus.UNREADABLE)
    if sha256(raw).hexdigest() != result.source_sha256[side == "B"]:
        return SourceVerification(SourceStatus.CHANGED)
    return SourceVerification(SourceStatus.VERIFIED, raw)
