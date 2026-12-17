"""Urea at 293 K, H. Guth, G. Heger, S. Klein, W. Treutmann and C. Scheringer.

Z. Kristallogr. 153 (1980), 237–254. Reduced factual input from CC0
https://qiserver.ugr.es/cod/1008785.cif r301771, SHA-256 of the source
d613e099a6c9f6e5be9637a4b842e595a230c8d67926519e90ad326a7889d4b8.
"""

from collections import Counter
from io import BytesIO

import numpy as np
from ase.io import read

import calm

UREA = b"""data_urea
_space_group_IT_number 113
_cell_length_a 5.645
_cell_length_b 5.645
_cell_length_c 4.704
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
C1 C 0 .5 .3328 1
O1 O 0 .5 .5976 1
N1 N .1418 .6418 .1830 1
H1 H .2527 .7527 .2839 1
H2 H .1389 .6389 -.0306 1
"""

COVALENT = ((0, 1), (0, 2), (0, 3), (2, 4), (3, 5), (2, 6), (3, 7))


# Explicit fractional lifts. The second molecule follows by rotoinversion, taking
# (x, y, z) to (y, -x, -z) and adding one c period.
def _molecules():
    first = np.array([
        [0., .5, .3328], [0., .5, .5976],
        [.1418, .6418, .183], [-.1418, .3582, .183],
        [.2527, .7527, .2839], [-.2527, .2473, .2839],
        [.1389, .6389, -.0306], [-.1389, .3611, -.0306],
    ])
    second = first[:, [1, 0, 2]] * [1, -1, -1] + [0, 0, 1]
    return first, second


def _declared_bonds(source):
    assert source.info["spacegroup"].no == 113
    assert Counter(source.symbols) == {"C": 2, "O": 2, "N": 4, "H": 8}
    for k, s in zip(source.arrays["spacegroup_kinds"], source.symbols, strict=True):
        assert source.info["occupancy"][str(k)] == {s: 1}
    fractions = source.get_scaled_positions()
    groups = {}
    used = set()
    for name, molecule in zip(("a", "b"), _molecules(), strict=True):
        indices = []
        images = np.floor(molecule).astype(int)
        for symbol, point in zip("CONNHHHH", molecule - images, strict=True):
            delta = fractions - point
            i, = np.flatnonzero(np.linalg.norm(delta, axis=1) < 1e-10)
            assert source[i].symbol == symbol and i not in used
            indices.append(i)
            used.add(i)
        # Seven covalent bonds, excluding all intermolecular N-H...O contacts.
        groups[name] = [(indices[i], indices[j], tuple(images[j] - images[i]))
                        for i, j in COVALENT]
        for (i, j), (a, b, t) in zip(COVALENT, groups[name], strict=True):
            actual = source.positions[b] + t @ source.cell.array - source.positions[a]
            expected = (molecule[j] - molecule[i]) * [5.645, 5.645, 4.704]
            np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-10)
    assert len(used) == 16
    return groups


def test_urea_declared_covalent_bonds_on_001():
    source = read(BytesIO(UREA), format="cif", fractional_occupancies=True)
    groups = _declared_bonds(source)
    cuts = calm.generate_surfaces(source, miller=(0, 0, 1), layers=1, vacuum=5)
    # Midpoints of the gaps between registered planes in units of c.
    # At .5 the two carbonyls point out of opposite faces. The two
    # molecular intervals [-.0306,.5976] and [.4024,1.0306] cover a
    # whole repeat, so no (001) phase can preserve both molecules.
    phases = [.23345, .3676, .5, .6324, .76655, .8932, .1068]
    fractions = source.get_scaled_positions()
    assert len(cuts) == len(phases)
    for shift, phase in enumerate(phases):
        surface = cuts.one(termination_shift=shift)
        slab = surface.to_ase()
        np.testing.assert_array_equal(slab.numbers, source.numbers)
        z = ((fractions[:, 2] - phase) % 1)*4.704
        np.testing.assert_allclose(slab.positions[:, 2], z - z.min() + 5, atol=2e-8, rtol=0)
        np.testing.assert_allclose([surface.thickness, surface.area, surface.vacuum],
                                   [np.ptp(z), 5.645**2, 10], atol=2e-8, rtol=0)
        expected = set()
        for name, molecule in zip(("a", "b"), _molecules(), strict=True):
            for bond, (i, j, _) in enumerate(groups[name]):
                # Clip known Cartesian copies, with no normal minimum image.
                start, end = COVALENT[bond]
                for repeat in range(-1, 3):
                    a, b = molecule[[start, end], 2] + repeat
                    if phase <= a < phase+1 and not phase <= b < phase+1:
                        top, bottom = (i, j) if b >= phase+1 else (j, i)
                        expected.add((name, bond, top, bottom))
        assert len(expected) == (4, 1, 2, 1, 4, 2, 2)[shift]
        report = surface.diagnose_molecular_cut(source=source, groups=groups)
        assert report["counts"] == {"top": len(expected), "bottom": len(expected)}
        assert {(d["group"], d["bond_index"], row["top_index"], row["bottom_index"])
                for row in report["breaks"] for d in row["declarations"]} == expected
