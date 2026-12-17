"""Image transport on a skew P1 carbonate with known Cartesian partners."""

from collections import Counter
import json
from types import SimpleNamespace

from ase.io import read
import numpy as np
import pytest

import calm
from calm.slab._molecular import severed_edges
from calm.structure._molecular import ImageEdge, validate_group
from tests.slab.test_carbonate_images import ATOL, BONDS, CELL, CUTS, carbonate

IDS = ("C", "O1", "O2", "O3", "Li1", "Li2")
SHIFTS = np.array([(1, -1, 2), (-2, 1, 0), (0, 1, -2), (-1, 0, 1), (0, 0, 0), (0, 0, 0)])
SHEAR = np.array([[1, 1, 1], [0, 1, -1], [0, 0, 1]])
INVERSE = np.array([[1, -1, -2], [0, 1, 1], [0, 0, 1]])


def close(actual, expected):
    np.testing.assert_allclose(actual, expected, atol=ATOL, rtol=0)


def _transported_source(rebase):
    source = carbonate()
    delta = np.array([1.37, -.30, 2.13])
    source.positions += delta + SHIFTS @ CELL
    u, inverse = (SHEAR, INVERSE) if rebase else (np.eye(3, dtype=int),)*2
    np.testing.assert_array_equal(u @ inverse, np.eye(3))
    source.set_cell(u @ CELL)
    # In the original unwrapped motif each bond has zero shift.
    shifts = (SHIFTS[0] - SHIFTS[1:4]) @ inverse
    h = u @ [0, 0, 1]
    close(np.linalg.solve(source.cell.array, h), [0., 0., 1/8])
    close(source.positions[1:4] + shifts @ source.cell.array - source.positions[0], BONDS)

    material = calm.Material.from_ase(source)
    primitive = material.primitive_atoms()
    rotation = np.array(material.standardization["rigid_rotation_standardized_cart"])
    close(rotation @ rotation.T, np.eye(3))
    close(np.linalg.det(rotation), 1)
    close(primitive.cell.array, CELL)
    close(rotation @ [0, 0, 1], [0, 0, 1])
    np.testing.assert_array_equal(source.numbers, primitive.numbers)
    # Here P1 preserves the order. Verify site translations before using them.
    lattice = np.linalg.inv(CELL)
    basis = np.rint(source.cell.array @ rotation.T @ lattice).astype(int)
    offsets = np.rint((primitive.positions - source.positions @ rotation.T) @ lattice).astype(int)
    close(basis @ CELL, source.cell.array @ rotation.T)
    close(primitive.positions, source.positions @ rotation.T + offsets @ CELL)
    np.testing.assert_array_equal(basis @ [0, 0, 1], h)
    edges = []
    for j, shift in enumerate(shifts, start=1):
        t = shift @ basis + offsets[0] - offsets[j]
        close(primitive.positions[j] + t @ CELL - primitive.positions[0], rotation @ BONDS[j-1])
        edges.append(ImageEdge("C", IDS[j], tuple(t)))
    return material, validate_group(IDS[:4], edges), rotation, delta


def _retained_sites(atoms, phase, frame, origin, sign):
    # Clip original Cartesian sites at the translated plane before rotation.
    # Recover the full site identity without assuming an export order.
    lower = CUTS[phase][0] + origin[2]
    retained = {}
    positions = carbonate().positions + origin
    for k in range(-1, 4):
        for label, xyz in zip(IDS, positions + k*CELL[2], strict=True):
            if lower <= xyz[2] < lower + 16:
                retained[label, k] = frame @ xyz
    positions = np.array(list(retained.values()))
    heights = positions[:, 2]
    span = np.ptp(heights)
    heights += 5 - heights.min()
    close(atoms.cell[2], [0, 0, span + 10])
    close([atoms.positions[:, 2].min(), atoms.positions[:, 2].max()], [5, 5 + span])
    assert Counter(atoms.symbols) == {"Li": 4, "C": 2, "O": 6}
    assert atoms.pbc.all()
    cell = atoms.cell.array
    differences = positions[:, None] - atoms.positions
    images = np.rint(differences @ np.linalg.inv(cell))
    images[:, :, 2] = 0
    hit = np.linalg.norm(differences - images @ cell, axis=2) < ATOL
    assert np.all(hit.sum(axis=0) == 1) and np.all(hit.sum(axis=1) == 1)
    indices = dict(zip(retained, hit.argmax(axis=1), strict=True))
    for (label, k), index in indices.items():
        assert atoms[index].symbol == label.rstrip("123")
        if label == "C":
            for j, vector in enumerate(BONDS, start=1):
                if (IDS[j], k) in indices:
                    bond = atoms.positions[indices[IDS[j], k]] - atoms.positions[index]
                    lateral = np.rint((bond - frame @ vector) @ np.linalg.inv(cell))
                    assert lateral[2] == 0
                    close(bond - lateral @ cell, frame @ vector)
    close(frame @ [0, 0, 1], [0, 0, sign])
    return indices, span


