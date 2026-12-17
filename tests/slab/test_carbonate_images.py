"""Independent image-edge oracle for a synthetic P1 carbonate, not a real polymorph."""

from collections import Counter
from itertools import product
import json
from math import sqrt

import numpy as np
import pytest
from ase import Atoms
from ase.io import read

import calm

CELL = np.array([[5., 0., 0.], [-1.17, 6.2, 0.], [0., 0., 8.]])
UP = np.array([0., 0., 1.28])
OFFSET = np.array([.6, .8, 0]) * sqrt(3) * .64
BONDS = np.array([UP, OFFSET - UP / 2, -OFFSET - UP / 2])
# The five open intervals between consecutive layers have these midpoints
# in Å. Which ligand image lies outside a finite cut follows from its z.
CUTS = [(.84, "C", "O"), (2.32, "O", "Li"), (4.53, "Li", "Li"),
        (6.73, "Li", "O₂"), (7.88, "O₂", "C")]
ATOL = 2e-8  # Å, well below any image separation and the 1.28 Å bond


def carbonate(x=.031):
    c = np.array([x, .044, .025]) @ CELL
    return Atoms("CO3Li2", cell=CELL, pbc=True,
                 positions=[c, *(c + BONDS), [2.3, 2.1, 3.16], [2.8, 4.5, 5.9]])


def ligand_edges(atoms, *, finite):
    """Match each labeled vector, allowing lateral images but no vacuum repair."""
    cell = atoms.cell.array
    inverse = np.linalg.inv(cell)
    oxygens = np.flatnonzero(atoms.numbers == 8)
    used = set()
    edges = {}
    for c in np.flatnonzero(atoms.numbers == 6):
        for label, vector in enumerate(BONDS):
            delta = atoms.positions[oxygens] - atoms.positions[c] - vector
            images = -np.rint(delta @ inverse).astype(int)
            if finite:
                images[:, 2] = 0
            matches = np.flatnonzero(np.linalg.norm(delta + images @ cell, axis=1) < ATOL)
            assert len(matches) <= 1
            if len(matches):
                j = matches[0]
                assert oxygens[j] not in used
                used.add(oxygens[j])
                edges[c, label] = (oxygens[j], tuple(images[j]))
    return edges


def check_cut(atoms, cut, layers, tiles=1):
    count = layers * tiles**2
    assert atoms.pbc.all()
    assert Counter(atoms.symbols) == {"Li": 2*count, "C": count, "O": 3*count}
    np.testing.assert_allclose(atoms.cell.array[:2], CELL[:2] * tiles, rtol=0, atol=ATOL)
    assert np.linalg.norm(np.cross(*atoms.cell.array[:2])) == pytest.approx(31*tiles**2, abs=ATOL)

    # Enumerate the half-open interval starting at cut, independent of CALM
    # ordering, translation along z and ASE's POSCAR species permutation.
    source = carbonate()
    heights = (source.positions[:, 2] - cut) % 8
    heights += 5 - heights.min()
    np.testing.assert_allclose(atoms.cell[2], [0, 0, heights.max() + 8*(layers-1) + 5],
                               rtol=0, atol=ATOL)
    cell = atoms.cell.array
    inverse = np.linalg.inv(cell)
    sites = {}
    for i, j, k in product(range(tiles), range(tiles), range(layers)):
        positions = source.positions + [i, j, k] @ CELL
        positions[:, 2] = heights + 8*k
        delta = atoms.positions[None, :, :] - positions[:, None, :]
        images = np.rint(delta @ inverse)
        images[:, :, 2] = 0
        hits = np.linalg.norm(delta - images @ cell, axis=2) < ATOL
        assert np.all(hits.sum(axis=1) == 1)
        indices = hits.argmax(axis=1)
        np.testing.assert_array_equal(atoms.numbers[indices], source.numbers)
        for label, index in enumerate(indices):
            sites[i, j, k, label] = index
    assert len(set(sites.values())) == len(atoms)

    # In a finite cut, a ligand is retained exactly when its required
    # repeat is present. A severed edge is evidence of cleavage, never a
    # requirement that a molecule-preserving termination should break it.
    dz = np.floor((.2 + BONDS[:, 2] - cut) / 8) - np.floor((.2 - cut) / 8)
    expected = {}
    for i, j, k in product(range(tiles), range(tiles), range(layers)):
        for label, offset in enumerate(dz.astype(int)):
            if 0 <= k + offset < layers:
                expected[sites[i, j, k, 0], label] = sites[i, j, k + offset, label + 1]
    actual = ligand_edges(atoms, finite=True)
    assert {key: o for key, (o, _) in actual.items()} == expected
    assert ligand_edges(atoms, finite=False) == actual
    if len(actual) == 3*count:
        assert any(any(image[:2]) for _, image in actual.values())


@pytest.mark.parametrize("layers", [1, 3])
@pytest.mark.parametrize("images", ["direct", "wrapped", "negative"])
def test_labeled_carbonate_cuts_and_poscar(tmp_path, layers, images):
    bulk = carbonate()
    if images != "direct":
        bulk.wrap()
    if images == "negative":
        bulk.positions[1] -= CELL[2]
        bulk.positions[2] -= CELL[0] + CELL[1]
    assert len(ligand_edges(bulk, finite=False)) == 3
    material = calm.Material.from_ase(bulk)
    assert len(ligand_edges(material.conventional_atoms(), finite=False)) == 3
    surfaces = calm.generate_surfaces(material, miller=(0, 0, 1), layers=layers, vacuum=5)
    assert {surface.termination_shift for surface in surfaces} == set(range(len(CUTS)))
    for surface in surfaces:
        shift = surface.termination_shift
        cut, top, bottom = CUTS[shift]
        assert (surface.termination_top, surface.termination_bottom) == (top, bottom)
        slab = surface.to_ase()
        check_cut(slab, cut, layers)
        check_cut(slab.repeat((2, 2, 1)), cut, layers, tiles=2)
        path, metadata = calm.export(surface, tmp_path / f"{shift}.vasp", metadata="json")
        permutation = json.loads(metadata.read_text())["members"][0]["output_to_source"]
        assert sorted(permutation) == list(range(len(slab)))
        replay = read(path, format="vasp")
        np.testing.assert_array_equal(replay.numbers, slab.numbers[permutation])
        np.testing.assert_allclose(replay.positions, slab.positions[permutation], rtol=0, atol=ATOL)
        check_cut(replay, cut, layers)
