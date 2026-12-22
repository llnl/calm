"""Q06 owner schema, ASE state policy, and frozen Interface identity vectors."""

from __future__ import annotations

import json
from pathlib import Path
import warnings

import numpy as np
import pytest
from ase import Atoms
from ase.constraints import FixAtoms

from calm.keys._canonical_v2 import (
    CanonicalIdentityDomain,
    canonical_identity_bytes_v2,
    canonical_identity_digest_v2,
)

from calm.interface.model import _interface_identity_envelope


REFERENCE = Path(__file__).resolve().parents[2] / "fixtures/interface/interface_identity_v1_vectors.json"


def _case(kind: str, *, position=(0.0, 0.0, 0.0), gap=1.5):
    if kind == "minimal":
        atoms = Atoms(
            numbers=[29], positions=[position], cell=np.eye(3) * 4.0, pbc=True
        )
        map_a = map_b = np.eye(2, dtype=np.int64)
        side_a = np.asarray([0], dtype=np.int64)
        side_b = np.asarray([], dtype=np.int64)
        rotation_a = rotation_b = np.eye(3)
        candidate_id, surface_a_id, surface_b_id = (
            "candidate:cu", "surface:cu-a", "surface:cu-b"
        )
        settings = {"alpha": 0.5, "gap": gap, "vacuum": 15.0, "translation": (0.0, 0.0)}
        deformation = None
    else:
        numbers = [3, 9, 3, 9, 3, 9]
        atoms = Atoms(
            numbers=numbers,
            positions=[
                [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0],
                [1.0, 1.0, 1.5], [2.0, 1.0, 1.5], [1.0, 2.0, 1.5],
            ],
            cell=[[4.0, 0.0, 0.0], [0.0, 4.0, 0.0], [0.0, 0.0, 16.5]],
            pbc=True,
        )
        atoms.positions[0] = position
        map_a = np.asarray([[2, -1], [1, 2]], dtype=np.int64)
        map_b = np.asarray([[-2, 0], [0, -2]], dtype=np.int64)
        side_a = np.asarray([0, 1, 2], dtype=np.int64)
        side_b = np.asarray([3, 4, 5], dtype=np.int64)
        cosine = float.fromhex("0x1.bb67ae8584cabp-1")
        sine = float.fromhex("0x1.fffffffffffffp-2")
        rotation_a = np.eye(3)
        rotation_b = np.asarray(
            [[cosine, -sine, 0.0],
             [sine, cosine, 0.0],
             [0.0, 0.0, 1.0]],
            dtype=np.float64,
        )
        candidate_id, surface_a_id, surface_b_id = (
            "science:candidate:v1:nontrivial", "science:surface:v1:A", "science:surface:v1:B"
        )
        settings = {"alpha": 0.25, "gap": gap, "vacuum": 12.0, "translation": (0.125, 0.75)}
        deformation = {
            "policy": "composed_slab_deformation",
            "version": 1,
            "lower": {
                "F_construction_slab": np.eye(3),
                "F_interface_slab": np.diag([1.01, 1.01, 1.0]),
                "F_total_slab": np.diag([1.01, 1.01, 1.0]),
            },
            "upper": {
                "F_construction_slab": np.eye(3),
                "F_interface_slab": np.diag([0.99, 0.99, 1.0]),
                "F_total_slab": np.diag([0.99, 0.99, 1.0]),
            },
        }
    return _interface_identity_envelope(
        candidate_id=candidate_id,
        surface_a_id=surface_a_id,
        surface_b_id=surface_b_id,
        settings=settings,
        supercell_a=map_a,
        supercell_b=map_b,
        rotation_a=rotation_a,
        rotation_b=rotation_b,
        atoms=atoms,
        side_a_indices=side_a,
        side_b_indices=side_b,
        strain={
            "strain_model_uid": "smodel:0.5" if kind == "minimal" else "smodel:0.25",
            "F_tot": np.eye(3) if kind == "minimal" else np.diag([1.02, 1.02, 1.0]),
            "F_A": np.eye(3) if kind == "minimal" else np.diag([1.01, 1.01, 1.0]),
            "F_B": np.eye(3) if kind == "minimal" else np.diag([0.99, 0.99, 1.0]),
            "E_A_rms": 0.0 if kind == "minimal" else 0.01,
            "E_B_rms": 0.0 if kind == "minimal" else 0.01,
        },
        deformation_accounting=deformation,
    )