@pytest.mark.parametrize("rebase", [False, True])
@pytest.mark.parametrize("sign", [1, -1])
def test_transported_cut_and_export(rebase, sign, tmp_path):
    material, group, rotation, origin = _transported_source(rebase)
    surfaces = calm.generate_surfaces(material, miller=(0, 0, sign), layers=2, vacuum=5)
    for phase in (0, 2, 4):
        _, top, bottom = CUTS[phase]
        if sign < 0:
            top, bottom = bottom, top
        surface = surfaces.one(termination_top=top, termination_bottom=bottom)
        frame = np.diag([1, sign, sign]) @ rotation
        close(surface.transforms["M_conv_to_slab_cart"], np.diag([1, sign, sign]))
        sites, span = _retained_sites(surface.to_ase(), phase, frame, origin, sign)
        close([surface.thickness, surface.area, surface.vacuum], [span, 31, 10])
        broken = severed_edges(surface, primitive_site_ids=IDS, groups=[group])
        path, metadata = calm.export(surface, tmp_path / f"{phase}.vasp", metadata="json")
        member, = json.loads(metadata.read_text())["members"]
        assert member["termination_shift"] == surface.termination_shift
        to_source = member["output_to_source"]
        assert to_source != list(range(len(sites)))
        exported, _ = _retained_sites(read(path, format="vasp"), phase, frame, origin, sign)
        assert {key: to_source[i] for key, i in exported.items()} == sites

        # The cut at .84 loses O1 above C in bulk copy 2. At 7.88
        # it loses both lower ligands below C in copy 1. Reversal swaps faces.
        missing = {0: [("O1", 2, 0)], 2: [], 4: [("O2", 1, 3), ("O3", 1, 3)]}[phase]
        expected = set()
        for ligand, c, o in missing:
            faces = ("top", "bottom") if sign*(c-o) > 0 else ("bottom", "top")
            expected.add((ligand, sites["C", c], sites[ligand, o], *faces))
        assert len(broken) == len(expected)
        assert all(b.edge == group.edges[IDS.index(b.edge.target)-1] for b in broken)
        assert {(b.edge.target, b.source_index, b.target_index, b.source_face, b.target_face)
                for b in broken} == expected


@pytest.mark.parametrize("sign", [1, -1])
def test_nonreduced_primitive_reference_on_same_slab(sign):
    # Standardization normally undoes the shear. Leave it in place here
    # so that the membership check itself must use all three components.
    material, group, _, _ = _transported_source(False)
    motif = material.primitive_atoms()
    motif.set_cell(SHEAR @ CELL)
    motif.positions += SHIFTS @ CELL
    edges = []
    for j, edge in enumerate(group.edges, start=1):
        t = (edge.shift + SHIFTS[0] - SHIFTS[j]) @ INVERSE
        edges.append(ImageEdge(edge.source, edge.target, tuple(t)))
    transformed = validate_group(group.sites, edges)
    for surface in calm.generate_surfaces(material, miller=(0, 0, sign), layers=2, vacuum=5):
        transforms = surface.transforms
        transforms["miller_primitive"] = SHEAR @ [0, 0, sign]
        view = SimpleNamespace(material=SimpleNamespace(primitive_atoms=motif.copy),
                               transforms=transforms, layers=2, vacuum_per_side=5,
                               to_ase=surface.to_ase)
        original = severed_edges(surface, primitive_site_ids=IDS, groups=[group])
        rebased = severed_edges(view, primitive_site_ids=IDS, groups=[transformed])
        assert [(b.edge, b.source_index, b.target_index, b.source_face, b.target_face)
                for b in rebased] == [
            (edges[IDS.index(b.edge.target)-1], b.source_index, b.target_index,
             b.source_face, b.target_face) for b in original
        ]


