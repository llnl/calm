"""Internal topology of explicitly supplied periodic groups. No bond inference."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import InitVar, dataclass, field
from numbers import Integral
from types import MappingProxyType

Image = tuple[int, int, int]
_ORIGIN = (0, 0, 0)


def _site(value: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Site IDs must be nonempty strings.")


@dataclass(frozen=True, slots=True)
class ImageEdge:
    """Bond from source to target + shift @ cell, with ASE cell rows."""

    source: str
    target: str
    shift: Image

    def __post_init__(self) -> None:
        _site(self.source)
        _site(self.target)
        shift = tuple(self.shift)
        if len(shift) != 3 or any(isinstance(n, bool) or not isinstance(n, Integral) for n in shift):
            raise ValueError("A periodic image shift requires three integers.")
        shift = tuple(map(int, shift))  # Python integers also keep long paths exact.
        if self.source == self.target and shift == _ORIGIN:
            raise ValueError("A site cannot be bonded to itself in the same image.")
        object.__setattr__(self, "shift", shift)


@dataclass(frozen=True, slots=True)
class GroupTopology:
    """Finite images relative to the first site, or a nonzero network cycle witness."""

    sites: tuple[str, ...]
    edges: tuple[ImageEdge, ...]
    periodic: InitVar[bool] = field(kw_only=True)
    images: Mapping[str, Image] | None = field(init=False)
    winding: Image = field(init=False)

    def __post_init__(self, periodic: bool) -> None:
        # A lift is derived evidence. A caller must never be able to pair
        # unrelated images or a fabricated zero winding with these edges.
        ids, bonds = tuple(self.sites), tuple(self.edges)
        images, winding = _lift_images(ids, bonds, periodic=periodic)
        object.__setattr__(self, "sites", ids)
        object.__setattr__(self, "edges", bonds)
        object.__setattr__(self, "images", images)
        object.__setattr__(self, "winding", winding)


def validate_group(
    sites: Iterable[str], edges: Iterable[ImageEdge], *, periodic: bool = False
) -> GroupTopology:
    """Check a connected group of stable source IDs before using it on a cut.

    Along each edge i→j we require image[j] - image[i] = shift. Two
    different paths to j must agree for a finite group. Nonzero winding
    may mean erroneous labels or an infinite network. Only an explicit
    network declaration permits it and no finite images are then returned.
    """
    return GroupTopology(tuple(sites), tuple(edges), periodic=periodic)


def check_shared_sites(groups: Sequence[GroupTopology]) -> None:
    """Overlapping finite declarations can jointly imply a periodic network."""
    ids = tuple(dict.fromkeys(site for group in groups for site in group.sites))
    if len(ids) < sum(len(group.sites) for group in groups):
        bonds = tuple(edge for group in groups for edge in group.edges)
        _lift_images(ids, bonds, periodic=False, connected=False)


def _lift_images(
    ids: tuple[str, ...], bonds: tuple[ImageEdge, ...], *, periodic: bool, connected: bool = True
) -> tuple[Mapping[str, Image] | None, Image]:
    if type(periodic) is not bool:
        raise TypeError("periodic must be a boolean.")
    adjacency: dict[str, list[tuple[str, Image]]] = {}
    for site in ids:
        _site(site)
        adjacency[site] = []
    if not ids or len(adjacency) != len(ids):
        raise ValueError("A group requires one or more unique site IDs.")
    for edge in bonds:
        if not isinstance(edge, ImageEdge):
            raise TypeError("Expected directed ImageEdge records.")
        if edge.source not in adjacency or edge.target not in adjacency:
            raise ValueError("A group edge refers to an unknown site ID.")
        adjacency[edge.source].append((edge.target, edge.shift))
        x, y, z = edge.shift
        adjacency[edge.target].append((edge.source, (-x, -y, -z)))

    images = {}
    winding = _ORIGIN
    for root in ids:
        if root in images:
            continue
        if images and connected:
            raise ValueError("Group site IDs must form one connected component.")
        images[root] = _ORIGIN
        pending = [root]
        while pending:
            source = pending.pop()
            x, y, z = images[source]
            for target, (dx, dy, dz) in adjacency[source]:
                image = (x + dx, y + dy, z + dz)
                if target not in images:
                    images[target] = image
                    pending.append(target)
                elif image != images[target] and winding == _ORIGIN:
                    a, b, c = images[target]
                    winding = (image[0] - a, image[1] - b, image[2] - c)
    if winding != _ORIGIN and not periodic:
        raise ValueError(
            f"Finite group has nonzero winding {winding}. Check signed image shifts. "
            "A periodic network cannot be checked as a finite molecule."
        )
    if periodic and winding == _ORIGIN:
        raise ValueError("A connected group with zero winding is finite.")
    return (None if periodic else MappingProxyType(images)), winding