@pytest.mark.parametrize("kind", ["minimal", "nontrivial"])
def test_interface_owner_identity_v1_frozen_bytes_and_digest(kind):
    expected = json.loads(REFERENCE.read_text(encoding="utf-8"))[kind]
    envelope = _case(kind)
    encoded = canonical_identity_bytes_v2(
        envelope, domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY
    )
    digest = canonical_identity_digest_v2(
        envelope, domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY
    )
    assert len(encoded) == expected["byte_length"]
    assert encoded.hex() == expected["canonical_bytes_hex"]
    assert digest == expected["sha256"]


def test_interface_identity_is_deterministic_and_geometry_sensitive():
    first = _case("nontrivial")
    repeated = _case("nontrivial")
    changed_position = _case("nontrivial", position=(0.125, 0.0, 0.0))
    changed_gap = _case("nontrivial", gap=1.6)
    changed_numbers = _case("nontrivial")
    changed_numbers["payload"]["geometry"]["atomic_numbers"][0] += 1
    changed_maps = _case("nontrivial")
    changed_maps["payload"]["correspondence"]["supercell_a"][0, 0] += 1
    def identity(value):
        return canonical_identity_digest_v2(
            value, domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY
        )
    assert identity(first) == identity(repeated)
    assert identity(first) != identity(changed_position)
    assert identity(first) != identity(changed_gap)
    assert identity(first) != identity(changed_numbers)
    assert identity(first) != identity(changed_maps)


def test_interface_identity_envelope_rejects_contradictory_metadata():
    envelope = _case("minimal")
    atoms = Atoms(numbers=[29], positions=[[0.0, 0.0, 0.0]], cell=np.eye(3) * 4, pbc=True)
    atoms.info["calm:slab_deformation_accounting"] = {"policy": "conflicting"}
    with pytest.raises(ValueError, match="deformation metadata is present"):
        _build_envelope_with_atoms(envelope, atoms)

    nontrivial = _case("nontrivial")
    atom_state = Atoms(
        numbers=[3, 9, 3, 9, 3, 9],
        positions=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [1, 1, 1.5], [2, 1, 1.5], [1, 2, 1.5]],
        cell=[[4, 0, 0], [0, 4, 0], [0, 0, 16.5]],
        pbc=True,
    )
    atom_state.info["calm:interface_construction"] = {
        "candidate_id": "wrong", "settings": {"alpha": 0.25, "gap": 1.5, "vacuum": 12.0, "translation": [0.125, 0.75]},
        "supercell_a_N_tot": [[2, -1], [1, 2]], "supercell_b_N_tot": [[-2, 0], [0, -2]],
        "rotation_a": np.eye(2).tolist(), "rotation_b": np.eye(2).tolist(),
    }
    with pytest.raises(ValueError, match="settings"):
        _build_envelope_with_atoms(nontrivial, atom_state)


