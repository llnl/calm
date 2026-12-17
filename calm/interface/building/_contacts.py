"""Fixed-geometry checks for thickness changes in a periodic bicrystal.

An anchor is a built, unrelaxed interface. Reuse its actual correspondence
and deformation. Neither matching nor a search over registries belongs here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from calm.interface.building._kernel import (
    BuiltInterfaceStructure,
    _embed_2x2_in_3x3,
    _validate_inplane_orthogonal_gauge,
    build_interface_atoms,
    quantize_translation_frac,
)
from calm.math2d._exact_rank2 import (
    det2_tuple,
    exact_matrix2_tuple,
    multiply2_tuple,
    tuple_to_int_array,
)
from calm.slab.oriented._primitive import certify_integer_surface_supercell_relation
from calm.slab.oriented.cell_contract import require_interface_ready_slab_cell

if TYPE_CHECKING:
    from ase import Atoms

    from calm.interface.model import Interface
    from calm.slab.surface import Surface


# Standalone registry coordinates are quantized to eight decimal places.
_FRACTIONAL_TOL = 2e-8
_HEIGHT_TOL_A = 2e-8


@dataclass(frozen=True)
class ContactCheck:
    """Each side's motif and the measured separation at one ordered contact."""

    a_matches: bool
    b_matches: bool
    gap_A: float
    gap_matches: bool

    @property
    def matches(self) -> bool:
        return self.a_matches and self.b_matches and self.gap_matches


@dataclass(frozen=True)
class ThicknessComparison:
    """Private geometry evidence, without assigning a new search occurrence."""

    built: BuiltInterfaceStructure
    supercell_a: np.ndarray
    supercell_b: np.ndarray
    translation: tuple[float, float]
    first: ContactCheck  # A top, B bottom
    boundary: ContactCheck  # A bottom, B top

    @property
    def preserved(self) -> bool:
        return self.first.matches and self.boundary.matches


def _transport_map(
    old_basis: np.ndarray,
    new_basis: np.ndarray,
    frame: np.ndarray,
    original: np.ndarray,
    common_change: np.ndarray,
) -> np.ndarray:
    """Solve Q B_new U = B_old, then N_new = U N_old W (columns)."""
    relation = certify_integer_surface_supercell_relation(
        (frame @ new_basis).T,
        old_basis.T,
        tol=1e-10,
    )
    if relation.index != 1:
        raise ValueError(
            "Thickness changes require the same primitive surface lattice."
        )
    w = exact_matrix2_tuple(common_change, name="common_change")
    if det2_tuple(w) != 1:
        raise ValueError("The common basis change must have determinant +1.")
    u = exact_matrix2_tuple(relation.matrix, name="surface basis change")
    n = exact_matrix2_tuple(original, name="original supercell")
    return tuple_to_int_array(
        multiply2_tuple(u, multiply2_tuple(n, w)),
        shape=(2, 2),
        name="transported supercell",
    )


def _transport_registry(
    shift: np.ndarray, basis: np.ndarray, change: np.ndarray
) -> tuple[float, float]:
    """Quantize once in the anchor basis, then apply W⁻¹ on the integer grid.

    Rounding after a shear of the coordinate basis amplifies the roundoff
    when the two contacts are compared in the original frame.
    """
    q = quantize_translation_frac(np.linalg.solve(basis, shift), 8)
    scale = 10**8
    x, y = (round(value * scale) for value in q)
    a, b, c, d = exact_matrix2_tuple(change, name="common_change")
    # Both map transports have already verified det W = +1.
    return ((d * x - b * y) % scale / scale, (a * y - c * x) % scale / scale)


def _site_at_face(atoms: Atoms, motif_size: int, *, top: bool) -> np.ndarray:
    """Track one fixed primitive site in the outer step of the chosen face."""
    # ASE retains primitive site order within each cell. Use site zero
    # even if several sites share the outer plane. A shifted periodic
    # image of this site will differ only by a primitive lattice vector.
    sites = atoms.positions[::motif_size]
    heights = sites[:, 2] % atoms.cell[2, 2]
    return sites[np.argmax(heights) if top else np.argmin(heights), :2]


@dataclass(frozen=True)
class _Placement:
    atoms: Atoms
    supercell: np.ndarray
    rotation: np.ndarray
    origin_delta: np.ndarray
    motif_size: int


