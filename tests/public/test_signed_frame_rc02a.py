"""Public signed plane and decorated motif under skew ASE rebasing."""

from itertools import product

import numpy as np
import pytest
from ase import Atoms

import calm


TOLERANCE = 2e-8


@pytest.mark.parametrize("sign, phase", list(product((1, -1), (2e-6, 1.0 - 2e-6, .12 - 2e-6, .12 + 2e-6))))
def test_signed_plane_skew_rebase_and_seam(sign, phase):
    cell = np.array([[4., 0., 0.], [.65, 5., 0.], [1.2, 0., 6.]])
    source = np.array([[.11, .21, .12], [.33, .44, .37], [.61, .67, .72]])
    species = ["Cu", "Ni", "Ag"]
    angle = .47
    cos, sin = np.cos(angle), np.sin(angle)
    rotation = np.array([[cos, 0., sin], [0., 1., 0.], [-sin, 0., cos]])
    basis_change = np.array([[1, 0, 1], [1, 1, -1], [0, 0, 1]])
    h = np.array([0, 0, sign])
    expected_height = (sign * (source[:, 2] - phase)) % 1 * 6
    expected_faces = [species[np.argmin(expected_height)], species[np.argmax(expected_height)]]
    for change, rigid in ((np.eye(3, dtype=int), np.eye(3)), (basis_change, rotation)):
        atoms = Atoms(species, positions=source @ cell @ rigid.T, cell=change @ cell @ rigid.T, pbc=True)
        atoms.translate([.4, -.3, .23])
        atoms.wrap()
        material = calm.Material.from_ase(atoms)
        standard = material.standardization
        transform = np.array(standard["transformation_matrix_input_from_standardized"])
        h_input = change @ h
        reciprocal = np.linalg.solve(atoms.cell.array, h_input)
        np.testing.assert_allclose(reciprocal, rigid @ np.linalg.solve(cell, h), rtol=0, atol=TOLERANCE)
        h_standard = np.linalg.solve(transform.T, h_input)
        np.testing.assert_allclose(h_standard, np.rint(h_standard), rtol=0, atol=TOLERANCE)
        h_standard = np.rint(h_standard).astype(int)
        conv = material.conventional_atoms()
        anchor = list(conv.symbols).index("Cu")
        # Align one labelled site to transfer the original signed plane
        # offset to the standardized conventional coordinates.
        phase_standard = ((conv.get_scaled_positions()[anchor] @ h_standard)
                          + sign * (phase - source[0, 2])) % 1
        surface = calm.generate_surfaces(
            material, miller=tuple(h_standard), layers=2, vacuum=4., cut_phase=phase_standard,
        ).one()
        total_rotation = np.array(surface.transforms["R_conv_to_slab"]) @ np.array(
            standard["rigid_rotation_standardized_cart"],
        )
        np.testing.assert_allclose(total_rotation @ total_rotation.T, np.eye(3), rtol=0, atol=TOLERANCE)
        assert np.linalg.det(total_rotation) == pytest.approx(1., abs=TOLERANCE, rel=0)
        np.testing.assert_allclose(total_rotation @ reciprocal / np.linalg.norm(reciprocal),
                                   [0, 0, 1], rtol=0, atol=TOLERANCE)
        slab = surface.to_ase()
        assert len(slab) == 6
        assert [surface.termination_bottom, surface.termination_top] == expected_faces
        rows = slab.cell.array[:2] @ total_rotation @ rigid @ np.linalg.inv(cell)
        np.testing.assert_allclose(rows, np.rint(rows), rtol=0, atol=TOLERANCE)
        np.testing.assert_allclose(rows @ h, [0, 0], rtol=0, atol=TOLERANCE)
        np.testing.assert_allclose(np.cross(*slab.cell.array[:2]), [0., 0., 20.], rtol=0, atol=TOLERANCE)
        # Lift each site through the full source stacking vector when its
        # Cartesian height crosses the plane. Then align one labelled site.
        lifts = np.rint((expected_height / 6 - sign * (source[:, 2] - phase)) * sign)
        reference = ((source @ cell + lifts[:, None] * cell[2]) @ rigid.T) @ total_rotation.T
        observed = np.stack([
            slab.positions[np.asarray(slab.symbols) == element][
                np.argsort(slab.positions[np.asarray(slab.symbols) == element, 2])
            ] for element in species
        ])
        heights = expected_height[:, None] - min(expected_height) + 4 + 6 * np.arange(2)
        np.testing.assert_allclose(observed[:, :, 2], heights, rtol=0, atol=TOLERANCE)
        reference = reference[:, None, :] + np.arange(2)[None, :, None] * (sign * cell[2] @ rigid.T @ total_rotation.T)
        relative = (observed - observed[0, 0]) - (reference - reference[0, 0])
        images = relative[:, :, :2] @ np.linalg.inv(slab.cell.array[:2, :2])
        np.testing.assert_allclose(images, np.rint(images), rtol=0, atol=TOLERANCE)
