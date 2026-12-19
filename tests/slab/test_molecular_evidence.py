"""Disorder or missing evidence must never stand in for an intact cut."""

from copy import deepcopy

import numpy as np
import pytest

import calm
from calm.slab._molecular import severed_edges
from calm.slab.oriented.termination_identity import StackingOrderExhausted
from calm.structure._molecular import ImageEdge, validate_group
from tests.slab.carbonate_oracle import ATOL, ligand_edges
from tests.slab.crystal_inputs import IDS, raw_carbonate


@pytest.mark.parametrize("model", ["partial", "mixed", "split"])
def test_same_displayed_oxygen_needs_explicit_order(model):
    ordered = raw_carbonate("ordered")
    source = raw_carbonate(model)
    np.testing.assert_array_equal(source.numbers[:6], ordered.numbers)
    np.testing.assert_allclose(source.positions[:6], ordered.positions, rtol=0, atol=ATOL)
    rows = deepcopy(source.info["occupancy"])
    kinds = source.arrays["spacegroup_kinds"].copy()
    assert rows[str(kinds[1])] == ({"O": .75, "F": .25} if model == "mixed" else {"O": .75})
    if model == "split":
        assert source[6].symbol == "O" and rows[str(kinds[6])] == {"O": .25}
        assert source.get_distance(1, 6) == pytest.approx(.2, abs=ATOL, rel=0)
    else:
        assert len(source) == len(ordered)
    for build in (calm.Material.from_ase,
                  lambda a: calm.generate_surfaces(a, miller=(0, 0, 1), layers=1)):
        with pytest.raises(ValueError, match="occupancy.*explicitly ordered") as exc:
            build(source)
        assert not isinstance(exc.value, StackingOrderExhausted)
        assert source.info["occupancy"] == rows
        np.testing.assert_array_equal(source.arrays["spacegroup_kinds"], kinds)


def test_ordered_zero_invalid_declaration_and_unsupported_classification():
    source = raw_carbonate("ordered")
    occupancy = deepcopy(source.info["occupancy"])
    kinds = source.arrays["spacegroup_kinds"].copy()
    assert all(occupancy[str(k)] == {s: 1.} for k, s in zip(kinds, source.symbols, strict=True))
    material = calm.Material.from_ase(source)
    group = validate_group(IDS[:4], [
        ImageEdge("C", "O1", (0, 0, 0)), ImageEdge("C", "O2", (0, 0, -1)),
        ImageEdge("C", "O3", (-1, -1, -1)),
    ])
    surface = calm.generate_surfaces(material, miller=(0, 0, 1), layers=1,
                                     vacuum=5).one(termination_shift=2)
    # Independently locate all three labeled Cartesian vectors without z wrap.
    assert len(ligand_edges(surface.to_ase(), finite=True)) == 3
    assert severed_edges(surface, primitive_site_ids=IDS, groups=[group]) == ()
    with pytest.raises(ValueError, match="unknown primitive site"):
        other = validate_group(["C", "F"], [ImageEdge("C", "F", (0, 0, 0))])
        severed_edges(surface, primitive_site_ids=IDS, groups=[other])
    # The same input has no resolvable (100) stacking order through 96.
    # Project a on b in the (b,c) plane. The c component is zero.
    steps = np.arange(1, 97) * (-5*1.17 / (1.17**2 + 6.2**2))
    errors = abs(steps - np.rint(steps))
    assert errors.argmin() + 1 == 34 and errors.min() > 1e-3
    with pytest.raises(StackingOrderExhausted, match=r"\(1, 0, 0\).*max_order=96.*order 34"):
        calm.generate_surfaces(material, miller=(1, 0, 0), layers=1, vacuum=5)
    for atoms in (source, material.to_ase(), surface.material.to_ase()):
        assert atoms.info["occupancy"] == occupancy
        np.testing.assert_array_equal(atoms.arrays["spacegroup_kinds"], kinds)


def test_raw_carbonate_inputs_are_independent():
    original = raw_carbonate("ordered")
    changed = raw_carbonate("ordered")
    assert not np.shares_memory(original.positions, changed.positions)
    assert not np.shares_memory(original.cell.array, changed.cell.array)
    assert not np.shares_memory(original.arrays["spacegroup_kinds"], changed.arrays["spacegroup_kinds"])
    changed.info["occupancy"]["1"]["O"] = .5
    assert original.info["occupancy"]["1"] == {"O": 1.}