def _placement(
    old: Surface,
    new: Surface,
    original: np.ndarray,
    rotation: np.ndarray,
    deformation: np.ndarray,
    common_change: np.ndarray,
    *,
    top: bool,
) -> _Placement:
    if (
        old.material.scientific_id != new.material.scientific_id
        or old.miller != new.miller
        or old.termination_shift != new.termination_shift
        or old.termination_pair_identity != new.termination_pair_identity
    ):
        raise ValueError(
            "Keep the same ordered material, signed orientation and registered cut."
        )
    before, after = old.transforms, new.transforms
    frame = _validate_inplane_orthogonal_gauge(
        "Slab frame change",
        np.asarray(before["R_conv_to_slab"]) @ np.asarray(after["R_slab_to_conv"]),
        for_placement=True,
    )
    if not np.allclose(
        frame @ after["M_conv_to_slab_cart"],
        before["M_conv_to_slab_cart"],
        atol=1e-10,
        rtol=0,
    ):
        raise ValueError("The slab construction deformation changed.")
    old_atoms, new_atoms = old.to_ase(), new.to_ase()
    matrix = _transport_map(
        old_atoms.cell.array[:2].T,
        new_atoms.cell.array[:2].T,
        frame,
        original,
        common_change,
    )
    motif_size, remainder = divmod(len(old_atoms), old.layers)
    if remainder or len(new_atoms) != new.layers * motif_size:
        raise ValueError(
            "The cut must retain the complete primitive motif in every step."
        )
    original_rotation = _embed_2x2_in_3x3(rotation)
    new_rotation = original_rotation @ frame
    old_xy = _site_at_face(old_atoms, motif_size, top=top)
    new_xy = _site_at_face(new_atoms, motif_size, top=top)
    delta = deformation[:2, :2] @ (
        original_rotation[:2, :2] @ old_xy - new_rotation[:2, :2] @ new_xy
    )
    return _Placement(new_atoms, matrix, new_rotation, delta, motif_size)


