"""Analytical and hand-counted controls for public structural descriptors."""

from collections import Counter
import json
import numpy as np
import pytest
from ase import Atoms

import calm
from calm.structure.descriptors import surface_data


def test_material_cell_mass_density_symmetry_and_frame():
    atoms = Atoms(
        "Cu4",
        scaled_positions=[[0, 0, 0], [0, 0.5, 0.5], [0.5, 0, 0.5], [0.5, 0.5, 0]],
        cell=np.eye(3) * 4.0,
        pbc=True,
    )
    atoms.set_masses([64.0] * 4)
    mat = calm.Material.from_ase(atoms)
    row = mat.characterize()
    assert row["composition"] == {"Cu": 4} and row["reduced_formula"] == "Cu"
    assert row["n_formula_units"] == row["n_atoms"] == 4
    assert row["cell_volume_A3"] == 64.0
    assert row["volume_per_formula_unit_A3"] == row["volume_per_atom_A3"] == 16.0
    assert row["total_mass_amu"] == 256
    assert row["mass_density_g_cm3"] == pytest.approx(4 * 1.66053906660, abs=5e-9)
    assert row["units"]["mass_density_g_cm3"] == "g/cm³"
    assert row["spacegroup_number"] == 225 and row["crystal_system"] == "cubic"
    assert row["spacegroup_symbol"] == "Fm-3m"
    assert row["source_state"] == "unoptimized"
    assert row["alpha_deg"] == row["gamma_deg"] == row["beta_deg"] == 90
    primitive = mat.characterize(frame="primitive")
    assert primitive["cell_volume_A3"] == 16 and primitive["n_atoms"] == 1
    assert primitive["total_mass_amu"] == 64 and primitive["alpha_deg"] == 60
    assert mat.characterize(frame="conventional")["n_atoms"] == 4
    row["composition"].clear()
    assert mat.characterize()["composition"] == {"Cu": 4}
    with pytest.raises(ValueError, match="frame"):
        mat.characterize(frame="guess")


def test_stoichiometric_and_li_rich_cells():
    parent = calm.tutorial_structure("lif")
    slab = calm.generate_surfaces(parent, miller=(1, 0, 0), layers=4, vacuum=8).one()
    row = slab.characterize()
    assert row["composition"] == row["parent_composition"] == {"F": 4, "Li": 4}
    assert row["bulk_composition_compatible"] and row["bulk_formula_units"] == 4
    assert row["symmetric_termination"] and row["excess_composition"] == {}
    assert not row["requires_chemical_potential_reservoir"]
    assert row["vacuum_A"] == pytest.approx(16, abs=1e-8)
    rich = Atoms(
        "LiFLi",
        positions=[[0, 0, 2], [0, 1, 4], [1, 0, 6]],
        cell=[[3, 0, 0], [1, 2, 0], [1, 0, 12]],
        pbc=[True, True, False],
    )
    data = surface_data(rich, parent, (1, 0, 0), "Li", "Li", 0, 3)
    assert data["bulk_formula_units"] is None
    assert data["max_complete_bulk_formula_units"] == 1
    assert data["excess_composition"] == {"Li": 1}
    assert data["requires_chemical_potential_reservoir"]
    assert data["missing_reasons"]["bulk_formula_units"] == data["reservoir_reason"]
    assert data["area_A2"] == 6 and data["cell_height_A"] == 12
    assert data["slab_thickness_A"] == 4 and data["vacuum_A"] == 8


@pytest.fixture(scope="module")
def faces():
    a, b = [
        calm.generate_surfaces(calm.tutorial_structure(key), miller=(1, 0, 0), layers=4)
        for key in ("lif", "li2o")
    ]
    return a.one(), b


def test_opposite_terminations_keep_collection_order_and_projected_height(faces):
    _, surfaces = faces
    rows = surfaces.characterize()
    assert [
        (r["termination_top"], r["termination_bottom"], r["termination_shift"])
        for r in rows
    ] == [("O", "Li₂", 0), ("Li₂", "O", 1)]
    assert [r["symmetric_termination"] for r in rows] == [False, False]
    for slab, row in zip(surfaces, rows, strict=True):
        atoms = slab.to_ase()
        area = np.linalg.norm(np.cross(*atoms.cell.array[:2]))
        span = np.ptp(atoms.positions[:, 2])
        assert row["area_A2"] == pytest.approx(area, abs=5e-9)
        assert row["slab_thickness_A"] == pytest.approx(span, abs=5e-9)
        assert row["vacuum_A"] == pytest.approx(atoms.cell[2, 2] - span, abs=5e-9)
    assert surfaces[::-1].characterize() == rows[::-1]
    assert json.loads(json.dumps(rows)) == rows


