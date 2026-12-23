"""Monoclinic P 21/a naphthalene at 2.1 GPa and 298(2) K.

F. P. A. Fabbiani, D. R. Allan, S. Parsons and C. R. Pulham,
Acta Cryst. B62 (2006) 826–842, https://doi.org/10.1107/S0108768106026814.
Reduced facts from CC0 https://qiserver.ugr.es/cod/2100606.cif r301802.
Source SHA-256 64caa6c40bd8017232c8e580d6de79ced0dbd9be2cf13e39f70793f8064bcbca.
Hydrogens are the deposited riding positions, not independently refined.
"""

from collections import Counter
from io import BytesIO

from ase.io import read
import numpy as np
import pytest

import calm

NAPHTHALENE = b"""data_naphthalene
_space_group_IT_number 14
_cell_length_a 7.6778
_cell_length_b 5.721
_cell_length_c 8.395
_cell_angle_alpha 90
_cell_angle_beta 124.55
_cell_angle_gamma 90
loop_
_space_group_symop_operation_xyz
'x,y,z'
'1/2-x,1/2+y,-z'
'-x,-y,-z'
'x-1/2,-y-1/2,z'
loop_
_atom_site_type_symbol
_atom_site_label
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
C C1 .0842 .0203 .3373 1
H H1 .1272 .0630 .4615 1
C C2 .1147 .1718 .2280 1
H H2 .1790 .3157 .2791 1
C C3 .0486 .1098 .0371 1
C C4 .0773 .2630 -.0797 1
H H4 .1412 .4077 -.0311 1
C C5 -.0121 -.1998 .2623 1
H H5 -.0310 -.3016 .3377 1
"""

# Each asymmetric half has C1 H1 C2 H2 C3 C4 H4 C5 H5, in that order.
# The second half is its inversion mate. Traverse the fused edge twice.
RINGS = ((4, 2, 0, 7, 14, 13, 4), (13, 11, 9, 16, 5, 4, 13))
HYDROGEN = ((0, 1), (2, 3), (5, 6), (7, 8))


def _groups(source):
    assert source.info["spacegroup"].no == 14
    assert Counter(source.symbols) == {"C": 20, "H": 16}
    for k, s in zip(source.arrays["spacegroup_kinds"], source.symbols, strict=True):
        assert source.info["occupancy"][str(k)] == {s: 1}
    groups = {}
    xyz = source.get_scaled_positions()
    for name, first, second in (("a", 0, 2), ("b", 1, 3)):
        indices = [4*i+r for r in (first, second) for i in range(9)]
        # Integer lifts from the deposited asymmetric positions, their
        # inversion and the screw (-x+1/2, y+1/2, -z).
        if name == "a":
            images = np.array([[0, 0, 0]]*5 + [[0, 0, -1]]*2 + [[-1, -1, 0]]*2)
            images = np.vstack([images, -1-images])
        else:
            images = np.zeros((18, 3), dtype=int)
            images[[0, 1, 2, 3, 4, 7, 8, 14, 15], 2] = -1
        lifted = xyz[indices] + images
        np.testing.assert_allclose(lifted[:9] + lifted[9:],
                                   np.tile([0, 0, 0] if name == "a" else [1, 1, 0], (9, 1)),
                                   atol=1e-10, rtol=0)
        bonds = []
        for ring in RINGS:
            for i, j in zip(ring[:-1], ring[1:], strict=True):
                bonds.append((i, j))
        bonds.extend((i+k, j+k) for k in (0, 9) for i, j in HYDROGEN)
        # Deposited C-C range 1.364 to 1.425 Å and riding C-H 0.93 Å.
        # Allow coordinate rounding and uncertainty on the shortest C-C.
        vectors = np.diff(lifted[np.array(bonds)], axis=1)[:, 0] @ source.cell.array
        lengths = np.linalg.norm(vectors, axis=1)
        assert np.all((lengths[:12] > 1.34) & (lengths[:12] < 1.45))
        np.testing.assert_allclose(lengths[12:], .93, rtol=0, atol=.002)
        groups[name] = [(indices[i], indices[j], tuple(images[j]-images[i])) for i, j in bonds]
    return groups


