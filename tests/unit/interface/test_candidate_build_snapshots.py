"""A standalone build reads each owned matching slab once."""

from collections import Counter

import numpy as np
from ase.build import bulk

from calm import Material, generate_surfaces, search_interfaces
from calm.interface.model import InterfaceCandidate
from calm.serialization.scientific import scientific_json_native


def _slab(symbol, lattice, layers):
    material = Material.from_ase(
        bulk(symbol, "fcc", a=lattice), property_policy="original_only"
    )
    return generate_surfaces(material, miller=(1, 1, 1), layers=layers).one()


def _payload(atoms):
    return scientific_json_native(dict(
        arrays=atoms.arrays, info=atoms.info, cell=atoms.cell.array, pbc=atoms.pbc,
    ))


def test_build_reads_one_owned_matching_slab_per_side(monkeypatch):
    candidate = search_interfaces(
        _slab("Cu", 3.60, 3), _slab("Ni", 3.52, 4), max_supercell_index=1,
    ).best
    access_count = Counter()

    def watch(name):
        source_getter = getattr(InterfaceCandidate, name).fget

        def getter(self):
            access_count[name] += 1
            return source_getter(self)

        return property(getter)

    a_name, b_name = "_matching_slab_a_atoms", "_matching_slab_b_atoms"
    source_a = _payload(candidate._matching_slab_a_atoms)
    source_b = _payload(candidate._matching_slab_b_atoms)
    controls = dict(alpha=0.4, gap=2.4, periodic_gap=2.8, translation=(0.23, 0.71))
    with monkeypatch.context() as scope:
        for name in (a_name, b_name):
            scope.setattr(InterfaceCandidate, name, watch(name))
        built = candidate.build(**controls)

    assert access_count == {a_name: 1, b_name: 1}
    assert _payload(built.slab_a.atoms) == source_a
    assert _payload(built.slab_b.atoms) == source_b
    assert built.to_ase().numbers[built.side_a_indices].tolist() == [29] * 3
    assert built.to_ase().numbers[built.side_b_indices].tolist() == [28] * 4
    expected = _payload(built.to_ase())
    detached = [built.atoms, built.slab_a.atoms, built.slab_b.atoms]
    for atoms in detached:
        atoms.positions[:] += 100
        atoms.numbers[:] = 1
        atoms.set_cell(np.eye(3))
        for value in atoms.info.values():
            if isinstance(value, dict):
                value["t2b_mutation_probe"] = True

    assert _payload(built.slab_a.atoms) == _payload(candidate._matching_slab_a_atoms) == source_a
    assert _payload(built.slab_b.atoms) == _payload(candidate._matching_slab_b_atoms) == source_b
    assert _payload(built.to_ase()) == expected
    rebuilt = candidate.build(**controls)
    assert rebuilt.scientific_id == built.scientific_id
    assert _payload(rebuilt.to_ase()) == expected