@pytest.fixture(scope="module")
def interface(faces):
    a, collection = faces
    b = collection.one(termination_bottom="O")
    search = calm.search_interfaces(
        a, b, max_supercell_index=10, max_principal_strain=0.15, max_candidates=1
    )
    return search[0].build(gap=1.6, periodic_gap=2.1, translation=(1.25, -0.25))


def test_ordered_contacts_current_geometry_and_build_evidence(interface):
    d = interface.characterize()
    assert d["contacts"] == (("LiF", "O"), ("Li₂", "LiF"))
    assert (d["gap_A"], d["periodic_gap_A"]) == (1.6, 2.1)
    assert (d["registry_u"], d["registry_v"]) == (0.25, 0.75)
    atoms = interface.to_ase()
    lower, upper = [
        atoms.positions[side, 2]
        for side in (interface.side_a_indices, interface.side_b_indices)
    ]
    expected = np.ptp(lower) + np.ptp(upper) + 1.6 + 2.1
    assert d["cell_height_A"] == pytest.approx(expected, abs=5e-9)
    assert d["composition"] == dict(Counter(atoms.get_chemical_symbols()))
    assert d["composition_a"] == {"Li": 20, "F": 20}
    assert d["composition_b"] == {"Li": 32, "O": 16}
    for side in ("a", "b"):
        deformation = interface.strain_state["F_" + side.upper()][:2, :2]
        rms = np.sqrt(
            np.mean(np.log(np.linalg.svd(deformation, compute_uv=False)) ** 2)
        )
        assert d[f"strain_{side}_rms"] == pytest.approx(rms, abs=1e-12)
    assert "vacuum_A" not in d
    assert d["source_state"] == "built"


def test_query_table_and_selection_agree(tmp_path, interface, faces, monkeypatch):
    pytest.importorskip("sqlalchemy")
    from calm.project.storage import codecs
    from calm.structure.descriptors import FIELDS

    a, surfaces = faces
    with calm.open_project(tmp_path) as p:
        p.save(interface, name="built")
        p.save(surfaces, name="opposites")
        p.save(a, name="lif")
        for family in ("materials", "surfaces", "structures"):
            view = getattr(p, family)()
            for entry in view.page():
                expected = p.load(entry).characterize()
                for key in FIELDS[family]:
                    assert entry.details[key] == expected[key], key
                assert entry.details["composition"] == expected["composition"]
        query = (
            p.structures()
            .where("gap_A", ">=", 1.6, unit="Å")
            .where("strain_a_rms", "<", 1, unit="%")
            .where("termination_b_top", "==", "Li₂")
        )
        p.save(query, name="matches")
        p.create_selection("set", query)
    with calm.open_project(tmp_path, read_only=True) as p:

        def forbidden(*args, **kwargs):
            pytest.fail("inventory characterization rebuilt a stored graph")

        monkeypatch.setattr(codecs, "decode_stored_record", forbidden)
        materials = (
            p.materials()
            .where("crystal_system", "==", "cubic")
            .order_by("cell_volume_A3")
            .page()
        )
        assert len(materials) == 2 and all(
            r.details["spacegroup_number"] == 225 for r in materials
        )
        assert p.materials().where("cell_volume_A3", ">", 0, unit="Å³").count() == 2
        with pytest.raises(ValueError, match="unit"):
            p.surfaces().where("area_A2", ">", 0, unit="Å")
        selected = (
            p.surfaces()
            .where("symmetric_termination", "==", False)
            .order_by("termination_shift")
            .page()
        )
        assert [row["termination_top"] for row in selected.to_rows()] == ["O", "Li₂"]
        assert p.surfaces().where("bulk_formula_units", "is_present").count() == 3
        assert (
            p.surfaces()
            .where("requires_chemical_potential_reservoir", "==", False)
            .count()
            == 3
        )
        expected = interface.characterize()
        for name in ("matches", "set"):
            (saved,) = p.load(name).page().to_rows()
            for key in (
                "area_A2",
                "cell_height_A",
                "strain_a_rms",
                "periodic_gap_A",
                "contacts",
                "composition",
            ):
                assert saved[key] == expected[key]


