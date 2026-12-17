"""Explicit periodic bonds use additive integer images in ASE's row cell."""

import numpy as np
import pytest

from calm.structure._molecular import ImageEdge, validate_group

SITES = ("C", "O1", "O2", "O3")
EDGES = (
    ImageEdge("C", "O1", (0, 0, 0)),
    ImageEdge("O2", "C", (0, 0, 1)),
    ImageEdge("C", "O3", (-1, -1, -1)),
)


def test_labeled_carbonate_with_reversed_edge_and_closed_cycle():
    closing = ImageEdge("O2", "O3", (-1, -1, 0))
    group = validate_group(SITES, (*EDGES, closing))
    assert group.images == dict(zip(SITES, [(0, 0, 0), (0, 0, 0), (0, 0, -1), (-1, -1, -1)], strict=True))
    assert group.edges == (*EDGES, closing)
    reanchored = validate_group(SITES[::-1], (*reversed(EDGES), closing))
    for site in SITES:
        assert tuple(np.subtract(reanchored.images[site], reanchored.images["C"])) == group.images[site]
    with pytest.raises(TypeError):
        group.images["C"] = (1, 2, 3)
    with pytest.raises(ValueError, match="zero winding"):
        validate_group(SITES, EDGES, periodic=True)


def test_nonzero_winding_requires_explicit_network_interpretation():
    edges = (*EDGES, ImageEdge("O2", "O3", (-1, -1, 1)))
    with pytest.raises(ValueError, match="nonzero winding"):
        validate_group(SITES, edges)
    network = validate_group(SITES, edges, periodic=True)
    assert network.images is None
    assert network.winding in ((0, 0, 1), (0, 0, -1))
    chain = validate_group(("X",), (ImageEdge("X", "X", (1, 0, 0)),), periodic=True)
    assert chain.winding == (1, 0, 0)


@pytest.mark.parametrize("shift", [(1, 0), (True, 0, 0), (1., 0, 0), (0, -1, 0, 1)])
def test_require_exact_image_triples(shift):
    with pytest.raises(ValueError, match="three integers"):
        ImageEdge("a", "b", shift)


def test_group_requires_bound_unique_sites_and_connectivity():
    with pytest.raises(ValueError, match="unique"):
        validate_group((*SITES, "C"), EDGES)
    with pytest.raises(ValueError, match="unknown"):
        validate_group(SITES[:-1], EDGES)
    with pytest.raises(ValueError, match="connected"):
        validate_group((*SITES, "Li"), EDGES)
    with pytest.raises(ValueError, match="itself"):
        ImageEdge("C", "C", (0, 0, 0))


def test_long_chain_accumulates_exact_images_without_recursion():
    names = tuple(map(str, range(3001)))
    shift = np.array([2**63-1, -2, 1], dtype=np.int64)
    edges = tuple(ImageEdge(a, b, shift) for a, b in zip(names[:-1], names[1:], strict=True))
    shift[:] = 0
    group = validate_group(names, edges)
    assert group.images["3000"] == (3000*(2**63-1), -6000, 3000)