def test_construction_v2_requires_periodic_two_contact_convention(candidate=None):
    if candidate is None:
        from calm.interface.search import search_interfaces
        from calm.interface.settings import SearchSettings
        from calm.slab.surface import generate_surfaces
        from calm.structure.tutorials import tutorial_structure

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            surfaces = [
                generate_surfaces(tutorial_structure(element), miller=(1, 0, 0), layers=2, vacuum=8.0).one()
                for element in ("cu", "ni")
            ]
        candidate = search_interfaces(
            *surfaces,
            settings=SearchSettings(
                max_principal_strain=0.05,
                max_atoms=100,
                max_supercell_index=2,
                max_candidates=1,
                surface_symmetry_mode="identity_only",
            ),
        ).best
    interface = candidate.build()
    atoms = interface.to_ase()
    construction = atoms.info["calm:interface_construction"]
    assert construction["schema"] == "calm.interface_construction.v2"
    assert construction["normal_contact_convention"] == "periodic_bicrystal_two_contacts"

    contradictory = atoms.copy()
    contradictory.info = dict(atoms.info)
    contradictory.info["calm:interface_construction"] = dict(construction)
    contradictory.info["calm:interface_construction"][
        "normal_contact_convention"
    ] = "legacy_external_vacuum"
    if "calm:slab_deformation_accounting" in contradictory.info:
        # This test targets the construction protocol mismatch only.
        envelope = _public_envelope(candidate, interface)
        contradictory.info.pop("calm:slab_deformation_accounting", None)
        contradictory.info["calm:interface_construction"][
            "deformation_accounting"
        ] = None
    with pytest.raises(ValueError, match="requires the two-contact"):
        _build_envelope_with_atoms(envelope, contradictory)

    downgraded = atoms.copy()
    downgraded.info = dict(atoms.info)
    downgraded_metadata = dict(construction)
    downgraded_metadata["schema"] = "calm.interface_construction.v1"
    downgraded_metadata.pop("normal_contact_convention")
    downgraded_settings = dict(downgraded_metadata["settings"])
    downgraded_settings["vacuum"] = downgraded_settings.pop("periodic_gap")
    downgraded_metadata["settings"] = downgraded_settings
    downgraded.info["calm:interface_construction"] = downgraded_metadata
    if "calm:slab_deformation_accounting" in downgraded.info:
        downgraded.info.pop("calm:slab_deformation_accounting", None)
        downgraded.info["calm:interface_construction"]["deformation_accounting"] = (
            None
        )
        downgraded.info["calm:interface_construction"][
            "supercell_b_N_tot"
        ] = np.asarray(construction["supercell_b_N_tot"], dtype=np.int64)
    with pytest.raises(ValueError, match="v1 uses legacy vacuum"):
        _build_envelope_with_atoms(envelope, downgraded)


def test_public_candidate_interface_uses_documented_identity_contract(candidates=None):
    if candidates is None:
        from calm.interface.search import search_interfaces
        from calm.interface.settings import SearchSettings
        from calm.slab.surface import generate_surfaces
        from calm.structure.tutorials import tutorial_structure

        surface_a = generate_surfaces(
            tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=15.0
        ).one(termination_top="LiF", termination_shift=0)
        surface_b = generate_surfaces(
            tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
        ).one(termination_bottom="O", termination_shift=1)
        candidates = search_interfaces(
            surface_a,
            surface_b,
            settings=SearchSettings(
                max_principal_strain=0.15,
                max_supercell_index=12,
                max_atoms=1000,
                max_candidates=500,
                mismatch_weight=0.5,
            ),
        )
    interface = candidates[0].build()
    candidate = candidates[0]
    expected_envelope = _public_envelope(candidate, interface)
    expected_id = "science:interface:v1:" + canonical_identity_digest_v2(
        expected_envelope, domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY
    )
    assert interface.scientific_id.startswith("science:interface:v1:")
    assert len(interface.scientific_id.rsplit(":", 1)[1]) == 64
    assert interface.to_ase().info["calm:interface_construction"]["candidate_id"] == candidates[0].scientific_id
    assert interface.scientific_id == expected_id


def _public_envelope(candidate, interface, atoms=None, reference_metadata=None):
    metadata = (
        interface.to_ase().info["calm:interface_construction"]
        if reference_metadata is None
        else reference_metadata
    )
    return _interface_identity_envelope(
        candidate_id=candidate.scientific_id,
        surface_a_id=candidate.surface_a.scientific_id,
        surface_b_id=candidate.surface_b.scientific_id,
        settings=interface.settings.to_dict(),
        supercell_a=candidate.supercell_a,
        supercell_b=candidate.supercell_b,
        rotation_a=np.block([
            [candidate.rotation_a, np.zeros((2, 1))],
            [np.zeros((1, 2)), np.ones((1, 1))],
        ]),
        rotation_b=np.block([
            [candidate.rotation_b, np.zeros((2, 1))],
            [np.zeros((1, 2)), np.ones((1, 1))],
        ]),
        atoms=interface.to_ase() if atoms is None else atoms,
        side_a_indices=interface.side_a_indices,
        side_b_indices=interface.side_b_indices,
        strain=interface.strain_state,
        deformation_accounting=metadata["deformation_accounting"],
    )


