"""The occupied interval must survive replacement of the boundary vector."""

import numpy as np
import pytest
from ase import Atoms

import calm
from calm.slab.oriented.builder import _add_vacuum_along_cartesian_z


def pair():
    return Atoms("CO", positions=[[.2, .3, 4.4], [.3, .7, 5.6]], cell=[5, 5, 10], pbc=True)


@pytest.mark.parametrize("center", [True, False])
@pytest.mark.parametrize("padding", [1.9, 1e-6])
def test_reembedding_keeps_both_atoms_in_one_interval(center, padding):
    source = pair()
    result, record = _add_vacuum_along_cartesian_z(source, padding, center=center)
    z = result.positions[:, 2]
    if center:
        # Centered public cells retain ASE's near-seam image convention.
        z = z % result.cell[2, 2]
    assert z[1] - z[0] == pytest.approx(1.2, abs=1e-12)
    np.testing.assert_allclose(z, [padding, padding+1.2], atol=1e-12, rtol=0)
    assert result.cell[2, 2] - z[1] == pytest.approx(padding, abs=1e-12)
    assert record["translation_applied_z"] == pytest.approx(padding-4.4)
    assert record["center"] is center
    assert record["slab_thickness_z"] == pytest.approx(np.ptp(z))
    assert record["Lz_new"] == pytest.approx(1.2+2*padding)
    assert record["vacuum_per_side"] == padding
    np.testing.assert_array_equal(source.positions[:, 2], [4.4, 5.6])


def test_fixed_origin_cannot_split_the_selected_interval():
    with pytest.raises(ValueError, match="uncentered"):
        _add_vacuum_along_cartesian_z(pair(), 1.9, center=False, unwrap_first=False)
    result, record = _add_vacuum_along_cartesian_z(pair(), 5, center=False, unwrap_first=False)
    assert record["translation_applied_z"] == 0
    np.testing.assert_allclose(result.positions, pair().positions, atol=1e-12, rtol=0)


@pytest.mark.parametrize("padding", [1.9, 1e-6])
def test_public_padding_agrees_with_both_faces(padding):
    surface = calm.generate_surfaces(pair(), miller=(0, 0, 1), layers=1, vacuum=padding)[0]
    slab = surface.to_ase()
    assert surface.wrapped_atom_span == pytest.approx(np.ptp(slab.positions[:, 2]), abs=1e-10)
    z = slab.positions[:, 2] % slab.cell[2, 2]
    assert surface.thickness == pytest.approx(np.ptp(z), abs=1e-10)
    assert surface.vacuum == pytest.approx(2*padding, abs=1e-10)
    assert surface.vacuum_per_side == pytest.approx(padding, abs=1e-10)
    np.testing.assert_allclose([z.min(), slab.cell[2, 2]-z.max()], padding, rtol=0, atol=1e-10)


def test_fixed_interval_crossing_old_period_uses_cartesian_span():
    source = pair()
    source.translate([0, 0, 5])
    result, record = _add_vacuum_along_cartesian_z(source, 5, center=False, unwrap_first=False)
    np.testing.assert_allclose(result.positions[:, 2], [9.4, 10.6], rtol=0, atol=1e-12)
    assert record["slab_thickness_z"] == pytest.approx(1.2)
    assert result.cell[2, 2] == pytest.approx(11.2)
    with pytest.raises(ValueError, match="uncentered"):
        _add_vacuum_along_cartesian_z(source, 1.9, center=False, unwrap_first=False)
