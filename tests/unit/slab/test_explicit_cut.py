import numpy as np
import pytest
from ase import Atoms

import calm


def _oblique():
    return Atoms(
        "CuNiAg", positions=[[.3, .6, .1], [1.1, 1.45, .3], [2.44, 3.35, 3.2]],
        cell=[[4, 0, 0], [0, 5, 0], [1.2, 0, 6]], pbc=True,
    )


def test_one_gap_has_one_exact_snapshot_but_other_gaps_are_distinct():
    material = calm.Material.from_ase(_oblique())
    # The cut phase applies to the standardized conventional atoms.
    planes = np.sort(material.conventional_atoms().get_scaled_positions()[:, 2])
    a, b, c = planes
    settings = {"miller": (0, 0, 1), "layers": 1, "vacuum": 4}
    first = calm.generate_surfaces(material, **settings, cut_phase=.25*a+.75*b).one()
    second = calm.generate_surfaces(material, **settings, cut_phase=.75*a+.25*b).one()
    other = calm.generate_surfaces(material, **settings, cut_phase=.5*(b+c)).one()
    assert first.generation["cut_phase"] == pytest.approx(.5*(a+b), rel=0, abs=1e-11)
    assert not first.generation["enumerate_all_terminations"]
    assert first.termination_shift == second.termination_shift == 0
    assert first.scientific_id == second.scientific_id
    assert first.termination_pair_identity == second.termination_pair_identity
    assert first.scientific_id != other.scientific_id
    assert first.termination_pair_identity != other.termination_pair_identity
    np.testing.assert_array_equal(first.to_ase().positions, second.to_ase().positions)
    assert not np.array_equal(first.to_ase().positions, other.to_ase().positions)
    assert calm.generate_surfaces(
        material, **settings, cut_phase=first.generation["cut_phase"],
    ).one().scientific_id == first.scientific_id
    # The oblique stacking vector is used when the source site is lifted
    # across the cut. Undo only the stored rotation and one bulk translation.
    conventional = material.conventional_atoms()
    slab = first.to_ase()
    species = list(conventional.symbols)
    order = [list(slab.symbols).index(symbol) for symbol in species]
    rotation = np.asarray(first.transforms["R_conv_to_slab"])
    actual = (slab.positions[order]-slab.positions[order[0]]) @ rotation
    reference = conventional.positions - conventional.positions[0]
    images = (actual-reference) @ np.linalg.inv(conventional.cell.array)
    np.testing.assert_allclose(images, np.rint(images), atol=1e-9, rtol=0)
    assert np.ptp(np.rint(images[:, 2])) == 1


def test_centered_cell_phase_uses_reduced_signed_conventional_normal():
    material = calm.Material.from_ase(calm.tutorial_structure("cu"))
    # For FCC (001), 0.5 in the conventional cell is one primitive step.
    settings = dict(miller=(0, 0, 2), layers=2)
    first = calm.generate_surfaces(material, **settings, cut_phase=.13).one()
    repeated_gap = calm.generate_surfaces(material, **settings, cut_phase=.63).one()
    assert first.miller == (0, 0, 1)
    assert first.generation["cut_phase"] == pytest.approx(.25, rel=0, abs=1e-12)
    assert first.scientific_id == repeated_gap.scientific_id


@pytest.mark.parametrize("normal_sign", [1, -1])
def test_multilayer_cut_preserves_phase_when_the_repeated_block_origin_moves(normal_sign):
    # The last plane wraps across the builder's auxiliary seam in a
    # two-step block and stays near the top of a one-step block.
    heights = np.array([.2, .6, .999985])
    source = Atoms(
        "CuNiAg", scaled_positions=np.column_stack(([.1, .32, .61], [.12, .29, .67], heights)),
        cell=[4, 5, 6], pbc=True,
    )
    for layers in (1, 2, 3):
        surface = calm.generate_surfaces(
            source, miller=(0, 0, normal_sign),
            cut_phase=(normal_sign * .4) % 1, layers=layers, vacuum=4,
        ).one()
        slab = surface.to_ase()
        depths = ((normal_sign * (heights - .4)) % 1) * 6
        for symbol, depth in zip(source.symbols, depths, strict=True):
            expected = depth - min(depths) + 4 + 6*np.arange(layers)
            actual = np.sort(slab.positions[np.asarray(slab.symbols) == symbol, 2])
            np.testing.assert_allclose(expected, actual, atol=2e-8, rtol=0)


