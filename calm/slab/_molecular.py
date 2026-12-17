"""Internal, opt-in checks for explicit groups on existing geometric cuts."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from calm.structure._molecular import GroupTopology, ImageEdge

if TYPE_CHECKING:
    from calm.slab.surface import Surface


@dataclass(frozen=True, slots=True)
class SeveredEdge:
    """The two separated ends, indexed in the returned surface's ASE order."""

    edge: ImageEdge
    source_index: int
    target_index: int
    source_face: str
    target_face: str


def _repeat_indices(surface: Surface, ids: tuple[str, ...]):
    """Verify the cell-major ASE ordering and recover primitive translation labels."""
    primitive = surface.material.primitive_atoms()
    slab = surface.to_ase()
    if (
        len(ids) != len(primitive) or any(not isinstance(i, str) or not i.strip() for i in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("Each primitive site must have one distinct stable ID.")
    layers = surface.layers
    if not np.array_equal(slab.numbers, np.tile(primitive.numbers, layers)):
        raise ValueError("Slab sites do not match the repeated primitive motif.")

    # Undo a near-boundary ASE image choice on the detached copy. This
    # defines the finite interval only. No edges are joined across z.
    slab.set_scaled_positions(slab.get_scaled_positions(wrap=True))
    transforms = surface.transforms
    if transforms["supercell_reference"] != "primitive":
        raise ValueError("Expected primitive-bulk construction evidence.")
    frame = np.asarray(transforms["M_conv_to_slab_cart"])
    hkl = tuple(int(n) for n in transforms["miller_primitive"])
    cell = primitive.cell.array @ frame.T
    delta = slab.positions.reshape(layers, len(ids), 3) - primitive.positions @ frame.T
    delta -= delta[0, 0].copy()  # one common origin shift, including vacuum
    images = np.rint(delta @ np.linalg.inv(cell))
    if not np.allclose(images @ cell, delta, rtol=0, atol=2e-8):
        raise ValueError("Cannot verify primitive site images on this surface.")

    # The saturated surface kernel consists of translations n with
    # h·n = 0. Quotienting out these translations keeps lateral bonds.
    repeats = {}
    for i, site in enumerate(ids):
        orders = {int(order): i + k*len(ids) for k, order in enumerate(images[:, i] @ hkl)}
        if len(orders) != layers or max(orders) - min(orders) != layers - 1:
            raise ValueError("Incomplete primitive repeat sequence on this surface.")
        repeats[site] = (min(orders), orders)
    return hkl, repeats


def severed_edges(
    surface: Surface, *, primitive_site_ids: Sequence[str], groups: Iterable[GroupTopology]
) -> tuple[SeveredEdge, ...]:
    """Check verified finite groups in this material's primitive ASE order.

    IDs must be verified by the caller against the standardized
    material.primitive_atoms() order, including the choice of images.
    The directed shift is relative to those primitive sites. A missing
    target above the occupied interval cuts the source at the top face and
    leaves the corresponding target image on the bottom side, and vice versa.
    Indices refer to the unmodified slab before any export permutation.
    Every group must declare at least one bond. An empty result then
    means only that the declared bonds are intact at this cut.
    """
    groups = tuple(groups)
    if not groups:
        raise ValueError("No groups supplied. Pass a reusable tuple of verified groups for each cut.")
    hkl, repeats = _repeat_indices(surface, tuple(primitive_site_ids))
    broken = []
    for group in groups:
        if not isinstance(group, GroupTopology):
            raise TypeError("Expected a validated group of directed image bonds.")
        if group.images is None:
            raise ValueError("A periodic network has no finite molecular cut diagnostic.")
        if any(site not in repeats for site in group.sites):
            raise ValueError("An explicit group names an unknown primitive site.")
        if not group.edges:
            raise ValueError("Each group must declare at least one bond to check a cut.")
        for edge in group.edges:
            step = sum(h*n for h, n in zip(hkl, edge.shift, strict=True))
            start, targets = repeats[edge.target]
            for order, source in repeats[edge.source][1].items():
                target = order + step
                if target in targets:
                    continue
                faces = ("bottom", "top") if target < start else ("top", "bottom")
                partner = targets[start + (target - start) % surface.layers]
                broken.append(SeveredEdge(edge, source, partner, *faces))
    return tuple(broken)
