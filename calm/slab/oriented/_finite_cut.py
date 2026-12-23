"""Finite slabs from a geometric cut phase, independent of classification."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from calm.slab.oriented._lattice import _positive_integer

if TYPE_CHECKING:
    from ase import Atoms
    from calm.bulk.bulk import Bulk
    from calm.slab.oriented.model import OrientedSlabResult


# The oriented block stores fractional coordinates rounded to 12 decimals.
# Half that last digit, plus a floating-point arithmetic guard, is sufficient
# to identify a coincident boundary. This is not a layer-clustering tolerance.
_CUT_SEAM_FRAC = 0.5e-12 + 8 * np.finfo(float).eps


def _near_integer(
    values: np.ndarray, *, tolerance: float = _CUT_SEAM_FRAC
) -> np.ndarray:
    return np.abs(values - np.rint(values)) <= tolerance


def _cut_depth(relative: np.ndarray, period: float = 1.0) -> np.ndarray:
    """Wrap depth, in the same units as period, into a half-open interval."""
    return np.where(_near_integer(relative / period), 0.0, relative % period)


def _repeated_block(
    bulk: Bulk,
    hkl: tuple[int, int, int],
    one: OrientedSlabResult | None,
    count: int,
    *,
    reduce_inplane: bool,
) -> OrientedSlabResult:
    """Construct a repeat block without computing any termination identity."""
    from calm.slab.oriented.model import build_oriented_slab

    if count == 1 and reduce_inplane and one is not None:
        return one
    return build_oriented_slab(
        bulk,
        hkl=hkl,
        layers=count,
        vacuum=None,
        reduce_inplane=reduce_inplane,
        center_slab=False,
        wrap=True,
    )


def _measure_cut(
    one: OrientedSlabResult,
    repeated: OrientedSlabResult,
    cut: float,
    *,
    repeat_count: int,
    require_empty_gap: bool = False,
) -> tuple[Atoms, float]:
    """Verify the finite images and measure their span before adding padding."""
    period_A = repeated.block.cell[2, 2] / repeat_count
    # Wrapping uses the block's fractional coordinates. On repetition an
    # atom near the seam can become the lowest registered site. Express the
    # original cut in the repeated block's frame before selecting images.
    repeated_cut = cut + _normal_origin_delta(one, repeated, period_A) / period_A
    if require_empty_gap:
        depths = repeated.block.get_scaled_positions(wrap=False)[:, 2] - repeated_cut / repeat_count
        if np.any(_near_integer(depths)):
            raise ValueError("The explicit gap does not clear an occupied plane at the repeated slab's precision.")
    shifted = _shift_periodic_cut(repeated.block, repeated_cut, repeat_count=repeat_count)
    _verify_cut_images(one, repeated, shifted, repeated_cut, repeat_count=repeat_count)
    return shifted, float(np.ptp(shifted.positions[:, 2]))


def _normal_origin_delta(
    one: OrientedSlabResult, repeated: OrientedSlabResult, period_A: float,
) -> float:
    displacement = one.normal_origin_A - repeated.normal_origin_A
    return 0.0 if abs(displacement) <= _CUT_SEAM_FRAC * period_A else displacement


def _shift_periodic_cut(
    block: Atoms,
    cut_fractional: float,
    *,
    repeat_count: int,
) -> Atoms:
    """Move the full oblique phase origin; own a coincident site at the lower cut."""
    repeats = _positive_integer("repeat_count", repeat_count)
    cut = float(cut_fractional)
    if not np.isfinite(cut):
        raise ValueError("cut_fractional must be finite")
    shifted = block.copy()
    scaled = np.asarray(shifted.get_scaled_positions(wrap=False), dtype=float)
    block_fractional_cut = cut / repeats
    relative = scaled[:, 2] - block_fractional_cut
    scaled[:, 2] = _cut_depth(relative)
    seam = scaled[:, 2] == 0.0
    shifted.set_scaled_positions(scaled)
    # Keep the original ASE arithmetic (including last bits in snapshot
    # IDs) where wrapping z is a no-op. At the top seam it can instead
    # move a selected site through the tilted c, so wrap only in plane.
    eps = 1e-5
    safe_z = bool(np.all(scaled[:, 2] < 1.0 - eps - 1e-12))
    shifted.wrap(pbc=(True, True, safe_z), eps=eps)
    # ASE's Cartesian round-trip can give an owned lower seam a tiny
    # negative z. A later modulo for vacuum placement would then treat it
    # as a site at the *upper* boundary. Set the canonical depth exactly.
    if np.any(seam):
        shifted.positions[seam, 2] = 0.0
    return shifted


def _add_boundary_vacuum(
    block: Atoms,
    *,
    vacuum: float,
    center_slab: bool,
) -> Atoms:
    padding = float(vacuum)
    if not np.isfinite(padding) or padding < 0.0:
        raise ValueError("vacuum must be a nonnegative finite length")
    # Preserve already-normal unpadded cuts, including their identity.
    if padding == 0.0 and not np.any(block.cell.array[2, :2]):
        return block.copy()
    from calm.slab.oriented.builder import _add_vacuum_along_cartesian_z

    slab, provenance = _add_vacuum_along_cartesian_z(
        block,
        padding,
        center=bool(center_slab),
        # The selected cleavage phase is already at the periodic boundary.
        # Re-unwrapping by the largest gap can silently select another cut.
        unwrap_first=False,
        z_axis=2,
        z_tol=1e-10,
    )

    info = getattr(slab, "info", None)
    if isinstance(info, dict):
        from calm.slab.oriented.transforms import (
            ORIENTED_SLAB_TRANSFORMS_INFO_KEY,
            OrientedSlabTransforms as CompactOrientedSlabTransforms,
            from_transforms_payload,
            put_transforms_payload_in_atoms_info,
        )

        payload = info.get(ORIENTED_SLAB_TRANSFORMS_INFO_KEY)
        if payload is not None:
            current = from_transforms_payload(payload)
            extra = dict(current.extra)
            extra["vacuum_info"] = provenance
            updated = CompactOrientedSlabTransforms(
                version=current.version,
                U=current.U,
                hkl=current.hkl,
                extra=extra,
            )
            put_transforms_payload_in_atoms_info(slab, updated.payload)
    return slab


def _verify_cut_images(
    one: OrientedSlabResult,
    repeated: OrientedSlabResult,
    shifted: Atoms,
    cut: float,
    *,
    repeat_count: int,
) -> None:
    """Check every selected site against the one-step motif before padding.

    ASE repeats in cell-major order. Undo the common fractional cut shift,
    then recover each site's integer step and its in-plane lattice image.
    A reduced c can differ from N one-step translations by a lattice vector.
    """
    n = repeat_count
    if len(shifted) != n * len(one.block) or not np.array_equal(
        shifted.numbers, np.tile(one.block.numbers, n)
    ):
        raise ValueError("The cut does not preserve the ordered primitive species.")
    frame = repeated.transforms.R_conv_to_slab @ one.transforms.R_slab_to_conv
    motif = one.block.positions @ frame.T
    step = frame @ one.block.cell[2]
    cell = shifted.cell.array
    motif[:, 2] += _normal_origin_delta(one, repeated, cell[2, 2] / n)
    # Use the same stored fractional depth to adjudicate seam ownership.
    # Reconstructing it from Cartesian z can differ by an ulp at the cutoff,
    # which is enough for modulo to move the expected atom by a whole period.
    relative = repeated.block.get_scaled_positions(wrap=False)[:, 2] - cut / n
    expected_z = _cut_depth(relative) * cell[2, 2]
    if not np.allclose(shifted.positions[:, 2], expected_z, atol=2e-8, rtol=0):
        raise ValueError("The cut changed the order of the selected stacking images.")
    delta = shifted.positions.reshape(n, -1, 3) + (cut / n) * cell[2] - motif
    orders = np.rint(delta[:, :, 2] / step[2])
    first_arg = cut - motif[:, 2] / step[2]
    first = np.ceil(first_arg)
    # Bound the ambiguity in one-step units: one quantum for the motif,
    # n for repeated-block rounding, and n for its ownership snap window.
    # Only in that band use source repeated depths, not the selected output.
    uncertain = _near_integer(first_arg, tolerance=(2 * n + 1) * _CUT_SEAM_FRAC)
    if np.any(uncertain):
        reference_orders = np.rint(
            (
                expected_z.reshape(n, -1)[:, uncertain]
                + (cut / n) * cell[2, 2]
                - motif[uncertain, 2]
            )
            / step[2]
        )
        first[uncertain] = reference_orders.min(axis=0)
    expected = first + np.arange(n)[:, None]
    if not np.array_equal(np.sort(orders, axis=0), expected):
        raise ValueError("The selected cut has missing or incorrect stacking images.")
    delta -= orders[:, :, None] * step
    lateral = np.rint(delta[:, :, :2] @ np.linalg.inv(cell[:2, :2]))
    # Same Cartesian image tolerance as the molecular cut diagnostic.
    if not np.allclose(delta, lateral @ cell[:2], atol=2e-8, rtol=0):
        raise ValueError("The selected cut has inconsistent primitive site images.")
