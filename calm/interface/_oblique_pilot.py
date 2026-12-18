"""S04A standalone replay for one audited low-albite (111) self-interface.

This is experimental evidence, not a Surface, Interface or Project codec.
No public scientific IDs are created or decoded here.
"""

from __future__ import annotations

import json
import platform
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO, StringIO
from math import lcm
from pathlib import Path

import numpy as np
from ase import Atoms
from ase.io import read, write

from calm.bulk.bulk import Bulk
from calm.interface.building._kernel import _embed_2x2_in_3x3, build_interface_atoms
from calm.interface.config import PrototypeSearchConfig
from calm.interface.matching.search import search_primitive_match_classes
from calm.interface.refinement.strain import compute_strain_2d
from calm.slab.oriented._finite_cut import (
    _add_boundary_vacuum,
    _measure_cut,
    _repeated_block,
)
from calm.slab.oriented._finite_halfspace_family import _audit_family
from calm.slab.oriented.transforms import ORIENTED_SLAB_TRANSFORMS_INFO_KEY

_SCHEMA = "calm.experimental.oblique-self-interface"
_VERSION = 1
_GAP_NAME = "albite-111-gap-10"
_HKL = (1, 1, 1)
_GAP_INDEX = 10
_CIF_SHA256 = "ac35bfe7c2b1bae01a6f7f867ab3ee37ce18a1ba0ff063162973a279de0c6eff"
_VIEW_NAME = "interface.extxyz"
_SNAPSHOT_NAME = "oblique-pilot.json"
_MAX_BYTES = 1 << 20
_GAP_A = 1.7
_PERIODIC_GAP_A = 3.3
_TRANSLATION = (0.25, 0.125)
_BOUNDARY_VACUUM_A = 2.0


class _PilotEvidenceError(ValueError):
    """Input or persisted evidence is outside this tightly scoped pilot."""


@dataclass(frozen=True)
class _PilotArtifact:
    snapshot: bytes
    viewer: bytes


@dataclass(frozen=True)
class _FiniteSlabInput:
    """Geometry-only input to the current primitive matching kernel."""

    atoms: Atoms

    @property
    def n_atoms(self) -> int:
        return len(self.atoms)


def _array_record(atoms: Atoms) -> dict:
    return {
        "numbers": atoms.numbers.tolist(),
        "positions_A": atoms.positions.tolist(),
        "cell_rows_A": atoms.cell.array.tolist(),
        "pbc": atoms.pbc.tolist(),
    }


def _ratio(value: Fraction) -> list[int]:
    return [value.numerator, value.denominator]


def _dump(payload: dict) -> bytes:
    return (
        json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + "\n"
    ).encode("utf-8")


def _finite_boundary(cut: Atoms) -> Atoms:
    """Change the boundary, not the Cartesian crystal geometry."""
    finite = _add_boundary_vacuum(cut, vacuum=_BOUNDARY_VACUUM_A, center_slab=True)
    old, new = cut.cell.array, finite.cell.array
    z_shift = _BOUNDARY_VACUUM_A - float(cut.positions[:, 2].min())
    dx = finite.positions - cut.positions - [0, 0, z_shift]
    xy_images = np.rint(dx[:, :2] @ np.linalg.inv(old[:2, :2]))
    if not (
        np.array_equal(cut.numbers, finite.numbers)
        and np.array_equal(old[:2], new[:2])
        and np.array_equal(new[2, :2], np.zeros(2))
        and np.allclose(dx, xy_images @ old[:2], rtol=0, atol=2e-8)
    ):
        raise _PilotEvidenceError("Finite boundary changed the selected atomic motif.")
    return finite


def _unrotated_correspondence(finite: Atoms, config: PrototypeSearchConfig):
    slab = _FiniteSlabInput(finite)
    searched = search_primitive_match_classes(slab, slab, config)
    identity = np.eye(2, dtype=int)
    eligible = [
        item
        for item in searched.match_classes
        if np.array_equal(item.representative.build_N_A, identity)
        and np.array_equal(item.representative.build_N_B, identity)
        and np.array_equal(item.representative.build_R_A, item.representative.build_R_B)
    ]
    if len(eligible) != 1:
        raise _PilotEvidenceError(
            "Expected exactly one unrotated primitive self-match."
        )
    return searched, eligible[0]