def test_fused_rings_on_010():
    source = read(BytesIO(NAPHTHALENE), format="cif", fractional_occupancies=True)
    groups = _groups(source)
    material = calm.Material.from_ase(source)
    cuts = calm.generate_surfaces(material, miller=(0, 1, 0), layers=1, vacuum=5)
    # Clip the original b fractions. At .5 only molecule b straddles
    # the cut. At .95835 molecule a loses a C-H bond as well.
    for phase, name, indices in [
        (.5, "b", [(17, 19), (1, 29), (31, 3)]),
        (.95835, "a", [(16, 18), (0, 28), (2, 10), (2, 6)]),
    ]:
        z = ((source.get_scaled_positions()[:, 1]-phase) % 1)*5.721
        expected_z = z - z.min() + 5
        automatic = [s for s in cuts if np.allclose(
            s.to_ase().positions[:, 2], expected_z, atol=2e-8, rtol=0
        )]
        if phase == .5:
            assert not automatic
            normal, offset = _in_conventional_frame(material, phase, sign=1)
            surface = calm.generate_surfaces(
                material, miller=normal, layers=1, vacuum=5, cut_phase=offset
            ).one()
        else:
            surface, = automatic
        slab = surface.to_ase()
        np.testing.assert_array_equal(slab.numbers, source.numbers)
        np.testing.assert_allclose(slab.positions[:, 2], z - z.min() + 5, atol=2e-8, rtol=0)
        np.testing.assert_allclose([slab.cell[2, 2] - slab.positions[:, 2].max(), surface.thickness],
                                   [5, np.ptp(z)], atol=2e-8, rtol=0)
        report = surface.diagnose_molecular_cut(source=source, groups=groups)
        assert report["counts"] == {"top": len(indices), "bottom": len(indices)}
        rows = report["breaks"]
        assert {(r["bottom_index"], r["top_index"]) for r in rows} == set(indices)
        assert {d["group"] for r in rows for d in r["declarations"]} == {name}
        shared, = [r for r in rows if len(r["declarations"]) == 2]
        assert (shared["bottom_index"], shared["top_index"]) == indices[0]
        assert {d["bond_index"] for d in shared["declarations"]} == {5, 11}


def _in_conventional_frame(material, submitted_phase, *, sign):
    record = material.standardization
    transform = np.asarray(record["transformation_matrix_input_from_standardized"])
    normal = np.linalg.solve(transform.T, [0, sign, 0])
    np.testing.assert_allclose(normal, np.rint(normal), rtol=0, atol=1e-12)
    normal = tuple(map(int, np.rint(normal)))
    offset = float((sign * submitted_phase + normal @ np.asarray(record["origin_shift_standardized_frac"])) % 1)
    return normal, offset


@pytest.mark.parametrize("phase", [.5, .95835])
def test_explicit_molecular_cut_survives_standardization_and_normal_reversal(phase):
    initial = read(BytesIO(NAPHTHALENE), format="cif", fractional_occupancies=True)
    initial_z = initial.get_scaled_positions()[:, 1]
    cuts = {}
    for sign in (1, -1):
        for translation in (0., -.2, .27):
            source = initial.copy()
            source.translate(translation * source.cell[1])
            material = calm.Material.from_ase(source)
            miller, cut_phase = _in_conventional_frame(material, phase + translation, sign=sign)
            surface = calm.generate_surfaces(
                material, miller=miller, layers=1, vacuum=5, cut_phase=cut_phase
            ).one()
            z = (sign * (initial_z - phase) % 1) * 5.721
            np.testing.assert_array_equal(surface.to_ase().numbers, initial.numbers)
            np.testing.assert_allclose(surface.to_ase().positions[:, 2], z-z.min()+5, atol=2e-8, rtol=0)
            expected = cuts.setdefault(sign, surface)
            assert surface.termination_pair_identity == expected.termination_pair_identity
        report = cuts[sign].diagnose_molecular_cut(source=initial, groups=_groups(initial))
        count = 3 if phase == .5 else 4
        assert report["counts"] == {"top": count, "bottom": count}
    assert cuts[1].termination_top == cuts[-1].termination_bottom
    assert cuts[1].termination_bottom == cuts[-1].termination_top
