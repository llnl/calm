"""Check scientific results and exact lineage from the shipped executables."""

import csv
import json
from shutil import copyfile
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from ase.io import read

import calm
from engineering.qualification.run_numbered_examples import TRACKS

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples"


def test_example_inventory_is_exact():
    for directory, scripts in TRACKS.items():
        shipped = [p.stem for p in (EXAMPLES / directory).glob("[!_]*.py")]
        assert sorted(shipped) == list(scripts)


def _rows(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _assert_initial_contacts(interface, gap, *, inside, across_boundary):
    """Check the outermost planes and their normal separations before relaxation."""
    atoms = interface.to_ase()
    assert atoms.pbc.all()
    a, b, c = atoms.cell
    normal = np.cross(a, b)
    normal /= np.linalg.norm(normal)
    heights = atoms.positions @ normal
    symbols = np.array(atoms.get_chemical_symbols())

    def species_at(height):
        return set(symbols[np.isclose(heights, height, rtol=0, atol=1e-8)])

    lower = heights[interface.side_a_indices]
    upper = heights[interface.side_b_indices]
    assert (species_at(lower.max()), species_at(upper.min())) == inside
    assert (species_at(upper.max()), species_at(lower.min())) == across_boundary
    gaps = [upper.min() - lower.max(), c @ normal + lower.min() - upper.max()]
    np.testing.assert_allclose(gaps, [gap, gap], rtol=0, atol=1e-10)


@pytest.fixture(scope="module")
def workflow(tmp_path_factory):
    root = tmp_path_factory.mktemp("canonical-examples")
    copyfile(EXAMPLES / "recipes/_support.py", root / "_support.py")
    for script in ("ionic_interface", "compare_ionic_matches", "scan_partition"):
        copyfile(EXAMPLES / "recipes" / f"{script}.py", root / f"{script}.py")
        result = subprocess.run([sys.executable, f"{script}.py"], cwd=root,
                                capture_output=True, text=True, timeout=300)
        assert result.returncode == 0, result.stdout + result.stderr
    return root / "outputs"


def test_first_interface_preserves_selected_geometry(workflow):
    root = workflow / "first-interface"
    with calm.open_project(root / "first-interface.calm") as project:
        search = project.load("lif-li2o-100")
        built = project.load("first-interface_0000")
    assert search.complete and search.verify_identity()
    assert search.surface_a.termination_top == "LiF" and search.surface_a.termination_shift == 0
    assert search.surface_b.termination_bottom == "O" and search.surface_b.termination_shift == 1
    assert search.surface_a.miller == search.surface_b.miller == (1, 0, 0)
    assert built.candidate.occurrence_id == search.top(1)[0].occurrence_id
    assert (built.candidate.k_a, built.candidate.k_b) == (5, 4)
    assert built.n_atoms == 5 * 8 + 4 * 12
    assert built.translation == (0.0, 0.0)
    assert built.stage == "built" and built.alpha == 0.5 and built.gap == 1.5
    _assert_initial_contacts(
        built, 1.5, inside=({"Li", "F"}, {"O"}), across_boundary=({"Li"}, {"Li", "F"})
    )
    out = root
    summary = json.loads((out / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["interface"] == built.scientific_id
    assert summary["interface_stage"] == built.stage
    row, = _rows(out / "interfaces.csv")
    assert row["scientific_id"] == built.scientific_id
    assert int(row["n_atoms"]) == built.n_atoms
    assert float(row["area_A2"]) == built.area_A2
    _check_poscar(out / "first-interface_0000.vasp", built)


def _check_poscar(path, built):
    atoms = read(path)
    member, = json.loads(path.with_suffix(".vasp.json").read_text())["members"]
    assert member["scientific_id"] == built.scientific_id
    assert member["occurrence_id"] == built.candidate.occurrence_id
    original = built.to_ase()
    symbols = original.get_chemical_symbols()
    order = sorted(range(len(original)), key=symbols.__getitem__)
    assert member["output_to_source"] == order
    np.testing.assert_array_equal(atoms.numbers, original.numbers[order])
    np.testing.assert_allclose(atoms.cell.array, original.cell.array, rtol=0, atol=1e-12)
    np.testing.assert_allclose(atoms.positions, original.positions[order], rtol=0, atol=1e-12)


def test_candidate_tables_preserve_search_pareto_membership_and_rank(workflow):
    root = workflow / "compare-candidates"
    with calm.open_project(root / "compare-candidates.calm") as project:
        name = "lif-li2o-candidate-comparison"
        search = project.load(name)
        query = project.candidates(search=name).order_by("rank")
        rows = query.to_rows(columns=["occurrence_id", "supercell_a", "supercell_b", "principal_strains"])
        assert len(rows) == 429
        for row, match in zip(rows, search, strict=True):
            assert row == dict(occurrence_id=match.occurrence_id, supercell_a=match.supercell_a.tolist(),
                               supercell_b=match.supercell_b.tolist(), principal_strains=match.principal_strains.tolist())
        affordable = query.where("strain", "<=", .08)
        assert affordable.count() == 52
        selected = affordable.where("is_pareto", "==", True).limit(5)
        fields = ["occurrence_id", "selection_scope", "selection_population_id", "selection_population_size",
                  "selection_policy", "selection_policy_version"]
        reference = search.pareto.where(max_principal_strain=(None, .08)).top(5, by="rank").to_rows()
        projected = selected.to_rows(columns=fields)
        assert projected == [{k: row[k] for k in fields} for row in reference]
        first, second, _ = selected.page()
        frozen = project.create_selection("repeated", [second, first, second])
        assert frozen.to_rows(columns=fields) == [projected[1], projected[0], projected[1]]
    assert search.complete and search.verify_identity()
    assert search.surface_b.termination_bottom == "O" and search.surface_b.termination_shift == 1
    front = search.candidates.pareto(scope="search")
    limited = front.where(max_principal_strain=(None, 0.08))
    shortlist = limited.top(5, by="score")
    assert (len(search), len(front), len(shortlist)) == (429, 4, 3)
    assert [match.rank for match in shortlist] == [0, 1, 2]
    assert [match.n_atoms_estimate for match in shortlist] == [88, 224, 224]
    assert len({match.occurrence_id for match in shortlist}) == 3
    built = shortlist[0].build(alpha=0.5, gap=1.5)
    _check_poscar(root / "selected.vasp", built)
    assert calm.verify_export(root / "selected.vasp", source=built)
    for name, selected in (("all", search.candidates), ("pareto", front), ("shortlist", shortlist)):
        rows = _rows(root / f"candidates-{name}.csv")
        assert [row["occurrence_id"] for row in rows] == [candidate.occurrence_id for candidate in selected]
        for row, candidate in zip(rows, selected, strict=True):
            assert float(row["score"]) == candidate.score
            assert float(row["d_cell"]) == candidate.d_cell
            assert float(row["max_principal_strain"]) == candidate.max_principal_strain
            assert int(row["n_atoms_estimate"]) == candidate.n_atoms_estimate
            if name != "all":
                assert row["selection_scope"] == "search"
                assert int(row["selection_population_size"]) == search.n_admitted


def test_energetics_tables_match_exact_relaxation_and_references(workflow):
    root = workflow / "refine-relax-evaluate"
    with calm.open_project(root / "refine-relax-evaluate.calm") as project:
        assert (project.potential.family, project.potential.model) == ("ase", "EMT")
        search = project.load("cu-ni-100-emt")
        strain, registry, relaxed, adhesion = (project.load(name) for name in ("strain", "registry", "relaxation", "adhesion"))
    assert search.pareto[0].occurrence_id == strain.source_interface.candidate.occurrence_id
    assert strain.status == registry.status == "completed"
    assert [point.alpha for point in strain.points] == [0.0, 0.5, 1.0]
    assert strain.best_interface.alpha == min(strain.points, key=lambda point: point.objective_value).alpha
    assert registry.best_translation == registry.best_interface.translation
    for interface in (strain.source_interface, strain.best_interface, relaxed.input_interface):
        _assert_initial_contacts(
            interface, 2.4, inside=({"Cu"}, {"Ni"}), across_boundary=({"Ni"}, {"Cu"})
        )
    assert strain.best_interface.scientific_id == registry.source_interface.scientific_id
    assert registry.best_interface.scientific_id == relaxed.input_interface.scientific_id
    assert relaxed.interface.scientific_id == adhesion.energy.interface.scientific_id
    assert relaxed.converged and not relaxed.settings.relax_cell
    assert relaxed.max_force_eV_per_A <= relaxed.settings.fmax
    assert relaxed.optimizer_residual_eV_per_A <= relaxed.settings.fmax
    deformation = relaxed.interface.history[-1]["relaxation_deformation"]
    np.testing.assert_allclose(deformation["F_relaxation_interface"], np.eye(3), atol=1e-12, rtol=0)
    uid = relaxed.calculator_evidence["calculator_uid"]
    assert adhesion.energy.calculator_evidence["calculator_uid"] == uid
    assert adhesion.references.calculator_evidence["calculator_uid"] == uid
    refs = adhesion.references.references
    assert adhesion.references.compatibility["reference_vacuum_A"] == 8.0
    assert [ref.vacuum_padding_A for ref in refs] == [8.0, 8.0]
    assert all(ref.convergence_evidence["converged"] for ref in refs)
    assert adhesion.convention.formula == "work_of_adhesion_relaxed_surfaces" and adhesion.n_interfaces == 2
    expected = (sum(ref.total_energy_eV for ref in refs) - adhesion.energy.total_energy_eV) / (2 * relaxed.interface.area_A2)
    assert adhesion.value_eV_per_A2 == pytest.approx(expected, rel=0, abs=1e-12)
    out = root
    trials = _rows(out / "refinement-registry.csv")
    assert len(trials) == 17  # Starting position and 16 proposals.
    best = min(trials, key=lambda row: float(row["objective_value"]))
    np.testing.assert_allclose(json.loads(best["translation"]), registry.best_translation, rtol=0, atol=1e-8)
    result, = _rows(out / "relaxation-results.csv")
    assert result["converged"] == "True" and int(result["n_steps"]) == relaxed.n_steps
    assert float(result["max_force_eV_per_A"]) == relaxed.max_force_eV_per_A
    raw, = _rows(out / "raw-energies.csv")
    assert raw["interface_id"] == relaxed.interface.scientific_id
    assert float(raw["total_energy_eV"]) == adhesion.energy.total_energy_eV
    assert [(row["side"], float(row["total_energy_eV"])) for row in _rows(out / "reference-energies.csv")] == [
        (ref.side, ref.total_energy_eV) for ref in refs]
    derived, = _rows(out / "work-of-adhesion.csv")
    assert float(derived["value_J_per_m2"]) == adhesion.value_J_per_m2


def test_poscar_readback_checks_site_mapping_and_identity(workflow, tmp_path):
    from shutil import copytree

    for name in ("_support.py", "validate_poscar.py"):
        copyfile(EXAMPLES / "recipes" / name, tmp_path / name)

    def verify(error=None):
        result = subprocess.run([sys.executable, "validate_poscar.py"], cwd=tmp_path,
                                capture_output=True, text=True, timeout=90)
        if error is None:
            assert result.returncode == 0, result.stderr
            assert "positions for 88 atoms" in result.stdout
        else:
            assert result.returncode != 0 and error in result.stderr, result.stderr
            assert "Traceback" not in result.stderr

    verify("python ionic_interface.py")
    root = copytree(workflow / "first-interface", tmp_path / "outputs/first-interface")
    poscar = root / "first-interface_0000.vasp"
    companion = root / "first-interface_0000.vasp.json"
    original = companion.read_bytes()
    member, = json.loads(original)["members"]
    order = member["output_to_source"]
    assert sorted(order) == list(range(88)) and order != sorted(order)
    verify()
    assert companion.read_bytes() == original
    for key in ("scientific_id", "occurrence_id"):
        data = json.loads(original)
        data["members"][0][key] = "another-id"
        companion.write_text(json.dumps(data))
        verify("different geometry or search occurrence")

    # Exchanging two atoms of the same element passes the species check alone.
    data = json.loads(original)
    order = data["members"][0]["output_to_source"]
    assert member["species"][0] == member["species"][1]
    order[0], order[1] = order[1], order[0]
    companion.write_text(json.dumps(data))
    verify("output_to_source differs from the expected site permutation")
    companion.write_bytes(original)
    with calm.open_project(root / "first-interface.calm", read_only=True) as project:
        source = project.load("first-interface_0000")
    assert calm.verify_export(poscar, source=source)
    from hashlib import sha256

    lines = poscar.read_bytes().splitlines(keepends=True)
    lines[-88], lines[-87] = lines[-87], lines[-88]
    poscar.write_bytes(b"".join(lines))
    data = calm.read_export_metadata(companion)
    data["members"][0]["sha256"] = sha256(poscar.read_bytes()).hexdigest()
    companion.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="positions"):
        calm.verify_export(poscar, source=source)
    poscar.write_bytes(poscar.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="checksum"):
        calm.verify_export(poscar, source=source)
    verify("checksum")