def _contact(atoms: Atoms, before, after, *, image: int, expected_gap: float) -> dict:
    z = atoms.positions[:, 2]
    top = float(z[before].max())
    bottom = float(z[after].min())
    gap = bottom + image * float(atoms.cell[2, 2]) - top
    if not np.isclose(gap, expected_gap, atol=2e-9, rtol=0):
        raise _PilotEvidenceError(
            "An ordered contact does not realize the requested gap."
        )
    top_indices = [int(i) for i in before if abs(z[i] - top) <= 2e-8]
    bottom_indices = [int(i) for i in after if abs(z[i] - bottom) <= 2e-8]
    symbols = atoms.get_chemical_symbols()
    return {
        "before_face": "A.top" if image == 0 else "B.top",
        "after_face": "B.bottom" if image == 0 else "A.bottom",
        "after_periodic_image_z": image,
        "top_indices": top_indices,
        "bottom_indices": bottom_indices,
        "top_species": [symbols[i] for i in top_indices],
        "bottom_species": [symbols[i] for i in bottom_indices],
        "normal_gap_A": float(gap),
    }


def _viewer_bytes(atoms: Atoms, a_indices: np.ndarray) -> bytes:
    # An interoperability export, not the lossless source of geometry.
    # Preserve A/B as an explicit site property and avoid importing build
    # metadata into an external calculator or implying an official CALM ID.
    view = Atoms(
        numbers=atoms.numbers, positions=atoms.positions, cell=atoms.cell, pbc=atoms.pbc
    )
    labels = np.full(len(atoms), "B")
    labels[a_indices] = "A"
    view.new_array("calm_side", labels)
    stream = StringIO()
    write(stream, view, format="extxyz")
    return stream.getvalue().encode("utf-8")


def _runtime() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "system": platform.system(),
        "machine": platform.machine(),
        **{name: version(name) for name in ("numpy", "scipy", "ase", "spglib")},
    }


def _run_pilot(cif: bytes, *, named_gap: str = _GAP_NAME) -> _PilotArtifact:
    """Build the one registered pilot case, preserving both selected boundaries."""
    if named_gap != _GAP_NAME:
        raise _PilotEvidenceError("Unsupported named gap in this single-cut pilot.")
    if sha256(cif).hexdigest() != _CIF_SHA256:
        raise _PilotEvidenceError(
            "Only the exact qualified low-albite CIF is admitted."
        )
    parent = Bulk(read(BytesIO(cif), format="cif", fractional_occupancies=True))
    audit = _audit_family(parent, hkl=_HKL)
    singleton = (_GAP_INDEX,)
    if len(audit.gaps) != 26 or any(
        singleton not in face.classes for face in audit.faces
    ):
        raise _PilotEvidenceError(
            "The pilot gap no longer has both certified directed roots."
        )
    gap = audit.gaps[_GAP_INDEX]
    one = _repeated_block(parent, _HKL, None, 1, reduce_inplane=True)
    cut, thickness = _measure_cut(one, one, float(gap.cut), repeat_count=1)
    advance = audit.faces[1].motifs[_GAP_INDEX].advance
    exact_order = lcm(*(value.denominator for value in advance))
    if exact_order <= 96 or np.linalg.norm(cut.cell.array[2, :2]) <= 1e-8:
        raise _PilotEvidenceError(
            "The pilot no longer presents an oblique finite-stack case."
        )
    finite = _finite_boundary(cut)
    config = PrototypeSearchConfig(
        k_max=1,
        eps_principal_max=0.04,
        N_at_max=250,
        surface_symmetry_mode="identity_only",
    )
    searched, chosen = _unrotated_correspondence(finite, config)
    recipe = chosen.representative
    na = _embed_2x2_in_3x3(recipe.build_N_A, dtype="int")
    nb = _embed_2x2_in_3x3(recipe.build_N_B, dtype="int")
    ra = _embed_2x2_in_3x3(recipe.build_R_A, dtype="float")
    rb = _embed_2x2_in_3x3(recipe.build_R_B, dtype="float")
    col_cell = finite.cell.array.T
    strain = compute_strain_2d(ra @ col_cell @ na, rb @ col_cell @ nb)
    built = build_interface_atoms(
        finite,
        finite,
        N_A3=na,
        N_B3=nb,
        R_A3=ra,
        R_B3=rb,
        F_A=strain.F_A,
        F_B=strain.F_B,
        translation_frac=_TRANSLATION,
        z_padding=_GAP_A,
        periodic_gap=_PERIODIC_GAP_A,
    )
    if not np.isclose(
        built.Lz, 2 * thickness + _GAP_A + _PERIODIC_GAP_A, atol=2e-9, rtol=0
    ):
        raise _PilotEvidenceError("Unexpected assembled normal repeat.")
    contacts = [
        _contact(
            built.atoms,
            built.lower_indices,
            built.upper_indices,
            image=0,
            expected_gap=_GAP_A,
        ),
        _contact(
            built.atoms,
            built.upper_indices,
            built.lower_indices,
            image=1,
            expected_gap=_PERIODIC_GAP_A,
        ),
    ]
    viewer = _viewer_bytes(built.atoms, built.lower_indices)
    payload = {
        "schema": _SCHEMA,
        "version": _VERSION,
        "runtime": _runtime(),
        "source": {
            "cif": cif.decode("utf-8"),
            "cif_sha256": _CIF_SHA256,
            "conventional_miller_signed": list(audit.hkl),
            "primitive_miller_signed": list(audit.primitive_miller),
            "primitive_cell_rows_A": audit.primitive_cell_A,
            "primitive_fractional_sites": audit.primitive_fractional_sites,
            "primitive_symbols": audit.primitive_symbols,
            "oriented_rotation": audit.rotation_to_slab,
        },
        "selected_gap": {
            "name": named_gap,
            "gap_index": _GAP_INDEX,
            "bracket_fractional": [_ratio(gap.lower), _ratio(gap.upper)],
            "cut_fractional": _ratio(gap.cut),
            "audit_version": audit.version,
            "resolved_gap_count": len(audit.gaps),
            "directed_face_order": [face.direction for face in audit.faces],
            "directed_classes": [face.classes for face in audit.faces],
            "operations": audit.operations,
            "position_tolerance_A": _ratio(audit.position_tolerance_A),
            "depth_tolerance_A": _ratio(audit.depth_tolerance_A),
            "stored_advance_fractional": [_ratio(q) for q in advance],
            "stored_step_squared_A2": _ratio(
                audit.faces[1].motifs[_GAP_INDEX].step_squared_A2
            ),
            "exact_stored_advance_order": exact_order,
            "normal_closure_claimed": False,
        },
        "oblique_source_cut": _array_record(cut),
        "finite_boundary_slab": _array_record(finite),
        "boundary_transform": finite.info[ORIENTED_SLAB_TRANSFORMS_INFO_KEY],
        "matching": {
            "implementation": searched.implementation,
            "settings": config.to_dict(),
            "all_pair_keys": [item.pair_key for item in searched.match_classes],
            "selected_pair_key": chosen.pair_key,
            "selection_rule": "identity integer maps and equal in-plane rotations",
            "N_A3": na.tolist(),
            "N_B3": nb.tolist(),
            "R_A3": ra.tolist(),
            "R_B3": rb.tolist(),
            "F_A3": strain.F_A.tolist(),
            "F_B3": strain.F_B.tolist(),
            "strain_AB_rms": [strain.E_A_rms, strain.E_B_rms],
            "alpha": strain.alpha,
        },
        "placement": {
            "registry_fractional": list(_TRANSLATION),
            "gap_A": _GAP_A,
            "periodic_gap_A": _PERIODIC_GAP_A,
            "A_indices": built.lower_indices.tolist(),
            "B_indices": built.upper_indices.tolist(),
            "ordered_contacts": contacts,
        },
        "interface": _array_record(built.atoms),
        "viewer": {
            "file": _VIEW_NAME,
            "format": "ase/extxyz",
            "sha256": sha256(viewer).hexdigest(),
        },
    }
    return _PilotArtifact(_dump(payload), viewer)


