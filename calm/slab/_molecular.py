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
class EdgeDeclaration:
    """A directed bond as entered, with zero-based group and edge indices."""

    group_index: int
    edge_index: int
    edge: ImageEdge


@dataclass(frozen=True, slots=True)
class SeveredEdge:
    """One retained end per face in the first declaration's direction.

    For a reversed declaration exchange source and target, including faces.
    Orders label retained images relative to the slab's first site. The
    two ends belong to different bulk copies of the severed bond.
    """

    declarations: tuple[EdgeDeclaration, ...]
    source_index: int
    target_index: int
    source_face: str
    target_face: str
    source_order: int
    target_order: int

    @property
    def edge(self) -> ImageEdge:
        return self.declarations[0].edge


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

    # Recover the selected [0, 1) normal interval from ASE's choice of
    # images. Snap only the image decision at the builder's 12-decimal
    # fractional precision. Keep genuine tiny padding on either face.
    z = slab.get_scaled_positions(wrap=False)[:, 2]
    tolerance = 1e-12
    if surface.vacuum_per_side > 0:
        tolerance = min(tolerance, 0.5 * surface.vacuum_per_side / abs(slab.cell[2, 2]))
    nearest = np.rint(z)
    periods = np.where(np.abs(z - nearest) <= tolerance, nearest, np.floor(z))
    positions = slab.positions - periods[:, None] * slab.cell.array[2]
    transforms = surface.transforms
    if transforms["supercell_reference"] != "primitive":
        raise ValueError("Expected primitive-bulk construction evidence.")
    frame = np.asarray(transforms["M_conv_to_slab_cart"])
    hkl = tuple(int(n) for n in transforms["miller_primitive"])
    cell = primitive.cell.array @ frame.T
    delta = positions.reshape(layers, len(ids), 3) - primitive.positions @ frame.T
    delta -= delta[0, 0].copy()  # one common origin shift, including vacuum
    images = np.rint(delta @ np.linalg.inv(cell))
    if np.any(np.abs(images) >= 2**53) or not np.allclose(images @ cell, delta, rtol=0, atol=2e-8):
        raise ValueError("Cannot verify primitive site images on this surface.")

    # The saturated surface kernel consists of translations n with
    # h·n = 0. Quotienting out these translations keeps lateral bonds.
    h, k, ell = hkl
    repeats = {}
    for i, site in enumerate(ids):
        # Python integers keep h·n exact even when large terms cancel.
        orders = {
            h*x + k*y + ell*z: i + layer*len(ids)
            for layer, (x, y, z) in enumerate(images[:, i].astype(np.int64).tolist())
        }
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
    One record contributes one end to each face, irrespective of how
    often either direction was declared. Every group must declare at
    least one bond. An empty result means only that the declared bonds
    are intact at this cut.
    """
    groups = tuple(groups)
    if not groups:
        raise ValueError("No groups supplied. Pass a reusable tuple of verified groups for each cut.")
    hkl, repeats = _repeat_indices(surface, tuple(primitive_site_ids))
    # Two declarations address the same family of physical bonds only
    # under (i, j, t) ↔ (j, i, -t). Keep the full lateral shift here.
    families: dict[tuple[str, str, tuple[int, ...]], list[EdgeDeclaration]] = {}
    for group_index, group in enumerate(groups):
        if not isinstance(group, GroupTopology):
            raise TypeError("Expected a validated group of directed image bonds.")
        if group.images is None:
            raise ValueError("A periodic network has no finite molecular cut diagnostic.")
        if any(site not in repeats for site in group.sites):
            raise ValueError("An explicit group names an unknown primitive site.")
        if not group.edges:
            raise ValueError("Each group must declare at least one bond to check a cut.")
        for edge_index, edge in enumerate(group.edges):
            if edge.source < edge.target:
                key = edge.source, edge.target, edge.shift
            else:
                key = edge.target, edge.source, tuple(-n for n in edge.shift)
            families.setdefault(key, []).append(EdgeDeclaration(group_index, edge_index, edge))

    broken = []
    for entries in families.values():
        declarations = tuple(entries)
        edge = declarations[0].edge
        step = sum(h*n for h, n in zip(hkl, edge.shift, strict=True))
        start, targets = repeats[edge.target]
        for order, source in repeats[edge.source][1].items():
            target = order + step
            if target in targets:
                continue
            faces = ("bottom", "top") if target < start else ("top", "bottom")
            # Only after proving the loss, locate the opposite retained
            # end by translation of the bond by whole slab repeats.
            # No endpoint outside the slab contributes to either face.
            partner = start + (target - start) % surface.layers
            broken.append(SeveredEdge(declarations, source, targets[partner], *faces, order, partner))
    return tuple(broken)
