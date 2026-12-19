"""Shared slab inputs. Each builder returns fresh mutable ASE state."""

from io import BytesIO
from math import sqrt

import numpy as np
from ase import Atom, Atoms
from ase.io import read, write

# Synthetic P1 carbonate with a 1.28 Å C–O bond crossing a cell boundary.
CELL = np.array([[5., 0., 0.], [-1.17, 6.2, 0.], [0., 0., 8.]])
UP = np.array([0., 0., 1.28])
OFFSET = np.array([.6, .8, 0]) * sqrt(3) * .64
BONDS = np.array([UP, OFFSET - UP / 2, -OFFSET - UP / 2])
IDS = ("C", "O1", "O2", "O3", "Li1", "Li2")
SHIFTS = np.array([(1, -1, 2), (-2, 1, 0), (0, 1, -2), (-1, 0, 1), (0, 0, 0), (0, 0, 0)])
SHEAR = np.array([[1, 1, 1], [0, 1, -1], [0, 0, 1]])
INVERSE = np.array([[1, -1, -2], [0, 1, 1], [0, 0, 1]])

for _array in (CELL, UP, OFFSET, BONDS, SHIFTS, SHEAR, INVERSE):
    _array.setflags(write=False)


def carbonate(x: float = .031) -> Atoms:
    c = np.array([x, .044, .025]) @ CELL
    return Atoms("CO3Li2", cell=CELL, pbc=True,
                 positions=[c, *(c + BONDS), [2.3, 2.1, 3.16], [2.8, 4.5, 5.9]])


def raw_carbonate(model: str) -> Atoms:
    atoms = carbonate()
    if model == "split":
        atoms.append(Atom("O", atoms.positions[1] + [.2, 0., 0.]))
    atoms.new_array("spacegroup_kinds", np.arange(len(atoms)))
    rows = {str(i): {symbol: 1.} for i, symbol in enumerate(atoms.symbols)}
    if model != "ordered":
        rows["1"] = {"O": .75}
    if model == "mixed":
        rows["1"]["F"] = .25
    if model == "split":
        rows["6"] = {"O": .25}
    atoms.info["occupancy"] = rows
    stream = BytesIO()
    write(stream, atoms, format="cif")
    return read(BytesIO(stream.getvalue()), format="cif", fractional_occupancies=True)


# J. Zemann, Acta Crystallographica 10 (1957) 664–666.
# Reduced factual input from COD 2310703, revision 303130 (CC0).
# https://www.crystallography.net/cod/2310703.html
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


def triclinic_input():
    from scipy.spatial.transform import Rotation

    cell = np.array([[3.7, 0., 0.], [1.3, 4.2, 0.], [-.73, 1.1, 5.9]])
    rotation = Rotation.from_rotvec([.37, -.26, .31]).as_matrix()
    atoms = Atoms("LiOFC", pbc=True, cell=cell @ rotation.T, scaled_positions=[
        [.033, .17, .19], [.48, .45, .39], [.72, .91, .84], [.32, .73, .63],
    ])
    signs = np.diag([-1, 1, -1])
    return atoms, signs @ cell @ signs, (1, 1, 2), [[1, -1, 0], [1, 1, -1], [1, 0, 0]]
