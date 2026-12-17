"""A finite primitive cut need not have a short periodic decorated repeat."""

from io import BytesIO
from math import cos, radians, sin

import numpy as np
import pytest
from ase import Atoms
from ase.io import read
from scipy.spatial.transform import Rotation

import calm
from calm.bulk.bulk import Bulk
from calm.slab.oriented.model import build_oriented_slab
from calm.slab.oriented.termination_identity import StackingOrderExhausted, stacking_translation_order
from tests.slab.test_carbonate_images import CELL, carbonate
from tests.slab.test_zemann_carbonate import ZEMANN


def triclinic():
    cell = np.array([[3.7, 0., 0.], [1.3, 4.2, 0.], [-.73, 1.1, 5.9]])
    rotation = Rotation.from_rotvec([.37, -.26, .31]).as_matrix()
    atoms = Atoms("LiOFC", pbc=True, cell=cell @ rotation.T, scaled_positions=[
        [.033, .17, .19], [.48, .45, .39], [.72, .91, .84], [.32, .73, .63],
    ])
    signs = np.diag([-1, 1, -1])
    return atoms, signs @ cell @ signs, (1, 1, 2), [[1, -1, 0], [1, 1, -1], [1, 0, 0]], 15


def monoclinic():
    beta = radians(114.5)
    primitive = [[4.195, -2.5, 0], [4.195, 2.5, 0], [6.21*cos(beta), 0, 6.21*sin(beta)]]
    return (read(BytesIO(ZEMANN), format="cif"), primitive, (1, 0, 0),
            [[1, -1, 0], [0, 0, -1], [0, 1, 0]], 50)


def synthetic():
    return carbonate(), CELL, (1, 0, 0), [[0, -1, 0], [0, 0, -1], [1, 0, 0]], 34


@pytest.mark.parametrize("case", [triclinic, monoclinic, synthetic])
def test_valid_oriented_block_but_unresolved_termination_order(case):
    atoms, primitive, hkl, basis, best = case()
    # Independent unimodular completion. Project the stacking vector onto
    # the plane by least squares and enumerate the *entire* order bound.
    assert round(np.linalg.det(basis)) == 1
    vectors = np.array(basis) @ primitive
    area = np.linalg.norm(np.cross(*vectors[:2]))
    translation = np.linalg.lstsq(vectors[:2].T, vectors[2], rcond=None)[0]
    multiples = np.arange(1, 97)[:, None] * translation
    errors = np.max(abs(multiples - np.rint(multiples)), axis=1)
    assert errors.argmin() + 1 == best
    assert errors.min() > 1e-3
    block = build_oriented_slab(Bulk(atoms), hkl=hkl, layers=2).block
    assert len(block) == 2 * {"triclinic": 4, "monoclinic": 12, "synthetic": 6}[case.__name__]
    assert np.linalg.norm(np.cross(*block.cell.array[:2])) == pytest.approx(area, abs=1e-9)
    assert block.cell[2, 2] == pytest.approx(2*np.linalg.det(primitive)/area, abs=1e-9)
    assert np.isfinite(block.positions).all()
    with pytest.raises(StackingOrderExhausted, match="Termination classification exhausted") as error:
        calm.generate_surfaces(atoms, miller=hkl, layers=2, vacuum=7)
    message = str(error.value)
    assert str(hkl) in message and "max_order=96" in message and "1.000e-08" in message
    assert f"order {best}" in message and f"{errors.min():.6g}" in message
    assert "geometry" in message


def test_finite_order_at_bound_and_malformed_input_are_distinct():
    assert stacking_translation_order((1/96, 5/96)) == 96
    with pytest.raises(ValueError, match="finite length-2") as error:
        stacking_translation_order((np.nan, 0.))
    assert not isinstance(error.value, StackingOrderExhausted)
    assert "exhausted" not in str(error.value)
