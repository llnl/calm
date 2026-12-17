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
    return sites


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
        assert surface.vacuum_per_side == 5
        assert surface.vacuum == pytest.approx(10, abs=ATOL, rel=0)
        slab = surface.to_ase()
        check_cut(slab, cut, layers)
        check_cut(slab.repeat((2, 2, 1)), cut, layers, tiles=2)
        path, metadata = calm.export(surface, tmp_path / f"{shift}.vasp", metadata="json")
        permutation = json.loads(metadata.read_text())["members"][0]["output_to_source"]
        assert sorted(permutation) == list(range(len(slab)))
        replay = read(path, format="vasp")
        for atoms in (slab, replay):
            np.testing.assert_array_equal(atoms.pbc, [True, True, True])
            z = atoms.positions[:, 2]
            padding = [z.min(), atoms.cell[2, 2] - z.max()]
            np.testing.assert_allclose(padding, [5, 5], atol=ATOL, rtol=0)
        np.testing.assert_array_equal(replay.numbers, slab.numbers[permutation])
        np.testing.assert_allclose(replay.positions, slab.positions[permutation], rtol=0, atol=ATOL)
        check_cut(replay, cut, layers)


@pytest.mark.parametrize("x", [.999995, .99998, .000005])
def test_public_wrapping_seam_preserves_all_signed_bonds(x):
    slab = calm.generate_surfaces(
        carbonate(x), miller=(0, 0, 1), layers=1, vacuum=5
    ).one(termination_shift=2).to_ase()
    assert Counter(slab.symbols) == {"C": 1, "Li": 2, "O": 3}
    edges = ligand_edges(slab, finite=True)
    assert {label for _, label in edges} == {0, 1, 2}
    assert any(any(image[:2]) for _, image in edges.values())
    assert ligand_edges(slab, finite=False) == edges


@pytest.mark.parametrize("x", [.999995, .99998, .000005])
@pytest.mark.parametrize("cell", [np.diag([10., 8., 6.]), CELL])
def test_signed_wrapping_seam(x, cell):
    from calm.slab.oriented.builder import _finalize_wrap_and_clamp

    # Deliberately separate two projected sites on opposite sides of x=0.
    # Their signed minimum-image separation is nonzero even at the seam.
    source = np.array([[x, .34, .28], [1-x, .34, .28], [x-2, 1.46, .61]])
    atoms = Atoms("COLi", scaled_positions=source, cell=cell, pbc=True)
    block, slab = _finalize_wrap_and_clamp(atoms, atoms.copy())
    for observed in (block, slab):
        assert len(observed) == 3
        expected = (source % 1) @ cell
        np.testing.assert_allclose(observed.positions, expected, rtol=0, atol=2e-11)
        delta = observed.positions[1:] - observed.positions[0]
        shifts = np.rint(delta @ np.linalg.inv(cell))
        signed = (source[1:] - source[0]) - np.rint(source[1:] - source[0])
        np.testing.assert_allclose(delta - shifts @ cell, signed @ cell, rtol=0, atol=2e-11)


@pytest.mark.parametrize("layers", [1, 3])
@pytest.mark.parametrize("vacuum", [0, 1e-6, 5])
def test_exact_severed_edges_on_synthetic_cuts(layers, vacuum, tmp_path):
    from calm.slab._molecular import severed_edges
    from calm.structure._molecular import ImageEdge, validate_group

    ids = ("C", "O1", "O2", "O3", "Li1", "Li2")
    group = validate_group(ids[:4], (
        ImageEdge("C", "O1", (0, 0, 0)),
        ImageEdge("C", "O2", (0, 0, -1)),
        ImageEdge("C", "O3", (-1, -1, -1)),
    ))
    surfaces = calm.generate_surfaces(carbonate(), miller=(0, 0, 1), layers=layers, vacuum=vacuum)
    for surface in surfaces:
        before = surface.to_ase()
        broken = severed_edges(surface, primitive_site_ids=ids, groups=(group,))
        expected = {0: {"O1": "top"}, 4: {"O2": "bottom", "O3": "bottom"}}.get(surface.termination_shift, {})
        assert len(broken) == len(expected)
        assert {cut.edge.target: cut.source_face for cut in broken} == expected
        for cut in broken:
            assert cut.target_face == ("bottom" if cut.source_face == "top" else "top")
            assert before.symbols[cut.source_index] == "C"
            assert before.symbols[cut.target_index] == "O"
            assert cut.edge == group.edges[ids.index(cut.edge.target) - 1]
        if broken and vacuum == 5:
            path, meta = calm.export(surface, tmp_path / f"{surface.termination_shift}.vasp", metadata="json")
            to_source = json.loads(meta.read_text())["members"][0]["output_to_source"]
            sites = check_cut(read(path, format="vasp"), CUTS[surface.termination_shift][0], layers)
            for cut in broken:
                top = cut.source_face == "top"
                assert cut.source_index == to_source[sites[0, 0, layers-1 if top else 0, 0]]
                ligand = ids.index(cut.edge.target)
                assert cut.target_index == to_source[sites[0, 0, 0 if top else layers-1, ligand]]
        np.testing.assert_array_equal(before.positions, surface.to_ase().positions)
    one_shot = iter([group])
    assert len(severed_edges(surfaces[0], primitive_site_ids=ids, groups=one_shot)) == 1
    with pytest.raises(ValueError, match="reusable"):
        severed_edges(surfaces[4], primitive_site_ids=ids, groups=one_shot)