def test_excluded_mass_is_unavailable_in_derived_frame():
    atoms = calm.tutorial_structure("cu")
    atoms.set_masses([64.0] * len(atoms))
    material = calm.Material.from_ase(atoms, property_policy="original_only")
    assert material.characterize()["total_mass_amu"] == 64 * len(atoms)
    for frame in ("conventional", "primitive"):
        data = material.characterize(frame=frame)
        for key in ("total_mass_amu", "mass_density_g_cm3"):
            assert data[key] is None
            assert "source frame" in data["missing_reasons"][key]


def test_missing_bulk_reference_through_saved_selection(tmp_path, faces):
    pytest.importorskip("sqlalchemy")
    slab, _ = faces
    # Synthetic composition control. Remove one interior F without touching
    # the contact planes or the stored generation transform.
    atoms = slab.to_ase()
    interior = [
        atom.index
        for atom in atoms
        if atom.symbol == "F"
        and atoms.positions[:, 2].min() + 0.1
        < atom.z
        < atoms.positions[:, 2].max() - 0.1
    ]
    del atoms[interior[0]]
    termination = {
        name: getattr(slab, name)
        for name in (
            "termination_top",
            "termination_bottom",
            "termination_shift",
            "termination_identity",
            "termination_top_identity",
            "termination_bottom_identity",
            "termination_pair_identity",
        )
    }
    termination["cut_fractional"] = slab._identity_payload["termination"][
        "cut_fractional"
    ]
    rich = calm.Surface._from_generated(
        material=slab.material,
        atoms=atoms,
        miller=slab.miller,
        layers=slab.layers,
        vacuum_per_side=slab.vacuum_per_side,
        size_mode=slab.generation["size_mode"],
        requested_layers=slab.layers,
        target_thickness=None,
        requested_miller=slab.miller,
        termination=termination,
        generation_common=slab.generation,
    )
    with calm.open_project(tmp_path) as p:
        p.save(slab, name="complete")
        p.save(rich, name="rich")
        view = p.surfaces().where("bulk_formula_units", "is_missing")
        assert view.where("reservoir_status", "==", "required").count() == 1
        p.create_selection("excess", view)
    with calm.open_project(tmp_path, read_only=True) as p:
        (row,) = p.load("excess").page().to_rows()
        assert row["bulk_formula_units"] is None
        assert row["excess_composition"] == {"Li": 1}
        assert row["max_complete_bulk_formula_units"] == 3
        assert (
            row["missing_reasons"] == p.load("rich").characterize()["missing_reasons"]
        )


def test_relaxed_construction_provenance_and_scalar_queries(tmp_path, monkeypatch):
    pytest.importorskip("sqlalchemy")
    from calm.project.storage import characterization

    a, b = [
        calm.generate_surfaces(
            calm.tutorial_structure(key), miller=(1, 0, 0), layers=2
        ).one()
        for key in ("cu", "ni")
    ]
    built = calm.search_interfaces(
        a, b, max_supercell_index=1, max_principal_strain=0.1
    )[0].build(gap=1.8, translation=(0.125, 0.25))
    potential = calm.Potential("ase", "EMT")
    result = calm.relax_interface(built, potential=potential, steps=2, fmax=0.5)
    terminal = result.terminal_interface
    data = terminal.characterize()
    assert data["source_state"] == "relaxed"
    assert data["cell_height_A"] == pytest.approx(
        terminal.to_ase().cell[2, 2], abs=5e-9
    )
    assert data["provenance"]["gaps"] == "construction"
    with calm.open_project(tmp_path, potential=potential) as p:
        p.save(result, name="relaxation")
    with calm.open_project(tmp_path, read_only=True) as p:
        query = p.structures(stage="relaxed").where("gap_A", "==", 1.8)
        (row,) = query.page().to_rows()
        for key in (
            "gap_A",
            "periodic_gap_A",
            "registry_u",
            "strain_a_rms",
            "cell_height_A",
            "definitions",
            "units",
            "provenance",
        ):
            assert row[key] == data[key]

        def unexpected_decode(*args):
            pytest.fail("Stored scalar queries should read no atomic coordinates")

        monkeypatch.setattr(characterization, "describe", unexpected_decode)
        for key in (
            "gap_A",
            "periodic_gap_A",
            "registry_u",
            "registry_v",
            "alpha",
            "strain_a_rms",
            "strain_b_rms",
            "termination_a_bottom",
            "termination_b_top",
        ):
            assert query.where(key, "==", data[key]).count() == 1, key
        assert p.materials().where("crystal_system", "==", "cubic").count() == 2
