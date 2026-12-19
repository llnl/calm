"""Orthorhombic α-S8 at 298 K, S. J. Rettig and J. Trotter, Acta Cryst.
C43 (1987) 2260–2262. https://doi.org/10.1107/S0108270187088152.

CC0 https://qiserver.ugr.es/cod/9011362.cif r293656, via AMCSD.
Source SHA-256 dabb5898250d83986f8f138d78f4a534c5469244f7f71b76433cec5093ed25e1.
No partial occupancies listed. Four general sites, Fddd origin choice 2,
give 128 S atoms as required by Z = 16.
"""

from ase.spacegroup import crystal
import numpy as np
import pytest

import calm

CELL = [10.4646, 12.866, 24.486]
HALF = np.array([
    [.85584, -.04733, -.04854], [.70733, -.02023, .00409],
    [.78415, .03022, .07623], [.78596, -.09232, .12947],
])


def _rings():
    # S1→S2→S3→S4 then the twofold mate in reverse. Generate the
    # other three rings modulo the F translations and that twofold.
    ring = np.vstack([HALF, HALF[::-1]*[-1, -1, 1] + [1.75, -.25, 0]])
    return np.array([ring, ring*[1, -1, 1] + [.25, 0, .25],
                     ring*[-1, 1, -1] + [.25, 0, .25], -ring])


def _groups(source, rings):
    assert len(source) == 128 and np.all(source.numbers == 16)
    fractions = source.get_scaled_positions()
    used = set()
    groups = {}
    for name, ring in zip("abcd", rings, strict=True):
        delta = ring[:, None] - fractions
        match = np.linalg.norm(delta - np.rint(delta), axis=2) < 1e-10
        assert np.all(match.sum(axis=1) == 1)
        indices = match.argmax(axis=1)
        assert len(set(indices)) == 8
        used.update(indices)
        images = np.rint(ring - fractions[indices]).astype(int)
        bonds = []
        for i in range(8):
            j = (i+1) % 8
            a, b = indices[i], indices[j]
            shift = images[j]-images[i]
            vector = source.positions[b] + shift @ source.cell.array - source.positions[a]
            np.testing.assert_allclose(vector, (ring[j]-ring[i])*CELL, rtol=0, atol=1e-10)
            assert 2.03 < np.linalg.norm(vector) < 2.06
            bonds.append((a, b, tuple(shift)))
        np.testing.assert_array_equal(np.sum([t for _, _, t in bonds], axis=0), [0, 0, 0])
        groups[name] = bonds
    assert len(used) == 32
    return groups


def test_each_eight_site_cycle_across_001():
    source = crystal("S4", basis=HALF, spacegroup=70, setting=2, cellpar=CELL+[90]*3)
    rings = _rings()
    groups = _groups(source, rings)
    surfaces = calm.generate_surfaces(source, miller=(0, 0, 1), layers=1, vacuum=5)
    # Standardization places the Fddd origin at a different inversion
    # center. Match sites by the four F cosets, independently of bond shifts.
    primitive = surfaces[0].material.primitive_atoms()
    delta = rings[:, :, None] + [.625, .125, .125] - primitive.positions/CELL
    twice = np.rint(2*delta)
    match = (np.linalg.norm(delta - twice/2, axis=3) < 1e-10) & (twice.sum(axis=3) % 2 == 0)
    assert np.all(match.sum(axis=2) == 1)
    indices = match.argmax(axis=2)
    assert len(np.unique(indices)) == len(primitive) == 32

    # F centering makes the normal repeat c/2. Two rings straddle
    # the cut at .473685, one at .437615, both in units of c.
    for shift, phase, losses in [(0, .437615, 2), (1, .473685, 4), (2, .026315, 4), (3, .062385, 2)]:
        surface = surfaces.one(termination_shift=shift)
        slab = surface.to_ase()
        z = ((rings[:, :, 2]-phase) % .5)*CELL[2]
        np.testing.assert_allclose(slab.positions[indices, 2], z-z.min()+5, atol=2e-8, rtol=0)
        np.testing.assert_allclose([surface.area, surface.thickness, surface.vacuum],
                                   [CELL[0]*CELL[1]/2, np.ptp(z), 10], atol=2e-8, rtol=0)
        expected = set()
        for name, heights, sites in zip("abcd", rings[:, :, 2], indices, strict=True):
            for i in range(8):
                j = (i+1) % 8
                for repeat in range(-2, 3):
                    a, b = heights[[i, j]] + repeat*.5
                    if phase <= a < phase+.5 and not phase <= b < phase+.5:
                        top, bottom = (sites[i], sites[j]) if b >= phase+.5 else (sites[j], sites[i])
                        expected.add((name, i, top, bottom))
        assert len(expected) == losses
        report = surface.diagnose_molecular_cut(source=source, groups=groups)
        assert report["counts"] == {"top": losses, "bottom": losses}
        assert {(d["group"], d["bond_index"], row["top_index"], row["bottom_index"])
                for row in report["breaks"] for d in row["declarations"]} == expected

    # Group a is intact at shift 0. A single lateral image error must
    # invalidate it even though that shift cannot affect the cut height.
    surface = surfaces.one(termination_shift=0)
    single = {"a": groups["a"]}
    assert surface.diagnose_molecular_cut(source=source, groups=single)["declared_bonds_intact"]
    i, j, (x, y, z) = single["a"][0]
    single["a"][0] = (i, j, (x+1, y, z))
    with pytest.raises(ValueError, match="nonzero winding"):
        surface.diagnose_molecular_cut(source=source, groups=single)