# The rows (2,1), (-1,1) generate exactly x+y = 0 mod 3.
TILE = np.array([[2, 1, 0], [-1, 1, 0], [0, 0, 1]])
COSETS = np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0]])


def _expand(atoms):
    result = atoms.repeat((3, 1, 1))
    result.set_cell(TILE @ atoms.cell.array)
    result.wrap(pbc=(True, True, False))
    return result


@pytest.mark.parametrize("phase, count", [(0, 1), (2, 0), (4, 2)])
def test_skew_coset_expansion(phase, count):
    # Surface generation reduces repeated inputs to a primitive cell. Exercise
    # the membership kernel on an explicitly expanded motif and its actual slab.
    surface = calm.generate_surfaces(carbonate(), miller=(0, 0, 1), layers=1,
                                     vacuum=5).one(termination_shift=phase)
    primitive = surface.material.primitive_atoms()
    motif = _expand(primitive)
    slab = _expand(surface.to_ase())
    expanded = SimpleNamespace(material=SimpleNamespace(primitive_atoms=motif.copy),
                               layers=1, vacuum_per_side=5, transforms=surface.transforms,
                               to_ase=slab.copy)
    ids = tuple(f"{label}.{i}" for i in range(3) for label in IDS)
    groups = []
    for i, rep in enumerate(COSETS):
        edges = []
        for j, t in enumerate(((0, 0, 0), (0, 0, -1), (-1, -1, -1)), start=1):
            coset = sum((rep + t)[:2]) % 3
            src, dst = i*6, coset*6 + j
            # The coset selects the endpoint. Recover the extra cell image
            # required by wrapping and verify the complete signed vector.
            delta = BONDS[j-1] + motif.positions[src] - motif.positions[dst]
            shift = np.rint(delta @ np.linalg.inv(motif.cell.array)).astype(int)
            close(shift @ motif.cell.array, delta)
            edges.append(ImageEdge(ids[src], ids[dst], tuple(shift)))
        groups.append(validate_group([ids[i*6], *(e.target for e in edges)], edges))
    broken = severed_edges(expanded, primitive_site_ids=ids, groups=groups)
    area = np.linalg.norm(np.cross(*slab.cell.array[:2]))
    close(area, 93)
    assert len(broken) == 3*count
    close(len(broken)/area, count/31)
    for b in broken:
        assert b.edge == groups[b.source_index // 6].edges[b.target_index % 6 - 1]
    # O3 is across both primitive lateral seams. Its copy advances
    # by -2 = +1 mod 3, unlike O1 and O2.
    expected = set()
    for i in range(3):
        if phase == 0:
            expected.add((6*i, 6*i+1, "top", "bottom"))
        if phase == 4:
            expected.add((6*i, 6*i+2, "bottom", "top"))
            expected.add((6*i, 6*((i+1) % 3)+3, "bottom", "top"))
    assert {(b.source_index, b.target_index, b.source_face, b.target_face) for b in broken} == expected


def test_primitive_images_preserve_directed_displacements_and_integer_range():
    from calm.structure.input_properties import primitive_images

    source = carbonate()
    source.positions += SHIFTS @ CELL + [1.37, -.30, 2.13]
    source.set_cell(SHEAR @ CELL)
    material = calm.Material.from_ase(source)
    primitive = material.primitive_atoms()
    rotation = np.array(material.standardization["rigid_rotation_standardized_cart"])
    mapping = primitive_images(source, primitive, material.standardization)
    assert mapping.primitive_indices == tuple(range(6))
    close(np.array(mapping.basis) @ primitive.cell.array, source.cell.array @ rotation.T)
    for j, bond in enumerate(BONDS, start=1):
        t = tuple(map(int, (SHIFTS[0] - SHIFTS[j]) @ INVERSE))
        image = mapping.relative_image(0, j, t)
        close(primitive.positions[j] + image @ primitive.cell.array - primitive.positions[0],
              rotation @ bond)
        assert mapping.relative_image(j, 0, tuple(-x for x in t)) == tuple(-x for x in image)
    # No finite-width intermediate may truncate a transported integer label.
    large = 2**70
    assert mapping.relative_image(0, 0, (large, 0, 0)) == tuple(large*x for x in mapping.basis[0])
    with pytest.raises(TypeError):
        mapping.images[0][0] = 0
