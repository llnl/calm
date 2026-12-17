"""Low quartz, R. Brill, C. Hermann and C. Peters, Naturwissenschaften
27 (1939), 676–677. https://doi.org/10.1007/BF01494994.

CC0 https://qiserver.ugr.es/cod/1011172.cif r130149, SHA-256
ce1ec61849e2bc9b9a04ddb016e64cb975b48d1d463bcddc80c5080e5c7b5979.
The deposited file specifies neither temperature nor pressure.
"""

from collections import Counter
from io import BytesIO

import numpy as np
import pytest
from ase.io import read

import calm

QUARTZ = b"""data_low_quartz
_space_group_IT_number 152
_cell_length_a 4.913
_cell_length_b 4.913
_cell_length_c 5.405
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 120
loop_
_space_group_symop_operation_xyz
'x,y,z'
'-y,x-y,1/3+z'
'y-x,-x,2/3+z'
'y,x,-z'
'-x,y-x,1/3-z'
'x-y,-y,2/3-z'
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
Si1 Si .465 0 .3333 1
O1 O .415 .272 .213 1
"""

ZERO, WEST, SOUTH, UP = (0, 0, 0), (-1, 0, 0), (0, -1, 0), (0, 0, 1)
BRIDGES = [
    (0, 3, ZERO), (0, 4, ZERO), (0, 7, SOUTH), (0, 8, SOUTH),
    (1, 4, WEST), (1, 5, WEST), (1, 6, ZERO), (1, 8, ZERO),
    (2, 3, UP), (2, 5, ZERO), (2, 6, ZERO), (2, 7, UP),
]


def test_connected_quartz_is_not_a_finite_molecule():
    source = read(BytesIO(QUARTZ), format="cif", fractional_occupancies=True)
    assert source.info["spacegroup"].no == 152
    for k, s in zip(source.arrays["spacegroup_kinds"], source.symbols, strict=True):
        assert source.info["occupancy"][str(k)] == {s: 1}
    assert list(source.symbols) == ["Si"]*3 + ["O"]*6
    # Preserve .3333 exactly as deposited. Its offset from the special
    # position 1/3 exceeds the standardization tolerance. The witness
    # depends on translations and connectivity, not inferred symmetry.
    z = .3333
    expected = [[.465, 0, z], [0, .465, z+1/3], [.535, .535, z+2/3],
                [.415, .272, .213], [.728, .143, .213+1/3], [.857, .585, .213+2/3],
                [.272, .415, .787], [.585, .857, 1/3-.213], [.143, .728, 2/3-.213]]
    np.testing.assert_allclose(source.get_scaled_positions(), expected, rtol=0, atol=1e-10)
    assert Counter(i for i, _, _ in BRIDGES) == {0: 4, 1: 4, 2: 4}
    assert Counter(j for _, j, _ in BRIDGES) == {j: 2 for j in range(3, 9)}
    vectors = {}
    for i, j, shift in BRIDGES:
        vectors[i, j] = source.positions[j] + shift @ source.cell.array - source.positions[i]
        assert 1.60 < np.linalg.norm(vectors[i, j]) < 1.62

    # Si0→O4→Si1→O8→Si0 returns to the same label one a+b away.
    winding = vectors[0, 4] - vectors[1, 4] + vectors[1, 8] - vectors[0, 8]
    np.testing.assert_allclose(winding, source.cell[0]+source.cell[1], rtol=0, atol=1e-10)
    assert np.linalg.norm(winding) == pytest.approx(4.913, abs=1e-10, rel=0)
    surface = calm.generate_surfaces(source, miller=(0, 0, 1), layers=1,
                                     vacuum=5).one(termination_shift=0)
    with pytest.raises(ValueError, match="quartz.*nonzero winding.*periodic network"):
        surface.diagnose_molecular_cut(source=source, groups={"quartz": BRIDGES})
