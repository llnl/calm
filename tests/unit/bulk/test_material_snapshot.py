"""Scientific Material snapshot, ownership and identity contracts."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import spglib
from ase import Atoms

from calm.bulk.material import Material
from calm.structure.tutorials import tutorial_structure


FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "material"
    / "m00b_bulk_regression.json"
)


def _fixture(name: str) -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["materials"][name]


def test_tutorial_bulk_geometry_standardization_parity_and_q06_ids() -> None:
    from calm.bulk.material import _material_identity_payload
    from calm.keys._canonical_v2 import (
        CanonicalIdentityDomain,
        canonical_identity_digest_v2,
    )

    expected_ids = {
        "lif": "science:material:v1:37a6ec6bbbe10eb4bbbe4b3688272f19dc2cc79ea95cc776da312f116bf21dab",
        "li2o": "science:material:v1:26f6ae18a848535fcad67ba2c62fd743228520c4926f34694fe36067e2b529ad",
    }
    for name in ("lif", "li2o"):
        expected = _fixture(name)
        material = Material.from_ase(tutorial_structure(name))
        source = material.to_ase()
        conventional = material.conventional_atoms()
        primitive = material.primitive_atoms()

        assert material.formula == expected["formula"]
        assert material.optimization is None
        np.testing.assert_array_equal(source.numbers, expected["atomic_numbers"])
        np.testing.assert_array_equal(source.cell.array, expected["cell_ASE_rows_A"])
        np.testing.assert_allclose(
            source.positions,
            expected["cartesian_positions_A"],
            atol=1e-12,
            rtol=0.0,
        )
        np.testing.assert_array_equal(source.pbc, expected["pbc"])
        np.testing.assert_array_equal(conventional.cell.array, source.cell.array)
        assert len(conventional) == len(source)

        provenance = expected["standardization"]
        conventional_expected = provenance["conventional"]
        primitive_expected = provenance["primitive"]
        np.testing.assert_array_equal(
            conventional.numbers, conventional_expected["atomic_numbers"]
        )
        np.testing.assert_array_equal(
            conventional.cell.array, conventional_expected["cell_ASE_rows_A"]
        )
        np.testing.assert_allclose(
            conventional.positions,
            conventional_expected["cartesian_positions_A"],
            atol=1e-12,
            rtol=0.0,
        )
        np.testing.assert_array_equal(
            primitive.numbers, primitive_expected["atomic_numbers"]
        )
        np.testing.assert_array_equal(
            primitive.cell.array, primitive_expected["cell_ASE_rows_A"]
        )
        np.testing.assert_allclose(
            primitive.positions,
            primitive_expected["cartesian_positions_A"],
            atol=1e-12,
            rtol=0.0,
        )
        standardization = material.standardization
        assert standardization["schema_version"] == 3
        assert provenance["spglib_version"] == "2.8.0"
        assert standardization["spglib_version"] == spglib.__version__
        # The M00b Li2O conventional positions are rounded. Check the exact
        # live arrays against the original IDs under their recorded provenance,
        # and separately verify that the actual ID binds the runtime version.
        for version, expected_id in (
            (provenance["spglib_version"], expected_ids[name]),
            (spglib.__version__, material.scientific_id),
        ):
            payload = _material_identity_payload(
                source, conventional, primitive, {**standardization, "spglib_version": version}
            )
            digest = canonical_identity_digest_v2(
                {"schema": "calm.scientific_snapshot", "version": 1,
                 "kind": "material", "payload": payload},
                domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
            )
            assert f"science:material:v1:{digest}" == expected_id
        assert standardization["spacegroup_number"] == provenance["spacegroup_number"]
        assert standardization["international_symbol"] == provenance["international_symbol"]
        np.testing.assert_array_equal(
            standardization["transformation_matrix_input_from_standardized"],
            provenance["transformation_matrix_input_from_standardized"],
        )
        np.testing.assert_array_equal(
            standardization["origin_shift_standardized_frac"],
            provenance["origin_shift_standardized_frac"],
        )
        np.testing.assert_array_equal(
            standardization["rigid_rotation_standardized_cart"],
            provenance["rigid_rotation_standardized_cart"],
        )
        np.testing.assert_array_equal(
            standardization["conventional_to_primitive_col"],
            provenance["conventional_to_primitive_col"],
        )
        assert standardization["primitive_multiplicity"] == 4
        assert standardization["conventional_relation_verified"] is True
        assert standardization["primitive_relation_verified"] is True
        assert standardization["primitive_composition_verified"] is True
        assert standardization["primitive_volume_verified"] is True
        assert len(primitive) * 4 == len(conventional)
        assert abs(np.linalg.det(conventional.cell.array)) / abs(
            np.linalg.det(primitive.cell.array)
        ) == pytest.approx(4.0, abs=1e-12)


def test_input_and_exported_atoms_are_independently_owned() -> None:
    source = tutorial_structure("lif")
    material = Material.from_ase(source)
    identity = material.scientific_id
    original = material.to_ase()
    conventional_positions = material.conventional_atoms().positions.copy()
    primitive_cell = material.primitive_atoms().cell.array.copy()

    source.positions[0, 0] += 0.25
    exported = material.to_ase()
    exported.positions[1, 1] += 0.5
    exported.cell[0, 0] += 0.75
    exported.numbers[0] = 11
    exported.pbc[0] = False
    exported.info["calm_tutorial_name"] = "mutated"
    conventional = material.conventional_atoms()
    conventional.positions[0, 0] += 9.0
    conventional_again = material.conventional_atoms()
    np.testing.assert_array_equal(
        conventional_again.positions, conventional_positions
    )
    primitive = material.primitive_atoms()
    primitive.cell[0, 0] += 3.0
    primitive_again = material.primitive_atoms()
    np.testing.assert_array_equal(
        primitive_again.cell.array, primitive_cell
    )
    standardization = material.standardization
    standardization["transformation_matrix_input_from_standardized"][0][0] = 999
    assert material.standardization["transformation_matrix_input_from_standardized"][0][0] != 999

    fresh = material.to_ase()
    np.testing.assert_array_equal(fresh.positions, original.positions)
    np.testing.assert_array_equal(fresh.cell.array, original.cell.array)
    np.testing.assert_array_equal(fresh.numbers, original.numbers)
    np.testing.assert_array_equal(fresh.pbc, original.pbc)
    assert fresh.info["calm_tutorial_name"] == "lif"
    assert material.scientific_id == identity


def test_material_identity_is_exact_ordered_geometry_identity() -> None:
    atoms = tutorial_structure("lif")
    first = Material.from_ase(atoms)
    repeat = Material.from_ase(atoms.copy())
    assert first.scientific_id == repeat.scientific_id
    assert first is not repeat

    changed_position = atoms.copy()
    changed_position.positions[0, 0] += 1e-8
    assert Material.from_ase(changed_position).scientific_id != first.scientific_id

    translated_position = atoms.copy()
    translated_position.positions[0, 0] += atoms.cell[0, 0]
    assert Material.from_ase(translated_position).scientific_id != first.scientific_id

    changed_cell = atoms.copy()
    changed_cell.cell[0, 0] += 1e-6
    assert Material.from_ase(changed_cell).scientific_id != first.scientific_id

    reordered = atoms[np.arange(len(atoms))[::-1]]
    assert Material.from_ase(reordered).scientific_id != first.scientific_id


@pytest.mark.parametrize(
    "atoms",
    [
        object(),
        Atoms(),
        Atoms("H", positions=[[0, 0, 0]], cell=[0, 1, 1], pbc=True),
        Atoms("H", positions=[[np.nan, 0, 0]], cell=[1, 1, 1], pbc=True),
        Atoms("H", positions=[[0, 0, 0]], cell=[1, 1, 1], pbc=(True, True, False)),
        Atoms(numbers=[119], positions=[[0, 0, 0]], cell=[4, 4, 4], pbc=True),
    ],
)
def test_invalid_bulk_inputs_are_rejected(atoms: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        Material.from_ase(atoms)  # type: ignore[arg-type]


def test_unsupported_ase_state_fails_closed() -> None:
    with_array = tutorial_structure("lif")
    with_array.new_array("magmoms", np.zeros(len(with_array)))
    with pytest.raises(ValueError, match="per-atom arrays"):
        Material.from_ase(with_array)

    with_constraint = tutorial_structure("lif")
    with_constraint.set_constraint([0])
    with pytest.raises(ValueError, match="constraints"):
        Material.from_ase(with_constraint)

    with_info = tutorial_structure("lif")
    with_info.info["arbitrary_scientific_note"] = "unclassified"
    assert Material.from_ase(with_info).to_ase().info == with_info.info
    with_info.info["arbitrary_scientific_note"] = object()
    with pytest.raises(ValueError, match="Atoms.info.*arbitrary_scientific_note"):
        Material.from_ase(with_info)

    mixed_info_keys = tutorial_structure("lif")
    mixed_info_keys.info[1] = "unclassified"
    mixed_info_keys.info["another_unclassified"] = "value"
    with pytest.raises(ValueError, match="Atoms.info keys"):
        Material.from_ase(mixed_info_keys)


def test_asymmetric_nonorthogonal_ase_row_cell_is_retained_without_transpose() -> None:
    atoms = Atoms(
        numbers=[14],
        positions=[[0.3, 0.7, 1.1]],
        cell=[[3.1, 0.2, 0.0], [0.4, 4.3, 0.5], [0.1, 0.6, 5.2]],
        pbc=True,
    )
    material = Material.from_ase(atoms)
    exported = material.to_ase()
    np.testing.assert_array_equal(exported.cell.array, atoms.cell.array)
    np.testing.assert_array_equal(exported.positions, atoms.positions)
    assert material.conventional_atoms().pbc.all()
    assert material.primitive_atoms().pbc.all()


def test_material_owner_does_not_open_or_require_a_project() -> None:
    material = Material.from_ase(tutorial_structure("lif"))
    assert material.formula == "LiF"
    assert material.optimization is None
    assert material.to_ase().pbc.all()


def test_material_representation_shows_useful_bulk_state() -> None:
    material = Material.from_ase(tutorial_structure("lif"))
    rendered = repr(material)
    assert "Material(" in rendered
    assert "formula='LiF'" in rendered
    assert "atoms=8" in rendered
    assert "scientific_id='science:material:v1:" in rendered


def test_identity_schema_uses_frozen_material_snapshot_envelope() -> None:
    material = Material.from_ase(tutorial_structure("lif"))
    assert material.scientific_id.startswith("science:material:v1:")
    assert len(material.scientific_id.rsplit(":", 1)[1]) == 64


def test_nontrivial_material_payload_digest_golden_vector() -> None:
    """Freeze the independently reviewed LiF owner payload digest."""

    from calm.bulk.material import _material_identity_payload
    from calm.keys._canonical_v2 import (
        CanonicalIdentityDomain,
        canonical_identity_digest_v2,
    )

    record = _fixture("lif")
    provenance = record["standardization"]

    def structure(state: dict) -> Atoms:
        return Atoms(
            numbers=state["atomic_numbers"],
            positions=state["cartesian_positions_A"],
            cell=state["cell_ASE_rows_A"],
            pbc=state["pbc"],
        )

    transforms = {
        "angle_tolerance": provenance["angle_tolerance_deg"],
        "no_idealize": provenance["no_idealize"],
        "symprec": provenance["symprec_A"],
        "spglib_version": provenance["spglib_version"],
        "transformation_matrix_input_from_standardized": provenance[
            "transformation_matrix_input_from_standardized"
        ],
        "origin_shift_standardized_frac": provenance[
            "origin_shift_standardized_frac"
        ],
        "rigid_rotation_standardized_cart": provenance[
            "rigid_rotation_standardized_cart"
        ],
        "conventional_to_primitive_col": provenance[
            "conventional_to_primitive_col"
        ],
    }
    payload = _material_identity_payload(
        structure(record),
        structure(provenance["conventional"]),
        structure(provenance["primitive"]),
        transforms,
    )
    envelope = {
        "schema": "calm.scientific_snapshot",
        "version": 1,
        "kind": "material",
        "payload": payload,
    }
    digest = canonical_identity_digest_v2(
        envelope,
        domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
    )
    assert digest == "37a6ec6bbbe10eb4bbbe4b3688272f19dc2cc79ea95cc776da312f116bf21dab"


def test_minimal_cu_identity_payload_golden_vector() -> None:
    """Freeze one independently reviewed owner-payload digest input."""

    from calm.bulk.material import _material_identity_payload
    from calm.keys._canonical_v2 import (
        CanonicalIdentityDomain,
        canonical_identity_digest_v2,
    )
    from calm.bulk.provenance import BulkCanonicalizationTransforms

    atoms = Atoms("Cu", positions=[[0.0, 0.0, 0.0]], cell=np.eye(3) * 4.0, pbc=True)
    transforms = BulkCanonicalizationTransforms(
        schema_version=3,
        basis="column",
        symprec=1e-5,
        no_idealize=False,
        transformation_matrix_input_from_standardized=np.eye(3),
        origin_shift_standardized_frac=np.zeros(3),
        rigid_rotation_standardized_cart=np.eye(3),
        conventional_to_primitive_col=np.eye(3),
        conventional_relation_verified=True,
        primitive_relation_verified=True,
        conventional_max_abs_residual=0.0,
        primitive_max_abs_residual=0.0,
        conventional_relative_residual=0.0,
        primitive_relative_residual=0.0,
        primitive_multiplicity=1,
        primitive_volume_ratio=1.0,
        primitive_composition_verified=True,
        primitive_volume_verified=True,
        angle_tolerance=-1.0,
        spglib_version="2.8.0",
    )
    payload = _material_identity_payload(
        atoms, atoms.copy(), atoms.copy(), transforms.to_dict()
    )
    envelope = {
        "schema": "calm.scientific_snapshot",
        "version": 1,
        "kind": "material",
        "payload": payload,
    }
    digest = canonical_identity_digest_v2(
        envelope,
        domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
    )
    assert digest == "f4a4672480850010d69f66fc00766039322eb0dbefb3a12e42a35563d86bfba0"
