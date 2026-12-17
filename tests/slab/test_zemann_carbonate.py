"""Monoclinic Li2CO3 from J. Zemann, Acta Crystallographica 10 (1957) 664–666.

Reduced factual CIF input from COD 2310703, revision 303130 (CC0).
https://www.crystallography.net/cod/2310703.html
"""

from collections import Counter
from io import BytesIO
from itertools import product
from math import cos, radians, sin

import numpy as np
from ase.io import read

import calm

ZEMANN = b"""data_zemann
_space_group_IT_number 15
_cell_length_a 8.39
_cell_length_b 5
_cell_length_c 6.21
_cell_angle_alpha 90
_cell_angle_beta 114.5
_cell_angle_gamma 90
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
Li1 Li 0.203 0.45 0.84 1
O2 O 0.145 -0.067 0.32 1
C1 C 0 0.057 0.25 1
O1 O 0 0.313 0.25 1
"""


def oxygen_distances(atoms):
    translations = np.array(list(product((-1, 0, 1), repeat=3))) @ atoms.cell.array
    oxygen = atoms.positions[atoms.numbers == 8]
    carbon = atoms.positions[atoms.numbers == 6]
    delta = oxygen[None, :, None] + translations - carbon[:, None, None]
    return np.sort(np.linalg.norm(delta, axis=-1).reshape(len(carbon), -1))


def test_monoclinic_010_finite_cut():
    bulk = read(BytesIO(ZEMANN), format="cif")
    assert Counter(bulk.symbols) == {"Li": 8, "C": 4, "O": 12}
    for kind, symbol in zip(bulk.arrays["spacegroup_kinds"], bulk.symbols, strict=True):
        assert bulk.info["occupancy"][str(kind)] == {symbol: 1}
    # The two symmetry-related O2 vectors have fractions ±(.145,0,.07)
    # and b component -.124. O1 is directly above C along b by .256.
    beta = radians(114.5)
    short = ((.145*8.39 + .07*6.21*cos(beta))**2 + (.124*5)**2 + (.07*6.21*sin(beta))**2)**.5
    axial = .256*5
    distances = oxygen_distances(bulk)
    np.testing.assert_allclose(distances[:, :3], [[short, short, axial]]*4, atol=1e-9, rtol=0)
    assert np.all(distances[:, 3] > 3)

    material = calm.Material.from_ase(bulk)
    snapshot = material.to_ase()
    assert snapshot.info["spacegroup"]["number"] == 15
    np.testing.assert_array_equal(snapshot.info["spacegroup"]["rotations"], bulk.info["spacegroup"].rotations)
    np.testing.assert_array_equal(snapshot.numbers, bulk.numbers)
    np.testing.assert_array_equal(snapshot.positions, bulk.positions)
    surface = calm.generate_surfaces(material, miller=(0, 1, 0), layers=1, vacuum=5).one(termination_shift=3)
    slab = surface.to_ase()
    assert Counter(slab.symbols) == {"Li": 4, "C": 2, "O": 6}
    np.testing.assert_allclose(np.linalg.norm(np.cross(*slab.cell.array[:2])),
                               8.39*6.21*sin(beta), atol=1e-9, rtol=0)
    z = slab.positions[:, 2]
    np.testing.assert_allclose([z.min(), z.max(), slab.cell[2, 2]], [5, 7, 12], atol=1e-9, rtol=0)
    np.testing.assert_allclose(sorted(z[slab.numbers == 3]), [5, 5, 7, 7], atol=1e-9, rtol=0)
    # The occupied interval spans y=.05 through .45, bounded by Li.
    # Carbons are at .057 and .443. Their O2 pairs would lie at
    # -.067 and .567, respectively. Only the axial O1 lie inside.
    np.testing.assert_allclose(sorted(z[slab.numbers == 6]), [5.035, 6.965], atol=1e-9, rtol=0)
    distances = oxygen_distances(slab)
    np.testing.assert_allclose(distances[:, 0], axial, atol=1e-9, rtol=0)
    assert np.all(distances[:, 1] > 3)


def test_zemann_carbons_lose_opposite_ligands_at_the_two_faces(tmp_path):
    from calm.slab._molecular import severed_edges
    from calm.structure._molecular import ImageEdge, validate_group

    surface = calm.generate_surfaces(
        read(BytesIO(ZEMANN), format="cif"), miller=(0, 1, 0), layers=1, vacuum=5
    ).one(termination_shift=3)
    ids = ("Li1", "Li2", "Li3", "Li4", "Oa", "Ob", "Oc", "Od", "C1", "C2", "Oe", "Of")
    # In the C-centered primitive basis, a step of -b/2 is an image
    # along +a_prim or -b_prim. The other carbonate has opposite images.
    groups = (
        validate_group(("C1", "Oa", "Ob", "Oe"), (
            ImageEdge("C1", "Oa", (1, 0, 0)), ImageEdge("C1", "Ob", (0, -1, 0)),
            ImageEdge("C1", "Oe", (0, 0, 0)),
        )),
        validate_group(("C2", "Oc", "Od", "Of"), (
            ImageEdge("C2", "Oc", (-1, 0, 0)), ImageEdge("C2", "Od", (0, 1, 0)),
            ImageEdge("C2", "Of", (0, 0, 0)),
        )),
    )
    primitive = surface.material.primitive_atoms()
    for group in groups:
        vectors = [
            primitive.positions[ids.index(edge.target)] + edge.shift @ primitive.cell.array
            - primitive.positions[ids.index(edge.source)]
            for edge in group.edges
        ]
        # Independent Cartesian projections of the published O2 fractions.
        x = .145*8.39 + .07*6.21*cos(radians(114.5))
        z = .07*6.21*sin(radians(114.5))
        sign = 1 if group.sites[0] == "C1" else -1
        np.testing.assert_allclose(vectors, sign * np.array([
            [x, -.62, z], [-x, -.62, -z], [0, 1.28, 0],
        ]), atol=1e-9, rtol=0)
    before = surface.to_ase()
    broken = severed_edges(surface, primitive_site_ids=ids, groups=groups)
    assert sorted((c.edge.source, c.edge.target, c.source_face, c.target_face) for c in broken) == [
        ("C1", "Oa", "bottom", "top"), ("C1", "Ob", "bottom", "top"),
        ("C2", "Oc", "top", "bottom"), ("C2", "Od", "top", "bottom"),
    ]
    path = calm.export(surface, tmp_path / "cut.vasp")[0]
    exported = read(path, format="vasp")
    assert Counter(exported.symbols) == Counter(before.symbols)
    np.testing.assert_allclose(oxygen_distances(exported), oxygen_distances(before), atol=1e-9, rtol=0)
