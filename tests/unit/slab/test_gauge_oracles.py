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