def _save_pilot(directory: Path, artifact: _PilotArtifact) -> None:
    """Write a new standalone folder; never overwrite a prior snapshot."""
    directory.mkdir()
    (directory / _SNAPSHOT_NAME).write_bytes(artifact.snapshot)
    (directory / _VIEW_NAME).write_bytes(artifact.viewer)


def _read_bounded(path: Path) -> bytes:
    with path.open("rb") as handle:
        data = handle.read(_MAX_BYTES + 1)
    if len(data) > _MAX_BYTES:
        raise _PilotEvidenceError("Pilot file exceeds the supported size.")
    return data


def _reopen_pilot(directory: Path) -> _PilotArtifact:
    """Fresh, exact replay in the same numerical environment; no public codec."""
    snapshot = _read_bounded(directory / _SNAPSHOT_NAME)
    try:
        payload = json.loads(snapshot)
    except (ValueError, RecursionError) as exc:
        raise _PilotEvidenceError("Malformed experimental pilot snapshot.") from exc
    if (
        type(payload) is not dict
        or payload.get("schema") != _SCHEMA
        or type(payload.get("version")) is not int
        or payload["version"] != _VERSION
    ):
        raise _PilotEvidenceError("Unsupported experimental pilot envelope.")
    if payload.get("runtime") != _runtime():
        raise _PilotEvidenceError(
            "Pilot replay requires the recorded numerical environment."
        )
    try:
        cif = payload["source"]["cif"].encode("utf-8")
        gap = payload["selected_gap"]["name"]
    except (KeyError, TypeError, AttributeError, UnicodeError) as exc:
        raise _PilotEvidenceError("Malformed experimental pilot snapshot.") from exc
    expected = _run_pilot(cif, named_gap=gap)
    if snapshot != expected.snapshot:
        raise _PilotEvidenceError(
            "Snapshot differs from its exact regenerated evidence."
        )
    if _read_bounded(directory / _VIEW_NAME) != expected.viewer:
        raise _PilotEvidenceError(
            "Viewer export differs from its exact regenerated evidence."
        )
    return expected
