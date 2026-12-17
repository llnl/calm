"""A single displayed ASE symbol cannot represent a disordered site."""

from io import BytesIO

import numpy as np
import pytest
from ase.io import read

import calm
from calm.bulk.bulk import Bulk

CIF = """data_order
_space_group_IT_number 1
_cell_length_a 3
_cell_length_b 5
_cell_length_c 6
_cell_angle_alpha 90
_cell_angle_beta 90
_cell_angle_gamma 90
loop_
_atom_site_label
_atom_site_type_symbol
_atom_site_fract_x
_atom_site_fract_y
_atom_site_fract_z
_atom_site_occupancy
Li1 Li .17 .41 .09 {li}
O1 O .72 .34 .43 1
N1 N .51 .86 .73 1
{extra}
"""


def crystal(li=1, extra="", *, raw=False):
    text = CIF.format(li=li, extra=extra)
    atoms = read(BytesIO(text.encode()), format="cif")
    if not raw:
        atoms.info.pop("spacegroup")
    return atoms


@pytest.mark.parametrize("li,extra", [(.5, ""), (.75, "Na1 Na .17 .41 .09 .25"), (.999999999999, "")])
@pytest.mark.parametrize("raw", [False, True])
def test_unordered_cif_cannot_become_an_ordered_material(li, extra, raw):
    ordered = crystal()
    atoms = crystal(li, extra, raw=raw)
    np.testing.assert_array_equal(atoms.numbers, ordered.numbers)
    np.testing.assert_array_equal(atoms.positions, ordered.positions)
    for policy in ("map", "original_only"):
        with pytest.raises(ValueError, match="occupancy"):
            calm.Material.from_ase(atoms, property_policy=policy)
    with pytest.raises(ValueError, match="occupancy"):
        calm.generate_surfaces(atoms, miller=(0, 0, 1), layers=1)
    with pytest.raises(ValueError, match="occupancy"):
        Bulk(atoms)


@pytest.mark.parametrize("fault", [
    "absent", "unbound", "fractional_kind", "mismatched_species", "bool", "mixed",
    "zero", "above_one", "raw_tag", "site_array", "unused_partial",
])
def test_inconsistent_site_evidence(fault):
    atoms = crystal()
    if fault == "absent":
        del atoms.arrays["spacegroup_kinds"]
    elif fault == "unbound":
        atoms.arrays["spacegroup_kinds"][0] = 4
    elif fault == "fractional_kind":
        atoms.arrays["spacegroup_kinds"] = np.array([.5, 1., 2.])
    elif fault == "unused_partial":
        atoms.info["occupancy"]["3"] = {"Li": .5}
    elif fault == "raw_tag":
        atoms.info["_atom_site_occupancy"] = [.25, 1, 1]
    elif fault == "site_array":
        atoms.new_array("occupancy", np.array([.5, 1, 1]))
    else:
        atoms.info["occupancy"]["0"] = {
            "mismatched_species": {"Na": 1}, "bool": {"Li": True},
            "mixed": {"Li": 1, "Na": 0}, "zero": {"Li": 0}, "above_one": {"Li": 1.1},
        }[fault]
    with pytest.raises(ValueError, match="occupancy"):
        calm.Material.from_ase(atoms, property_policy="original_only")


def test_ordered_reordered_and_repeated_kinds_remain_usable():
    source = crystal()[[1, 2, 0]].repeat((1, 1, 2))
    material = calm.Material.from_ase(source, property_policy="original_only")
    np.testing.assert_array_equal(material.to_ase().arrays["spacegroup_kinds"], [1, 2, 0]*2)
    assert material.to_ase().info["occupancy"] == source.info["occupancy"]
    surface = calm.generate_surfaces(material, miller=(0, 0, 1), layers=1)[0]
    assert sorted(surface.to_ase().symbols) == ["Li", "N", "O"]


def test_raw_ordered_cif_retains_metadata_and_reaches_slab():
    from ase.spacegroup import Spacegroup

    atoms = crystal(raw=True)
    atoms.info["batch"] = {"ids": [2, 4]}
    group = atoms.info["spacegroup"]
    material = calm.Material.from_ase(atoms)
    restored = material.to_ase()
    assert atoms.info["spacegroup"] is group and isinstance(group, Spacegroup)
    assert restored.info["batch"] == {"ids": [2, 4]}
    assert restored.info["occupancy"] == atoms.info["occupancy"]
    assert restored.info["spacegroup"]["number"] == 1
    for key, array in atoms.arrays.items():
        np.testing.assert_array_equal(restored.arrays[key], array)
    np.testing.assert_array_equal(restored.cell, atoms.cell)
    np.testing.assert_array_equal(restored.pbc, atoms.pbc)
    restored.info["batch"]["ids"].clear()
    assert material.to_ase().info["batch"] == {"ids": [2, 4]}
    for source in (atoms, material, material.to_ase()):
        slab = calm.generate_surfaces(source, miller=(0, 0, 1), layers=1)[0]
        assert sorted(slab.to_ase().symbols) == ["Li", "N", "O"]


def test_normalization_is_limited_to_ase_symmetry():
    atoms = crystal(raw=True)
    atoms.info["other"] = atoms.info["spacegroup"]
    with pytest.raises(ValueError, match="other"):
        calm.Material.from_ase(atoms)
    atoms.info.pop("other")
    atoms.info["spacegroup"] = object()
    with pytest.raises(ValueError, match="spacegroup"):
        calm.Material.from_ase(atoms)
    tagged = crystal(raw=True)
    tagged.set_tags([1, 2, 3])
    with pytest.raises(ValueError, match="original_only"):
        calm.generate_surfaces(tagged, miller=(0, 0, 1), layers=1)


def test_public_project_replays_normalized_cif(tmp_path):
    pytest.importorskip("sqlalchemy")
    atoms = crystal(raw=True)
    material = calm.Material.from_ase(atoms)
    with calm.open_project(tmp_path) as project:
        project.save(material, name="cif")
    with calm.open_project(tmp_path, read_only=True) as project:
        replay = project.load("cif")
    assert replay.scientific_id == material.scientific_id
    assert replay.to_ase().info == material.to_ase().info
    np.testing.assert_array_equal(replay.to_ase().arrays["spacegroup_kinds"], [0, 1, 2])
    assert len(calm.generate_surfaces(replay, miller=(0, 0, 1), layers=1)) > 0


def test_similar_json_metadata_preserves_existing_property_policy():
    atoms = crystal()
    atoms.info["spacegroup"] = {"number": 1, "setting": 1, "rotations": [], "translations": []}
    material = calm.Material.from_ase(atoms)
    assert material.standardization["property_transfer"]["policy"] == "map"


def test_cif_without_occupancy_still_requires_valid_kind_indices():
    text = CIF.format(li=1, extra="").replace("_atom_site_occupancy\n", "")
    source = "\n".join(line.removesuffix(" 1") if line.startswith(("Li1 ", "O1 ", "N1 ")) else line
                       for line in text.splitlines())
    atoms = read(BytesIO(source.encode()), format="cif")
    assert "occupancy" not in atoms.info
    assert calm.Material.from_ase(atoms).standardization["property_transfer"]["policy"] == "original_only"
    for invalid in (np.array([-1, 1, 2]), np.array([.5, 1., 2.]), np.ones((3, 2), dtype=int)):
        atoms.arrays["spacegroup_kinds"] = invalid
        with pytest.raises(ValueError, match="spacegroup_kinds"):
            calm.Material.from_ase(atoms)
