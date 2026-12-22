"""The finite search square and its boundary are part of the scientific contract."""

import numpy as np
import pytest

from calm.exceptions import BoundedGaugeSearchError
from calm.slab.oriented._primitive import minimize_shear
from engineering.qualification.surface_gauges import minimum, skew_cells

U, V, W = np.eye(3, dtype=int)


def test_stacking_default_square_against_exact_enumeration():
    rejected = 0
    for rows in skew_cells():
        pair, _, boundary = minimum(rows, 2)
        columns = np.array(rows).T / 100
        if boundary:
            with pytest.raises(BoundedGaugeSearchError, match="boundary"):
                minimize_shear(W, U, V, columns)
            rejected += 1
        else:
            np.testing.assert_array_equal(minimize_shear(W, U, V, columns), [*pair, 1])
    assert rejected == 91


@pytest.mark.parametrize("scale", [1e-90, 1., 1e90])
def test_stacking_wider_square_and_half_tie(scale):
    rows = ((100, 0, 0), (290, 10, 0), (-39, -1, 200))
    small, short, boundary = minimum(rows, 2)
    large, shorter, outer = minimum(rows, 18)
    assert not boundary and not outer
    assert small == (0, 0) and large == (6, -2) and shorter < short
    for radius, expected in ((2, small), (18, large)):
        result = minimize_shear(W, U, V, np.array(rows).T * (scale/100), search_radius=radius)
        np.testing.assert_array_equal(result, [*expected, 1])

    # Continuous center (1.5,-.5). Four exact ties, resolved toward (1,0).
    tie = ((2, 0, 0), (0, 2, 0), (-3, 1, 4))
    assert minimum(tie, 2, (2, 0))[0] == (1, 0)
    np.testing.assert_array_equal(minimize_shear(W, U, V, np.array(tie).T * scale), [1, 0, 1])


@pytest.mark.parametrize("factor", [2.**-300, 1., 2.**300])
def test_tilt_default_including_exact_boundary_ties(factor):
    from calm.slab.oriented._lattice import _c_tilt_reduction_matrix

    for rows in skew_cells():
        pair, _, boundary = minimum(rows, 6, dimensions=2)
        cell = np.array(rows)*factor
        if boundary:
            with pytest.raises(BoundedGaugeSearchError, match="boundary"):
                _c_tilt_reduction_matrix(cell)
        else:
            actual, transform = _c_tilt_reduction_matrix(cell)
            assert actual == pair
            np.testing.assert_array_equal(transform, [[1, 0, 0], [0, 1, 0], [*pair, 1]])


def test_tilt_near_tie_and_wider_square():
    from calm.slab.oriented._lattice import _c_tilt_reduction_matrix
    from engineering.qualification.surface_gauges import tilt_oracle

    # Decimal (1,0) and (-6,1) tie. For these binary64 values (-6,1)
    # is strictly better, so the radius-six boundary must be reported.
    cell = np.array([[1., 0, 0], [7.2, .1, 0], [-1.12, -.01, 2.]])
    assert tilt_oracle(cell, 6)[::2] == ((-6, 1), True)
    with pytest.raises(BoundedGaugeSearchError, match="boundary"):
        _c_tilt_reduction_matrix(cell)

    rows = ((100, 0, 0), (290, 10, 0), (-136, -4, 200))
    small, first, edge = minimum(rows, 6, dimensions=2)
    large, second, outer = minimum(rows, 18, dimensions=2)
    assert not edge and not outer and second < first
    assert small == (4, -1) and large == (7, -2)
    for radius, expected in ((6, small), (18, large)):
        assert _c_tilt_reduction_matrix(np.array(rows)/100, search=radius)[0] == expected


def test_tilt_translated_square_and_unsupported_center():
    from calm.slab.oriented._lattice import _c_tilt_reduction_matrix

    # Subtract 11*a and add 7*b to the original c vector.
    rows = ((100, 0, 0), (290, 10, 0), (794, 66, 200))
    pair, _, boundary = minimum(rows, 6, (11, -7), dimensions=2)
    assert pair == (15, -8) and not boundary
    assert _c_tilt_reduction_matrix(np.array(rows))[0] == pair
    with pytest.raises(BoundedGaugeSearchError, match="integer range"):
        _c_tilt_reduction_matrix(np.array([[1., 0, 0], [0, 1, 0], [-2.**63, 0, 1]]))


@pytest.mark.parametrize("direction", [-1, 1])
def test_source_metric_resolves_a_split_hidden_by_rotation(direction):
    from calm.slab.oriented._lattice import _c_tilt_reduction_matrix

    # a=(0,2,0), b=(0,0,3), c=(4,1±2^-54,0) before cycling xyz to yzx.
    # A binary64 projection loses the offset. The difference in squared
    # lengths |c-a|² - |c|² = 4 - 4*c_y still has a strict sign.
    scale = 2**54
    source = np.array([[0, 2*scale, 0], [0, 0, 3*scale], [4*scale, scale+direction, 0]], dtype=object)
    projected = np.array([[2., 0, 0], [0, 3., 0], [1., 0, 4.]])
    assert _c_tilt_reduction_matrix(projected)[0] == (0, 0)
    pair, _ = _c_tilt_reduction_matrix(projected, source_rows=source)
    assert pair == ((-1, 0) if direction > 0 else (0, 0))


def test_source_tie_does_not_bypass_tilt_boundary():
    from calm.slab.oriented._lattice import _c_tilt_reduction_matrix

    # The exact center -1/2 rounds to zero. The projected tie-break
    # chooses -1, on the edge of this one-step square.
    source = np.array([[2, 0, 0], [0, 3, 0], [1, 0, 4]], dtype=object)
    projected = source.astype(float)
    projected[2, 0] = np.nextafter(1., 2.)
    with pytest.raises(BoundedGaugeSearchError, match="boundary"):
        _c_tilt_reduction_matrix(projected, source_rows=source, search=1)
