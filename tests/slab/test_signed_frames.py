"""Signed frame checks independent of CALM's deformation composition helpers."""

from types import SimpleNamespace

import numpy as np
import pytest
from ase import Atoms
from ase.build import bulk
from scipy.spatial.transform import Rotation

import calm
from calm.bulk.bulk import Bulk
from calm.interface.energy.reference import _strained_bulk_deformation
from calm.slab.oriented.model import build_oriented_slab
from tests.slab.crystal_inputs import triclinic_input


def close(actual, expected):
    # Well-conditioned cells of order 10 Å, with 12-place fractional wrapping.
    np.testing.assert_allclose(actual, expected, atol=2e-9, rtol=0)


def test_noncommuting_strained_bulk_frame():
    atoms, primitive, hkl, basis = triclinic_input()
    # Rows (1,-1,0), (1,1,-1) span (112). Their cross product
    # is the primitive covector, so the third row gives one normal step.
    vectors = np.array(basis) @ primitive
    vectors[2] *= 2
    z = np.linalg.solve(primitive, hkl)
    z /= np.linalg.norm(z)
    x = vectors[0] / np.linalg.norm(vectors[0])
    rotation = np.stack([x, np.cross(z, x), z])
    close(np.linalg.det(rotation), 1)
    c = rotation @ vectors[2]
    shear = np.eye(3)
    shear[:2, 2] = -c[:2] / c[2]
    block = build_oriented_slab(
        Bulk(atoms), hkl=hkl, layers=2, reduce_inplane=False,
        reduce_c_tilt=False, orthogonalize_c=True,
    ).block
    close(block.cell.array, vectors @ rotation.T @ shear.T)
    gauge = Rotation.from_rotvec([0, 0, .44]).as_matrix()
    interface = np.array([[1.07, -.032, 0], [.014, .96, 0], [0, 0, 1.]])
    assert np.linalg.norm(rotation @ gauge - gauge @ rotation) > .1
    # A pristine Cartesian vector first rotates into the slab, undergoes
    # construction shear, changes gauge and finally takes interface strain.
    placement = gauge @ rotation
    total = interface @ gauge @ shear @ rotation
    result = _strained_bulk_deformation(
        SimpleNamespace(atoms=block), None, interface, gauge_rotation=gauge,
    )
    close(result.F_total_conv, placement.T @ total)
    close(result.F_total_slab, total @ placement.T)
    close(result.F_construction_slab, gauge @ shear @ gauge.T)
    close(result.F_interface_conv, placement.T @ interface @ placement)


@pytest.mark.parametrize("cubic", [True, False])
@pytest.mark.parametrize("sign", [-1, 1])
def test_signed_fcc_reciprocal_normal(cubic, sign):
    material = calm.Material.from_ase(bulk("Cu", "fcc", a=4, cubic=cubic))
    h = np.array([sign, sign, 0])
    slab = calm.generate_surfaces(material, miller=tuple(h), layers=2, vacuum=5)[0]
    # FCC primitive translations are half face diagonals. The primitive
    # covector is twice the conventional reciprocal vector in these axes.
    normal = np.linalg.solve(material.primitive_atoms().cell.array,
                             slab.transforms["miller_primitive"])
    close(normal, 2 * h / 4)
    close(np.array(slab.transforms["R_conv_to_slab"]) @ (h / np.sqrt(2)), [0, 0, 1])


@pytest.mark.parametrize("delta", [0, -1e-9, 1e-9])
def test_transport_normal_across_near_square_tie(delta):
    atoms = Atoms("LiON", scaled_positions=[[.17, .41, .09], [.72, .34, .43], [.51, .86, .73]],
                  cell=[5 + delta, 5, 6], pbc=True)
    m = calm.Material.from_ase(atoms)
    # O lies +0.34 c above Li in the input. Recover its signed direction
    # from the decorated motif even if standardization swaps a and b.
    conventional = m.conventional_atoms()
    z = dict(zip(conventional.symbols, conventional.get_scaled_positions()[:, 2], strict=True))
    dz = z["O"] - z["Li"]
    dz -= round(dz)
    close(abs(dz), .34)
    sign = 1 if dz > 0 else -1
    close(np.asarray(m.standardization["rigid_rotation_standardized_cart"]) @ [0, 0, 1],
          [0, 0, sign])
    slab = calm.generate_surfaces(m, miller=(0, 0, sign), layers=2, vacuum=6).one(
        termination_top="Li", termination_bottom="O",
    ).to_ase()
    order = np.argsort(slab.positions[:, 2])
    assert list(slab.symbols[order]) == ["O", "N", "Li"] * 2
    close(slab.positions[order, 2], 6 + 6 * np.array([0, .30, .66, 1, 1.30, 1.66]))