@pytest.mark.parametrize("phase", [True, np.bool_(False), "0.2", np.nan, np.inf, -0.1, 1.0, 10**400])
def test_invalid_cut_phase_is_rejected(phase):
    with pytest.raises((TypeError, ValueError), match="cut_phase"):
        calm.generate_surfaces(_oblique(), miller=(0, 0, 1), layers=1, cut_phase=phase)


def test_occupied_and_near_plane_phases_are_rejected():
    material = calm.Material.from_ase(_oblique())
    plane = material.conventional_atoms().get_scaled_positions()[0, 2]
    for phase in (plane, (plane + 5e-10) % 1, (plane - 5e-10) % 1):
        with pytest.raises(ValueError, match="occupied plane"):
            calm.generate_surfaces(material, miller=(0, 0, 1), layers=1, cut_phase=float(phase))
    for sizes in ({}, {"layers": 1, "thickness": 1.0}):
        with pytest.raises(ValueError, match="exactly one"):
            calm.generate_surfaces(material, miller=(0, 0, 1), cut_phase=.5, **sizes)


def test_explicit_cut_can_resolve_where_automatic_partition_is_ambiguous(tmp_path):
    a = Atoms(
        "CuNiAgAu", positions=[[.4, .6, .1], [1.28, 1.45, .3], [2.44, 3.35, .5], [.92, 4.05, 3.2]],
        cell=[4, 5, 6], pbc=True,
    )
    material = calm.Material.from_ase(a)
    z, negative = (0, 0, 1), (0, 0, -1)
    settings = calm.SearchSettings(max_supercell_index=1, max_principal_strain=.01)
    with pytest.raises(calm.UnsupportedOperationError, match="Ambiguous termination layers"):
        calm.generate_surfaces(material, miller=z, layers=1)
    planes = np.sort(material.conventional_atoms().get_scaled_positions()[:, 2])
    phase = float(.5 * (planes[0]+planes[1]))
    forward = calm.generate_surfaces(material, miller=z, layers=1, cut_phase=phase).one()
    reverse = calm.generate_surfaces(material, miller=negative, layers=1, cut_phase=(-phase) % 1).one()
    assert forward.termination_bottom == reverse.termination_top
    assert forward.termination_top == reverse.termination_bottom
    thick = calm.generate_surfaces(
        material, miller=z, thickness=forward.thickness + .1, cut_phase=phase,
    ).one()
    assert thick.layers == 2
    assert thick.termination_pair_identity == forward.termination_pair_identity
    with calm.open_project(tmp_path / "study.calm") as project:
        study = project.orientations("explicit", settings=settings)
        first = study.extend(surface_pairs=[(forward, forward)])
        assert first.to_rows()[0]["status"] == "complete"
        interface = first.searches[z, z][0].build(gap=2.1, periodic_gap=2.3)
        slab = interface.to_ase()
        za = slab.positions[interface.side_a_indices, 2]
        zb = slab.positions[interface.side_b_indices, 2]
        np.testing.assert_allclose(
            [min(zb) - max(za), slab.cell[2, 2] + min(za) - max(zb)], [2.1, 2.3],
            atol=1e-10, rtol=0,
        )
    path, companion = calm.export(forward, tmp_path / "explicit.vasp", metadata="json")
    exported, = calm.read_export_metadata(companion)["members"]
    assert exported["construction"]["cut_phase"] == forward.generation["cut_phase"]
    assert "cut_phase=" in repr(forward)
    with calm.open_project(tmp_path / "study.calm") as project:
        study = project.orientations("explicit")
        old = project.load(study.search_name((z, z))).surface_a
        assert old.scientific_id == forward.scientific_id
        assert old.generation == forward.generation
        assert calm.verify_export(path, source=old)
        with pytest.raises(ValueError, match="cannot override the explicit cut"):
            study.extend([(z, z)], shifts_a={z: 0})
        next_result = study.extend(surface_pairs=[(forward, forward), (old, reverse)])
        assert next_result.reused_pairs == ((z, z),)
        assert [r["status"] for r in next_result.to_rows()] == ["complete", "complete"]
        assert next_result.searches[z, negative].surface_a.scientific_id == old.scientific_id