def test_undeclared_sites_and_winding_are_never_treated_as_intact():
    from calm.slab._molecular import severed_edges
    from calm.structure._molecular import ImageEdge, validate_group

    ids = ("C", "O1", "O2", "O3", "Li1", "Li2")
    surface = calm.generate_surfaces(carbonate(), miller=(0, 0, 1), layers=1)[0]
    network = validate_group(["C"], [ImageEdge("C", "C", (0, 0, 1))], periodic=True)
    with pytest.raises(ValueError, match="network"):
        severed_edges(surface, primitive_site_ids=ids, groups=[network])
    with pytest.raises(ValueError, match="site"):
        severed_edges(surface, primitive_site_ids=ids, groups=[validate_group(["unknown"], [])])


def test_missing_bond_evidence_cannot_report_an_intact_cut():
    from types import SimpleNamespace

    from calm.slab._molecular import severed_edges
    from calm.structure._molecular import ImageEdge, validate_group

    ids = ("C", "O1", "O2", "O3", "Li1", "Li2")
    surface = calm.generate_surfaces(carbonate(), miller=(0, 0, 1), layers=1).one(termination_shift=0)
    # This cut severs C–O1. An isolated graph vertex gives no evidence
    # about that bond, even alongside another, genuinely intact bond.
    empty = validate_group(("C",), ())
    intact = validate_group(("C", "O2"), (ImageEdge("C", "O2", (0, 0, -1)),))
    assert severed_edges(surface, primitive_site_ids=ids, groups=(intact,)) == ()
    for groups in ((empty,), (intact, empty)):
        with pytest.raises(ValueError, match="bond"):
            severed_edges(surface, primitive_site_ids=ids, groups=groups)
    unchecked = SimpleNamespace(sites=intact.sites, edges=intact.edges, images={})
    with pytest.raises(TypeError, match="validated"):
        severed_edges(surface, primitive_site_ids=ids, groups=(unchecked,))


def test_declared_carbonate_images_survive_standardization_and_reversal():
    from calm.slab._molecular import severed_edges
    from calm.structure._molecular import ImageEdge, validate_group

    ids = ("C", "O1", "O2", "O3", "Li1", "Li2")
    source = carbonate()
    images = np.array([(1, -1, 2), (-2, 1, 0), (0, 1, -2), (-1, 0, 1), (0, 0, 0), (0, 0, 0)])
    source.positions += images @ CELL
    material = calm.Material.from_ase(source)
    motif = material.primitive_atoms()
    # P1, same basis and site order. Check the full positions, since
    # chemical symbols alone cannot distinguish the three oxygen sites.
    np.testing.assert_array_equal(motif.numbers, source.numbers)
    np.testing.assert_allclose(motif.cell.array, CELL, rtol=0, atol=ATOL)
    offsets = np.array([(-1, 1, -2), (2, -1, 0), (0, -1, 3), (2, 1, 0), (0, 0, 0), (0, 0, 0)])
    np.testing.assert_allclose(motif.positions, source.positions + offsets @ CELL, rtol=0, atol=ATOL)
    # The declared O3→C bond points opposite to the other two. Transport
    # each signed shift from the source by adding s_source - s_target.
    edges = []
    for i, j, vector in ((0, 1, BONDS[0]), (0, 2, BONDS[1]), (3, 0, -BONDS[2])):
        shift = images[i] - images[j] + offsets[i] - offsets[j]
        edge = ImageEdge(ids[i], ids[j], tuple(shift))
        actual = motif.positions[j] + edge.shift @ motif.cell.array - motif.positions[i]
        np.testing.assert_allclose(actual, vector, rtol=0, atol=ATOL)
        edges.append(edge)
    group = validate_group(ids[:4], edges)
    assert group.images == {"C": (0, 0, 0), "O1": (0, 0, 0), "O2": (0, 0, -1), "O3": (-1, -1, -1)}
    cuts = calm.generate_surfaces(material, miller=(0, 0, 1), layers=1, vacuum=5)
    intact = cuts.one(termination_shift=2)
    assert severed_edges(intact, primitive_site_ids=ids, groups=(group,)) == ()
    # [7.88, 15.88) retains C at 8.20 and the two lower oxygens at
    # 15.56. Their intended images at 7.56 lie below the bottom face.
    cut = cuts.one(termination_shift=4)
    broken = severed_edges(cut, primitive_site_ids=ids, groups=(group,))
    assert [(b.edge, b.source_index, b.target_index, b.source_face, b.target_face) for b in broken] == [
        (ImageEdge("C", "O2", (0, 0, -1)), 0, 2, "bottom", "top"),
        (ImageEdge("O3", "C", (1, 1, 1)), 3, 0, "top", "bottom"),
    ]
