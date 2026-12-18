"""Frozen v1 reference leaves independent of optimizer/BLAS output."""

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from ase import Atoms

from calm.interface.energy.standalone import StrainedBulkReference, SurfaceReference
from calm.project.storage.codecs import decode_reference_snapshot, encode_reference_snapshots
from calm.project.storage.store import _normalize


def _typed(dtype, shape, values):
    return {"dtype": dtype, "shape": shape, "values": values}


def _geometry(numbers, positions, diagonal, pbc):
    a, b, c = diagonal
    return {
        "atomic_numbers": _typed("<i8", [len(numbers)], numbers),
        "cartesian_positions_A": _typed("<f8", [len(numbers), 3], positions),
        "cell_ASE_rows_A": _typed("<f8", [3, 3], [a, 0.0, 0.0, 0.0, b, 0.0, 0.0, 0.0, c]),
        "pbc": _typed("|b1", [3], pbc),
    }


_BULK_FINGERPRINT = "1a8ad7228819e14eac7a34fd5c5f5202ca4a658f759f333134b6d54472e3f6dd"
_SURFACE_FINGERPRINT = "f07dd45842ac4989e2ce3abc2913414a305d027df51a22c296361367ed092208"


def _fixed_references():
    # Deliberately distinct wire leaves, not an energetically compatible pair.
    calculator = {"status": "identified", "calculator_uid": "calc:fixed-test"}
    bulk = StrainedBulkReference(
        side="a", total_energy_eV=-4.0, energy_eV_per_formula_unit=-2.0,
        n_formula_units=2, reference_formula_units=2, reduced_composition={29: 1},
        deformation_gradient_conventional=((1., 0., 0.), (0., 1., 0.), (0., 0., 1.)),
        deformation_evidence={}, structure_fingerprint=_BULK_FINGERPRINT,
        calculator_evidence=calculator,
        _atoms=Atoms("Cu2", positions=[(0, 0, 0), (1.5, 1.5, 1.5)], cell=[3., 3., 3.], pbc=True),
    )
    surface = SurfaceReference(
        side="b", total_energy_eV=-2.5, structure_fingerprint=_SURFACE_FINGERPRINT,
        calculator_evidence=calculator, vacuum_padding_A=4.0, cell_height_A=10.0,
        relaxation_settings=None, convergence_evidence=None,
        _atoms=Atoms("Ni", positions=[(1.25, 1.25, 5.0)], cell=[2.5, 2.5, 10.0],
                     pbc=(True, True, False)),
    )
    return SimpleNamespace(references=(bulk, surface))


def test_reference_leaves_match_frozen_v1_payload_and_order():
    references = _fixed_references()
    leaves = encode_reference_snapshots(references)
    expected = (
        (
            "strained_bulk",
            _BULK_FINGERPRINT,
            _geometry([29, 29], [0., 0., 0., 1.5, 1.5, 1.5], [3., 3., 3.], [True] * 3),
            "snapshot:v1:b7b87636e8f592e6116713b4a17f8b6b0f61f4f55e589963e9fe6aa55fb11291",
        ),
        (
            "surface",
            _SURFACE_FINGERPRINT,
            _geometry([28], [1.25, 1.25, 5.0], [2.5, 2.5, 10.0], [True, True, False]),
            "snapshot:v1:6fa124e971de6759807da75dfbeed546edc2a112536022d5204c204e393cf943",
        ),
    )
    for leaf, source, (kind, fingerprint, structure, cid) in zip(
        leaves, references.references, expected, strict=True
    ):
        assert (leaf.kind, leaf.codec_version, leaf.scientific_id) == ("energetic_reference", 1, None)
        payload, dependencies, observed_cid = _normalize(leaf)
        assert payload == {"kind": kind, "structure": structure, "structure_fingerprint": fingerprint}
        assert (dependencies, observed_cid) == ((), cid)

        restored_kind, atoms, restored_fingerprint = decode_reference_snapshot(leaf)
        assert (restored_kind, restored_fingerprint) == (kind, fingerprint)
        np.testing.assert_array_equal(atoms.numbers, source.atoms.numbers)
        np.testing.assert_array_equal(atoms.positions, source.atoms.positions)
        np.testing.assert_array_equal(atoms.cell.array, source.atoms.cell.array)
        np.testing.assert_array_equal(atoms.pbc, source.atoms.pbc)

    # Geometry nodes are shared even when a new side energy is declared.
    bulk, surface = references.references
    changed = SimpleNamespace(references=(bulk, replace(surface, total_energy_eV=-8.0)))
    assert encode_reference_snapshots(changed) == leaves


def test_malformed_reference_leaves_reject_wrong_identity_and_modified_geometry():
    bulk, surface = encode_reference_snapshots(_fixed_references())
    assert _normalize(bulk)[2] != _normalize(surface)[2]
    with pytest.raises(ValueError, match="self-contained"):
        decode_reference_snapshot(replace(surface, dependencies=(("anything", 0, _normalize(bulk)[2]),)))
    with pytest.raises(ValueError, match="independent scientific identity"):
        decode_reference_snapshot(replace(surface, scientific_id="science:reference:v1:" + "b" * 64))
    structure = dict(surface.payload["structure"])
    structure["cartesian_positions_A"] = _typed("<f8", [1, 3], [1.25, 1.25, 5.5])
    with pytest.raises(ValueError, match="geometry fingerprint is inconsistent"):
        decode_reference_snapshot(replace(surface, payload={**surface.payload, "structure": structure}))
