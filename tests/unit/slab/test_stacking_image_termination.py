import numpy as np
import pytest
from ase import Atoms

import calm
from calm.slab.oriented.terminations import _extract_decorated_periodic_layers


def _bulk(tilt=1.2, *, origin=0.0, copper_displacement=0.0):
    sign = np.sign(tilt)
    atoms = Atoms(
        "CuNiAg",
        positions=np.array([[0.3 + copper_displacement, 0.6, 0.1],
                            [1.1, 1.45, 0.3], [2.44, 3.35, 3.2]]) * [sign, 1, 1],
        cell=[[4, 0, 0], [0, 5, 0], [tilt, 0, 6]],
        pbc=True,
    )
    atoms.translate([0, 0, origin])
    atoms.wrap()
    return atoms


def _cuts(atoms, normal_sign=1):
    return {
        (surface.termination_bottom, surface.termination_top): surface
        for surface in calm.generate_surfaces(atoms, miller=(0, 0, normal_sign), layers=1, vacuum=4)
    }


@pytest.mark.parametrize("tilt", [1.2, -1.2])
def test_layer_decoration_uses_each_sites_full_stacking_image(tilt):
    atoms = _bulk(tilt, origin=-0.2)
    atoms.positions += np.array([[1, 0, 2], [0, -1, -1], [-1, 1, 1]]) @ atoms.cell.array
    layers, period, _ = _extract_decorated_periodic_layers(
        atoms[[2, 1, 0]], layer_tolerance_A=0.3
    )
    grouped, = [layer for layer in layers if len(layer.atoms) == 2]
    sites = {atom.symbol: np.array(atom.uv) for atom in grouped.atoms}
    delta = sites["Ni"] - sites["Cu"]
    delta -= np.rint(delta)
    np.testing.assert_allclose(
        delta * [4, 5], [np.sign(tilt) * 0.8, 0.85], rtol=0, atol=1e-12
    )
    assert period == 6
    assert min(grouped.phase, 1 - grouped.phase) < 1e-12


def _offsets_in_source_frame(surface):
    atoms = surface.to_ase()
    order = [list(atoms.symbols).index(symbol) for symbol in ("Cu", "Ni", "Ag")]
    rotation = (
        np.asarray(surface.transforms["R_conv_to_slab"])
        @ np.asarray(surface.material.standardization["rigid_rotation_standardized_cart"])
    )
    np.testing.assert_allclose(np.linalg.det(rotation), 1, rtol=0, atol=1e-12)
    offsets = (atoms.positions[order] - atoms.positions[order[0]]) @ rotation
    offsets[:, :2] -= np.rint(offsets[:, :2] / [4, 5]) * [4, 5]
    return offsets


@pytest.mark.parametrize("tilt", [1.2, -1.2])
@pytest.mark.parametrize("normal_sign", [1, -1])
def test_oblique_cut_identity_distinguishes_geometry_and_preserves_images(tilt, normal_sign):
    original = _cuts(_bulk(tilt), normal_sign)
    shifted = _cuts(_bulk(tilt, origin=-0.2)[[2, 0, 1]], normal_sign)
    displaced = _cuts(_bulk(tilt, copper_displacement=1.2), normal_sign)
    assert original.keys() == shifted.keys() == displaced.keys() == {("CuNi", "Ag"), ("Ag", "CuNi")}
    for key, surface in original.items():
        for attr in ("termination_top_identity", "termination_bottom_identity", "termination_pair_identity"):
            assert getattr(surface, attr) == getattr(shifted[key], attr)
            assert getattr(surface, attr) != getattr(displaced[key], attr)
        assert surface.termination_identity_version == 3
        before = _offsets_in_source_frame(surface)
        after = _offsets_in_source_frame(shifted[key])
        different = _offsets_in_source_frame(displaced[key])
        np.testing.assert_allclose(before, after, atol=1e-9, rtol=0)
        np.testing.assert_allclose(before[1], [np.sign(tilt) * 0.8, 0.85, 0.2], atol=1e-9, rtol=0)
        np.testing.assert_allclose(different[1], [-np.sign(tilt) * 0.4, 0.85, 0.2], atol=1e-9, rtol=0)
        # Every retained site differs from its source site by an integer image
        # after undoing the rotation and the common origin shift.
        for source, offsets in [(_bulk(tilt), before), (_bulk(tilt, copper_displacement=1.2), different)]:
            images = (offsets - (source.positions - source.positions[0])) @ np.linalg.inv(source.cell.array)
            np.testing.assert_allclose(images, np.rint(images), atol=1e-9, rtol=0)


def test_oblique_termination_search_snapshot_and_reexport(tmp_path):
    surface = _cuts(_bulk(origin=-0.2))[("Ag", "CuNi")]
    project_path = tmp_path / "study.calm"
    result = calm.search_interfaces(surface, surface, max_supercell_index=1)
    assert result.complete and result
    with calm.open_project(project_path) as writer:
        writer.save(surface, name="cut")
        writer.save(result, name="search")
    first, _ = calm.export(surface, tmp_path / "before.vasp", metadata="json")
    with calm.open_project(project_path, read_only=True) as reader:
        reopened = reader.load("cut")
        assert reopened.scientific_id == surface.scientific_id
        assert reopened.termination_pair_identity == surface.termination_pair_identity
        assert [candidate.occurrence_id for candidate in reader.load("search")] == [
            candidate.occurrence_id for candidate in result
        ]
        np.testing.assert_array_equal(reopened.to_ase().positions, surface.to_ase().positions)
        assert calm.verify_export(first, source=reopened)
        again, _ = calm.export(reopened, tmp_path / "after.vasp", metadata="json")
        assert again.read_bytes() == first.read_bytes()
