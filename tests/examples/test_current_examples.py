"""Check scientific results and exact lineage from the shipped executables."""

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from ase.io import read

import calm
from calm.types import LearningSample
from engineering.qualification.run_numbered_examples import TUTORIALS

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples"


def test_example_inventory_is_exact():
    assert {path.name for path in EXAMPLES.glob("[0-9][0-9]_*.py")} == {
        "09_build_interface_dataset.py", "10_run_interface_campaign.py",
    }
    assert {path.stem for path in (EXAMPLES / "tutorials").glob("*.py") if not path.name.startswith("_")} == set(TUTORIALS)


def _rows(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture(scope="module")
def workflow(tmp_path_factory):
    root = tmp_path_factory.mktemp("canonical-examples")
    result = subprocess.run([sys.executable, str(ROOT / "engineering/qualification/run_numbered_examples.py"),
                             "--passes", "1", "--work-root", str(root)],
                            cwd=ROOT, capture_output=True, text=True, timeout=300, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    return root / "pass-1"


def test_first_interface_preserves_selected_geometry(workflow):
    root = workflow / "first_interface"
    with calm.open_project(root / "first-interface.calm") as project:
        search = project.load("lif-li2o-100")
        built = project.load("first-interface_0000")
    assert search.complete and search.verify_identity()
    assert search.surface_a.termination_top == "LiF" and search.surface_a.termination_shift == 0
    assert search.surface_b.termination_bottom == "O" and search.surface_b.termination_shift == 1
    assert search.surface_a.miller == search.surface_b.miller == (1, 0, 0)
    assert built.candidate.occurrence_id == search.top(1)[0].occurrence_id
    assert built.stage == "built" and built.alpha == 0.5 and built.gap == 1.5
    out = root / "outputs"
    row, = _rows(out / "interfaces.csv")
    assert row["scientific_id"] == built.scientific_id
    assert int(row["n_atoms"]) == built.n_atoms
    assert float(row["area_A2"]) == built.area_A2
    atoms = read(out / "first-interface_0000.vasp")
    np.testing.assert_array_equal(atoms.numbers, built.to_ase().numbers)
    np.testing.assert_allclose(atoms.cell.array, built.to_ase().cell.array, rtol=0, atol=1e-12)
    np.testing.assert_allclose(atoms.positions, built.to_ase().positions, rtol=0, atol=1e-12)


def test_candidate_tables_preserve_search_pareto_membership_and_rank(workflow):
    root = workflow / "compare_candidates"
    with calm.open_project(root / "compare-candidates.calm") as project:
        search = project.load("lif-li2o-candidate-comparison")
    assert search.complete and search.verify_identity()
    assert search.surface_b.termination_bottom == "O" and search.surface_b.termination_shift == 1
    front = search.candidates.pareto(scope="search")
    limited = front.where(max_principal_strain=(None, 0.08))
    shortlist = (limited or front).top(5, by="score")
    for name, selected in (("all", search.candidates), ("pareto", front), ("shortlist", shortlist)):
        rows = _rows(root / "outputs" / f"candidates-{name}.csv")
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
    root = workflow / "refine_relax_evaluate"
    with calm.open_project(root / "refine-relax-evaluate.calm") as project:
        strain, registry, relaxed, adhesion = (project.load(name) for name in ("strain", "registry", "relaxation", "adhesion"))
    assert strain.status == registry.status == "completed"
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
    assert all(ref.convergence_evidence["converged"] for ref in refs)
    assert adhesion.convention.formula == "work_of_adhesion_relaxed_surfaces" and adhesion.n_interfaces == 2
    expected = (sum(ref.total_energy_eV for ref in refs) - adhesion.energy.total_energy_eV) / (2 * relaxed.interface.area_A2)
    assert adhesion.value_eV_per_A2 == pytest.approx(expected, rel=0, abs=1e-12)
    out = root / "outputs"
    raw, = _rows(out / "raw-energies.csv")
    assert raw["interface_id"] == relaxed.interface.scientific_id
    assert float(raw["total_energy_eV"]) == adhesion.energy.total_energy_eV
    assert [(row["side"], float(row["total_energy_eV"])) for row in _rows(out / "reference-energies.csv")] == [
        (ref.side, ref.total_energy_eV) for ref in refs]
    derived, = _rows(out / "work-of-adhesion.csv")
    assert float(derived["value_J_per_m2"]) == adhesion.value_J_per_m2


def _manifest(bundle):
    files = {}
    for line in (bundle / "checksums.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((bundle / name).read_bytes()).hexdigest() == digest
        files[name] = digest
    assert set(files) == {path.relative_to(bundle).as_posix() for path in bundle.rglob("*") if path.is_file()} - {
        "checksums.sha256"}
    return json.loads((bundle / "manifest.json").read_text())


def test_example_09_exports_exact_learning_join(workflow):
    with calm.open_project(workflow / "refine_relax_evaluate" / "refine-relax-evaluate.calm") as project:
        dataset = project.load("learning")
        adhesion = project.load("adhesion")
        sample, = dataset.members
        assert isinstance(sample, LearningSample)
        assert project.lineage(sample.relaxation).root_content_id == project.lineage("relaxation").root_content_id
        assert project.lineage(sample.thermodynamic).root_content_id == project.lineage("adhesion").root_content_id
        assert project.lineage(sample.raw_energy).root_content_id == project.lineage(adhesion.energy).root_content_id
    dataset.validate().raise_for_errors()
    dataset.validate_ml().raise_for_errors()
    bundle = workflow / "learning"
    manifest = _manifest(bundle)
    item, = manifest["items"]
    assert manifest["declaration_content_id"] == dataset.content_id
    assert item["features"] == {"area": adhesion.normalization_area_A2}
    assert item["targets"] == {"adhesion": adhesion.value_J_per_m2}
    assert item["split"] == "train" and item["group_by"] == {"lineage.prototype": item["lineage.prototype"]}
    assert manifest["ml_validation"]["group_counts"] == {"train": 1, "validation": 0, "test": 0}
    assert item["source_content_id"] == dataset.to_rows()[0]["source_content_id"]
    atoms = read(bundle / item["structure_file"])
    np.testing.assert_array_equal(atoms.numbers, sample.raw_energy.interface.to_ase().numbers)
    np.testing.assert_allclose(atoms.positions, sample.raw_energy.interface.to_ase().positions, rtol=0, atol=5.1e-9)


def test_example_10_reopens_campaign_report_and_exact_dataset(workflow):
    with calm.open_project(workflow / "refine_relax_evaluate" / "refine-relax-evaluate.calm") as project:
        campaign = project.load("adhesion-study")
        report, = campaign.reports()
        expected_id = project.lineage("adhesion").root_content_id
    assert campaign.settings.stages == ("dataset",) and campaign.settings.dataset_source == "explicit"
    assert report.status == "completed" and not report.failures
    case, = report.cases
    stage, = case.stages
    assert stage.status == "completed"
    assert case.dataset.to_rows()[0]["source_content_id"] == expected_id
    root = workflow / "campaign"
    row, = _rows(root / "campaign.csv")
    assert row["case_name"] == case.name and row["status"] == "completed" and row["dataset_n_items"] == "1"
    ranked, = _rows(root / "comparison.csv")
    assert (ranked["rank_metric"], ranked["rank"], ranked["rank_value"]) == ("dataset_n_items", "1", "1")
    manifest = _manifest(root / "dataset")
    assert manifest["declaration_content_id"] == case.dataset.content_id
    assert manifest["items"][0]["source_content_id"] == expected_id
