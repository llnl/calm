import numpy as np
import pytest
from ase.build import bulk

import calm

from calm.slab.oriented import _primitive as pm


def test_primitive_miller_conventional_identity():
    # For identical primitive and conventional bases, primitive miller == conv miller
    A_conv = np.eye(3) * 4.05
    A_prim = A_conv.copy()
    h_conv = (1, 1, 1)
    m = pm.primitive_miller_from_conventional(A_conv, A_prim, h_conv)
    assert np.array_equal(m, np.array([1, 1, 1], dtype=int))


@pytest.mark.parametrize("h,sign", [
    (np.array([2**63, 0, 0], dtype=np.uint64), 1),
    ((np.uint64(2**64 - 1), 0, 0), 1),
    ((np.int64(-2**63), 0, 0), -1),
    ((-2**75, 0, 0), -1),
])
def test_reduce_large_common_factor_before_narrowing(h, sign):
    expected = (sign, 0, 0)
    np.testing.assert_array_equal(
        pm.primitive_miller_from_conventional(np.eye(3), np.eye(3), h), expected,
    )
    slab = calm.generate_surfaces(
        bulk("Cu", "fcc", a=4), miller=tuple(h), layers=1, vacuum=5,
    )[0]
    assert slab.miller == expected
    np.testing.assert_allclose(np.asarray(slab.transforms["R_conv_to_slab"]) @ expected,
                               [0, 0, 1], atol=1e-12, rtol=0)


@pytest.mark.parametrize("v", [np.uint64(2**63), np.uint64(2**64 - 1), -2**63, 2**75])
def test_reject_unrepresentable_reduced_indices(v):
    h = (v, 1, 0)
    with pytest.raises(ValueError, match="signed integer range"):
        pm.primitive_miller_from_conventional(np.eye(3), np.eye(3), h)
    with pytest.raises(ValueError, match="signed integer range"):
        calm.generate_surfaces(bulk("Cu", "fcc", a=4), miller=h, layers=1, vacuum=5)


def test_range_check_after_exact_primitive_transport():
    # A primitive cell half as long in x doubles the relative y component.
    with pytest.raises(ValueError, match="signed integer range"):
        pm.primitive_miller_from_conventional(np.diag([2, 1, 1]), np.eye(3), (1, 2**62, 0))


def test_range_precedes_thickness_estimate():
    with pytest.raises(ValueError, match="signed integer range"):
        calm.generate_surfaces(
            bulk("Cu", "fcc", a=4), miller=(2**1100, 1, 0), thickness=2,
        )


def test_reject_overflow_of_integer_basis_product():
    from calm.slab.oriented._lattice import surface_basis_S_from_hkl

    # First Bezout pair (-2, 1) multiplies the third index in the kernel.
    with pytest.raises(ValueError, match="signed integer range"):
        surface_basis_S_from_hkl((2, 5, 2**62 + 1))
