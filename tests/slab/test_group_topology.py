"""Explicit periodic bonds use additive integer images in ASE's row cell."""

import numpy as np
import pytest

from calm.structure._molecular import GroupTopology, ImageEdge, validate_group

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


def test_computed_lifts_cannot_be_supplied_in_place_of_validation():
    # Otherwise an inconsistent declaration can carry a fabricated zero winding.
    edges = (ImageEdge("X", "X", (0, 1, 0)),)
    for options in ({}, {"periodic": False}):
        with pytest.raises(TypeError, match="images"):
            GroupTopology(("X",), edges, images={"X": (0, 0, 0)}, winding=(0, 0, 0), **options)
    with pytest.raises(ValueError, match="nonzero winding"):
        GroupTopology(("X",), edges, periodic=False)
    with pytest.raises(ValueError, match="nonzero winding"):
        validate_group(("X",), edges)


# A synthetic graph, independent of any chemical assignment. Following
# A→B→C→D along the first three bonds gives these exact integer lifts.
LIFTS = {"A": (0, 0, 0), "B": (1, -2, 0), "C": (1, 0, 1), "D": (-1, 1, 1)}
TREE = (
    ImageEdge("B", "A", (-1, 2, 0)),
    ImageEdge("B", "C", (0, 2, 1)),
    ImageEdge("D", "C", (2, -1, 0)),
)
CHORDS = (
    ImageEdge("D", "A", (1, -1, -1)),  # closes the ring
    ImageEdge("C", "A", (-1, 0, -1)),
    ImageEdge("B", "D", (-2, 3, 1)),
    ImageEdge("A", "B", (1, -2, 0)),  # reverse of B→A
)


@pytest.mark.parametrize("reverse", [False, True])
def test_every_chord_agrees_with_the_independent_tree_lifts(reverse):
    sites = tuple(LIFTS)
    edges = TREE + CHORDS
    if reverse:
        sites = sites[::-1]
        edges = tuple(ImageEdge(e.target, e.source, tuple(-n for n in e.shift)) for e in reversed(edges))
    expected = {site: tuple(np.subtract(image, LIFTS[sites[0]])) for site, image in LIFTS.items()}
    for edge in edges:
        assert tuple(np.subtract(expected[edge.target], expected[edge.source])) == edge.shift
    group = validate_group(sites, iter(edges))
    assert group.images == expected
    assert group.edges == edges
    assert group.winding == (0, 0, 0)


@pytest.mark.parametrize("index", range(len(CHORDS)))
def test_one_inconsistent_chord_invalidates_the_whole_declaration(index):
    edge = CHORDS[index]
    x, y, z = edge.shift
    bad = ImageEdge(edge.source, edge.target, (x, y + 1, z))
    edges = (*TREE, *CHORDS[:index], bad, *CHORDS[index+1:])
    with pytest.raises(ValueError, match="nonzero winding"):
        validate_group(LIFTS, edges)
    network = validate_group(LIFTS, edges, periodic=True)
    assert network.images is None
    assert network.winding in {(0, 1, 0), (0, -1, 0)}