def _ordered_sites(
    atoms: Atoms,
    indices: np.ndarray,
    *,
    copies: int,
    motif_size: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Group each labelled site by its in-plane copy and sort its images by height."""
    xyz = atoms.positions[indices].reshape(copies, -1, motif_size, 3)
    numbers = atoms.numbers[indices].reshape(xyz.shape[:-1])
    order = np.argsort(xyz[..., 2], axis=1)
    return (
        np.take_along_axis(xyz, order[..., None], axis=1),
        np.take_along_axis(numbers, order, axis=1),
    )


def _image_keys(delta_frac: np.ndarray) -> np.ndarray | None:
    """Match the full set of in-plane images without a pairwise distance matrix.

    For k copies the primitive translations in the common basis are
    N^-1 Z². Multiplication by k = det N makes both coefficients integral.
    Take residues modulo k and compare every image once for each site.
    """
    k = len(delta_frac)
    grid = np.rint(k * delta_frac)
    if not np.allclose(delta_frac, grid / k, atol=_FRACTIONAL_TOL, rtol=0):
        return None
    residues = grid.astype(np.int64) % k
    keys = np.sort(k * residues[..., 0] + residues[..., 1], axis=0)
    if np.any(keys[1:] == keys[:-1]):
        return None
    return keys


def _face_matches(
    before: tuple[np.ndarray, np.ndarray],
    after: tuple[np.ndarray, np.ndarray],
    origin: np.ndarray,
    inverse_basis: np.ndarray,
    *,
    top: bool,
) -> bool:
    """Require every mutually available step inward from this face to match."""
    old, numbers = before
    new, new_numbers = after
    depth = min(old.shape[1], new.shape[1])
    section = slice(-depth, None) if top else slice(depth)
    old, new = old[:, section], new[:, section]
    if not np.array_equal(numbers[:, section], new_numbers[:, section]):
        return False
    extreme = np.max if top else np.min
    old_z, new_z = old[..., 2], new[..., 2]
    if not np.allclose(
        old_z - extreme(old_z),
        new_z - extreme(new_z),
        atol=_HEIGHT_TOL_A,
        rtol=0,
    ):
        return False
    reference = old[0, ..., :2]
    delta = (new[..., :2] + origin - reference) @ inverse_basis.T
    if len(old) == 1:
        return bool(np.allclose(delta, np.rint(delta), atol=_FRACTIONAL_TOL, rtol=0))
    expected = _image_keys((old[..., :2] - reference) @ inverse_basis.T)
    return expected is not None and np.array_equal(_image_keys(delta), expected)


def _contact_gaps(
    atoms: Atoms, lower: np.ndarray, upper: np.ndarray
) -> tuple[float, float]:
    """Measure both ordered gaps directly in the returned Cartesian cell."""
    if not atoms.pbc.all():
        raise ValueError("A periodic bicrystal requires three periodic directions.")
    require_interface_ready_slab_cell(atoms.cell.array, name="Bicrystal cell")
    za, zb = atoms.positions[lower, 2], atoms.positions[upper, 2]
    return float(zb.min() - za.max()), float(za.min() + atoms.cell[2, 2] - zb.max())


def compare_thickness(
    anchor: Interface,
    surface_a: Surface,
    surface_b: Surface,
    *,
    common_change: np.ndarray | None = None,
) -> ThicknessComparison:
    """Rebuild at fixed strain and registry, checking both contacts with one origin.

    An optional common SL(2,Z) basis change W relabels the output cell.
    Gaps are in Å. The returned translation is fractional in the new basis.
    A change of stacking phase is a comparison result, never a reason to
    optimize the translation or adjust the supplied counts.
    """
    if anchor.stage != "built" or anchor.candidate is None:
        raise ValueError(
            "A fixed thickness comparison requires an unrelaxed candidate build."
        )
    original = anchor.to_ase()
    convention = original.info["calm:interface_construction"].get(
        "normal_contact_convention"
    )
    if convention != "periodic_bicrystal_two_contacts":
        raise ValueError("The anchor must use the periodic two-contact convention.")
    lower, upper = anchor.side_a_indices, anchor.side_b_indices
    gaps = _contact_gaps(original, lower, upper)
    if not np.allclose(
        gaps, (anchor.gap, anchor.periodic_gap), atol=_HEIGHT_TOL_A, rtol=0
    ):
        raise ValueError("The anchor geometry disagrees with its construction gaps.")
    change = np.eye(2, dtype=int) if common_change is None else common_change
    candidate = anchor.candidate
    strain = anchor.strain_state
    a = _placement(
        anchor.surface_a,
        surface_a,
        candidate.supercell_a,
        candidate.rotation_a,
        strain["F_A"],
        change,
        top=True,
    )
    b = _placement(
        anchor.surface_b,
        surface_b,
        candidate.supercell_b,
        candidate.rotation_b,
        strain["F_B"],
        change,
        top=False,
    )
    basis = anchor.cell[:2, :2]
    # Move the new A top back to its original position. Apply the same
    # origin to B, correcting only its translation at the first contact.
    shift = basis @ anchor.translation + b.origin_delta - a.origin_delta
    translation = _transport_registry(shift, basis, change)
    built = build_interface_atoms(
        a.atoms,
        b.atoms,
        N_A3=_embed_2x2_in_3x3(a.supercell, dtype="int"),
        N_B3=_embed_2x2_in_3x3(b.supercell, dtype="int"),
        R_A3=a.rotation,
        R_B3=b.rotation,
        F_A=strain["F_A"],
        F_B=strain["F_B"],
        translation_frac=translation,
        z_padding=anchor.gap,
        periodic_gap=anchor.periodic_gap,
    )
    n_a = candidate.k_a * len(a.atoms)
    total = n_a + candidate.k_b * len(b.atoms)
    if (
        len(built.atoms) != total
        or not np.array_equal(built.lower_indices, np.arange(n_a))
        or not np.array_equal(built.upper_indices, np.arange(n_a, total))
    ):
        raise ValueError("The rebuilt interface lost ordered side membership.")
    gap, periodic_gap = _contact_gaps(
        built.atoms, built.lower_indices, built.upper_indices
    )
    new_basis = built.atoms.cell.array[:2, :2].T
    if not np.allclose(new_basis, basis @ change, rtol=1e-10, atol=1e-10):
        raise ValueError("Transported maps do not reproduce the matched basis.")
    inverse = np.linalg.inv(basis)
    old_a = _ordered_sites(
        original, lower, copies=candidate.k_a, motif_size=a.motif_size
    )
    old_b = _ordered_sites(
        original, upper, copies=candidate.k_b, motif_size=b.motif_size
    )
    new_a = _ordered_sites(
        built.atoms, built.lower_indices, copies=candidate.k_a, motif_size=a.motif_size
    )
    new_b = _ordered_sites(
        built.atoms, built.upper_indices, copies=candidate.k_b, motif_size=b.motif_size
    )
    first = ContactCheck(
        _face_matches(old_a, new_a, a.origin_delta, inverse, top=True),
        _face_matches(old_b, new_b, a.origin_delta, inverse, top=False),
        gap,
        abs(gap - anchor.gap) <= _HEIGHT_TOL_A,
    )
    boundary = ContactCheck(
        _face_matches(old_a, new_a, a.origin_delta, inverse, top=False),
        _face_matches(old_b, new_b, a.origin_delta, inverse, top=True),
        periodic_gap,
        abs(periodic_gap - anchor.periodic_gap) <= _HEIGHT_TOL_A,
    )
    return ThicknessComparison(
        built, a.supercell, b.supercell, translation, first, boundary
    )