def test_public_identity_rejects_contradictory_metadata():
    from calm.interface.search import search_interfaces
    from calm.interface.settings import SearchSettings
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure

    surface_a = generate_surfaces(
        tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    surface_b = generate_surfaces(
        tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_bottom="O", termination_shift=1)
    candidates = search_interfaces(
        surface_a,
        surface_b,
        settings=SearchSettings(
            max_principal_strain=0.15,
            max_supercell_index=12,
            max_atoms=1000,
            max_candidates=500,
            mismatch_weight=0.5,
        ),
    )
    candidate = candidates[0]
    interface = candidate.build()
    original_metadata = interface.to_ase().info["calm:interface_construction"]
    detached = interface.to_ase()
    detached.info["calm:interface_construction"]["settings"]["strain_partition"] = "a"
    with pytest.raises(ValueError, match="partition"):
        _public_envelope(candidate, interface, detached, original_metadata)

    detached = interface.to_ase()
    detached.info["calm:interface_construction"]["strain"]["E_A_rms"] = 0.123
    with pytest.raises(ValueError, match="disagrees with Interface identity"):
        _public_envelope(candidate, interface, detached, original_metadata)

    detached = interface.to_ase()
    detached.info["calm:interface_construction"]["strain"]["F_A"] = [
        [1.0, 0.0], [0.0, 1.0]
    ]
    with pytest.raises(ValueError, match=r"shape \(3, 3\)"):
        _public_envelope(candidate, interface, detached, original_metadata)

    detached = interface.to_ase()
    detached.info["calm:interface_construction"]["supercell_a_N_tot"] = [
        [True, -1], [1, 2]
    ]
    with pytest.raises(ValueError, match="wrong exact type"):
        _public_envelope(candidate, interface, detached, original_metadata)

    detached = interface.to_ase()
    detached.info["calm:interface_construction"]["rotation_a"] = [
        [True, 0.0], [0.0, 1.0]
    ]
    with pytest.raises(ValueError, match="wrong exact type"):
        _public_envelope(candidate, interface, detached, original_metadata)

    detached = interface.to_ase()
    accounting_matrix = np.asarray(
        detached.info["calm:slab_deformation_accounting"]["lower"]["F_total_slab"]
    ).tolist()
    accounting_matrix[2][2] = True
    detached.info["calm:slab_deformation_accounting"]["lower"]["F_total_slab"] = accounting_matrix
    with pytest.raises(ValueError, match="wrong exact type"):
        _public_envelope(candidate, interface, detached, original_metadata)

    detached = interface.to_ase()
    detached.info["calm:slab_deformation_accounting"]["version"] = True
    with pytest.raises(ValueError, match="unsupported or not an exact non-boolean integer"):
        _public_envelope(candidate, interface, detached, original_metadata)

    detached = interface.to_ase()
    accounting_matrix = np.asarray(
        detached.info["calm:interface_construction"]["deformation_accounting"]["upper"]["F_total_slab"]
    ).tolist()
    accounting_matrix[2][2] = True
    detached.info["calm:interface_construction"]["deformation_accounting"]["upper"]["F_total_slab"] = accounting_matrix
    with pytest.raises(ValueError, match="wrong exact type"):
        _public_envelope(candidate, interface, detached, original_metadata)


def test_interface_identity_rejects_unsupported_ase_state():
    envelope = _case("minimal")
    atoms = Atoms(numbers=[29], positions=[[0.0, 0.0, 0.0]], cell=np.eye(3) * 4, pbc=True)
    atoms.new_array("tags", np.asarray([1]))
    with pytest.raises(ValueError, match="per-atom arrays"):
        _build_envelope_with_atoms(envelope, atoms)

    constrained = Atoms(numbers=[29], positions=[[0.0, 0.0, 0.0]], cell=np.eye(3) * 4, pbc=True)
    constrained.set_constraint(FixAtoms(indices=[0]))
    with pytest.raises(ValueError, match="constraints"):
        _build_envelope_with_atoms(envelope, constrained)

    unrecognized_info = Atoms(numbers=[29], positions=[[0.0, 0.0, 0.0]], cell=np.eye(3) * 4, pbc=True)
    unrecognized_info.info["user-object"] = {"object": object()}
    with pytest.raises(ValueError, match="Atoms.info keys"):
        _build_envelope_with_atoms(envelope, unrecognized_info)


def _build_envelope_with_atoms(envelope, atoms):
    payload = envelope["payload"]
    settings = payload["settings"]
    public_settings = {
        "alpha": settings["alpha"],
        "gap": settings["gap_A"],
        "translation": settings["translation_fractional_B"],
    }
    if "periodic_gap_A" in settings:
        public_settings["periodic_gap"] = settings["periodic_gap_A"]
    else:
        public_settings["vacuum"] = settings["vacuum_A"]
    return _interface_identity_envelope(
            candidate_id=payload["candidate_id"],
            surface_a_id=payload["surface_a_id"],
            surface_b_id=payload["surface_b_id"],
            settings=public_settings,
            supercell_a=np.eye(2, dtype=np.int64),
            supercell_b=np.eye(2, dtype=np.int64),
            rotation_a=np.eye(3), rotation_b=np.eye(3), atoms=atoms,
            side_a_indices=np.asarray([0]), side_b_indices=np.asarray([], dtype=np.int64),
            strain={"strain_model_uid": "model", "F_tot": np.eye(3), "F_A": np.eye(3), "F_B": np.eye(3), "E_A_rms": 0.0, "E_B_rms": 0.0},
            deformation_accounting=None,
        )


def test_periodic_identity_encodes_unequal_contacts_and_ordered_membership():
    """Specify the wire fields independently of the identity preparation helpers."""
    cell = np.diag([3., 4., 5.])
    positions = np.array([[0., 0., 1.], [.75, 3., 3.]])
    atoms = Atoms("CuNi", positions=positions, cell=cell, pbc=True)
    identity = np.eye(3)
    lattice = np.eye(2, dtype=np.int64)
    # Relabel the upper lattice by a quarter turn and undo it in Cartesian space.
    upper_map = np.array([[0, -1], [1, 0]], dtype=np.int64)
    upper_rotation = np.array([[0., 1., 0.], [-1., 0., 0.], [0., 0., 1.]])
    strain = dict(strain_model_uid="unstrained", F_tot=identity, F_A=identity,
                  F_B=identity, E_A_rms=0., E_B_rms=0.)
    inputs = dict(
        candidate_id="ab", surface_a_id="cu", surface_b_id="ni",
        settings=dict(alpha=.25, gap=2., periodic_gap=3., translation=(.25, .75)),
        atoms=atoms, side_a_indices=[0], side_b_indices=[1],
        supercell_a=lattice, supercell_b=upper_map, rotation_a=identity, rotation_b=upper_rotation,
        strain=strain, deformation_accounting=None,
    )
    expected = dict(
        schema="calm.scientific_snapshot", version=1, kind="interface",
        payload=dict(
            candidate_id="ab", surface_a_id="cu", surface_b_id="ni",
            stage="built", operation="candidate.build",
            settings=dict(alpha=np.float64(.25), gap_A=np.float64(2.), periodic_gap_A=np.float64(3.),
                          translation_fractional_B=(np.float64(.25), np.float64(.75))),
            correspondence=dict(supercell_a=lattice, supercell_b=upper_map,
                                rotation_a_cartesian=identity, rotation_b_cartesian=upper_rotation),
            geometry=dict(atomic_numbers=np.array([29, 28], dtype=np.int64),
                          cartesian_positions_A=positions, cell_ASE_rows_A=cell,
                          pbc=np.array([True, True, True])),
            membership=dict(side_a_indices=np.array([0], dtype=np.int64),
                            side_b_indices=np.array([1], dtype=np.int64)),
            strain=dict(model_id="unstrained", F_tot=identity, F_A=identity, F_B=identity,
                        E_A_rms=np.float64(0.), E_B_rms=np.float64(0.)),
            deformation_accounting=None,
        ),
    )
    domain = CanonicalIdentityDomain.SCIENTIFIC_IDENTITY
    expected_bytes = canonical_identity_bytes_v2(expected, domain=domain)
    assert canonical_identity_bytes_v2(_interface_identity_envelope(**inputs), domain=domain) == expected_bytes
    with pytest.raises(ValueError, match="exhaustively partition"):
        _interface_identity_envelope(**dict(inputs, side_b_indices=[0]))
    invalid_map = np.array([[2**63, 0], [0, 1]], dtype=np.uint64)
    with pytest.raises(ValueError, match="signed int64 range"):
        _interface_identity_envelope(**dict(inputs, supercell_b=invalid_map))
