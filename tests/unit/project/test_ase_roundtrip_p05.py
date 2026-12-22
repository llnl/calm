"""Original ASE evidence, typed decoding and optimizer round trips."""

from copy import deepcopy
from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("sqlalchemy")
import calm
from calm.project.storage.codecs import encode_material, decode_material
from tests.unit.bulk.test_ase_input_p05 import annotated


def test_named_material_and_surface_keep_annotations(tmp_path):
    cu = annotated()
    cu.new_array("labels", np.array([2, 3, 4, 5], dtype=">i4"))
    original = calm.Material.from_ase(cu, property_policy="original_only")
    surface = calm.generate_surfaces(original, miller=(1, 0, 0), layers=2).one()
    with calm.open_project(tmp_path) as p:
        p.save(surface, name="surface")
        p.save(original, name="original")
        cu.info["experiment"]["sample"][0] = 300
        cu.arrays["labels"][:] = 0
        p.save(
            calm.Material.from_ase(cu, property_policy="original_only"), name="other"
        )
    with calm.open_project(tmp_path, read_only=True) as p:
        left = p.load("surface").material
        right = p.load("original")
        assert p.summary()["materials"] == 2
    for item in (left, right):
        a = item.to_ase()
        assert a.info["experiment"]["sample"][0] == 1
        assert a.arrays["labels"].tolist() == [2, 3, 4, 5]
        assert a.arrays["labels"].dtype.str == ">i4"
        assert a.constraints[0].get_indices().tolist() == [2, 0]
        assert a.calc is None
        assert item.standardization == original.standardization
        assert item.scientific_id == original.scientific_id


def test_emt_optimization_preserves_properties_and_parent(tmp_path):
    potential = calm.Potential("ase", "EMT")
    material = calm.Material.from_ase(annotated(), property_policy="original_only")
    result = calm.optimize_bulk(
        material, potential=potential, relax_cell=False, steps=1
    )
    assert result.converged
    with calm.open_project(tmp_path, potential=potential) as p:
        p.save(result, name="optimized")
        result.terminal_atoms.info["experiment"]["sample"][0] = 300
        loaded = p.load("optimized")
    for atoms in (
        loaded.terminal_atoms,
        loaded.material.to_ase(),
        loaded.material.input_material.to_ase(),
        material.to_ase(),
    ):
        assert atoms.info["experiment"]["sample"][0] == 1
        assert atoms.get_tags().tolist() == [10, 11, 12, 13]
        assert atoms.constraints[0].get_indices().tolist() == [2, 0]
        assert atoms.calc is None
    assert (
        loaded.material.standardization["property_transfer"]["policy"]
        == "original_only"
    )


@pytest.mark.parametrize("damage", ["dtype", "shape", "fixed", "mapping", "tag"])
def test_corrupt_ase_properties_fail_closed(damage):
    record = encode_material(calm.Material.from_ase(annotated()))
    payload = deepcopy(record.payload)
    properties = payload["structure"]["ase_properties"]
    tag = properties["arrays"]["tags"]
    if damage == "dtype":
        tag["dtype"] = "|O"
    elif damage == "shape":
        tag["shape"] = [1, 4]
    elif damage == "fixed":
        properties["fixed"] = [[4]]
    elif damage == "mapping":
        payload["standardization"]["property_transfer"]["primitive"] = [[1]]
    elif damage == "tag":
        tag["data"] = "00" * (len(tag["data"]) // 2)
    with pytest.raises(ValueError):
        decode_material(replace(record, payload=payload))


def test_mutated_terminal_properties_fail_before_publication(tmp_path):
    potential = calm.Potential("ase", "EMT")
    source = calm.Material.from_ase(annotated())
    result = calm.optimize_bulk(source, potential=potential, relax_cell=False, steps=1)
    with calm.open_project(tmp_path, potential=potential) as p:
        for change in ("tags", "metadata", "fixed"):
            terminal = source.to_ase()
            if change == "tags":
                terminal.set_tags([3, 1, 4, 1])
            if change == "metadata":
                terminal.info["experiment"]["sample"][0] = True
            if change == "fixed":
                terminal.set_constraint()
            with pytest.raises(ValueError, match="changed original ASE"):
                p.save(replace(result, terminal_atoms=terminal), name="bad")
            assert p.names() == () and p.materials().count() == 0
        different = source.to_ase()
        different.info["experiment"]["sample"][0] = True
        other = calm.Material.from_ase(different)
        assert source.scientific_id == other.scientific_id
        with pytest.raises(ValueError, match="exact input Material"):
            encode_material(result.material, input_material=other)
        with pytest.raises(ValueError, match="changed original ASE metadata"):
            decode_material(encode_material(result.material), parent=other)
        assert not p.names()


def test_nonconverged_periodicity_change_rejected_before_publication(tmp_path):
    atoms = calm.tutorial_structure("cu")
    atoms.positions[0] += [0.04, -0.025, 0.015]
    potential = calm.Potential("ase", "EMT")
    result = calm.optimize_bulk(
        atoms, potential=potential, relax_cell=False, fmax=1e-12, steps=1
    )
    assert not result.converged
    result.terminal_atoms.pbc[2] = False
    with calm.open_project(tmp_path, potential=potential) as p:
        with pytest.raises(ValueError, match="periodic-boundary"):
            p.save(result, name="invalid")
        assert p.names() == () and p.materials().count() == 0
