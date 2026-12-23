"""Bounded, calculator-backed qualification of the manuscript entry points."""

from __future__ import annotations

import csv
import sqlite3
import subprocess
import sys
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
import pytest

import calm
from calm.calculators.exceptions import OptionalDependencyError
from calm.calculators.providers import GRACEProvider
from calm.project.snapshot_project import open_existing_snapshot_project
from examples.research import compare_deduplication_methods as dedup
from examples.research import audit_search_redundancy as audit
from examples.research import plot_strain_components as components
from examples.research import plot_relaxation_progress as partial
from examples.research._low_index_manuscript import MissingStudy, stage_name, study_command

producer = import_module("examples.research.01_search_lif_li2o")
refine = import_module("examples.research.02_refine_and_relax")


def rows(path):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def dependencies(project, name):
    graph = project.lineage(name)
    return {(edge["role"], edge["ordinal"]): edge["dependency_id"]
            for edge in graph.edges if edge["owner_id"] == graph.root_content_id}


@pytest.fixture
def manuscript_project(tmp_path, monkeypatch):
    # All six tools must still find the same project after moving the scripts.
    root = Path(__file__).resolve().parents[2]
    original = root / "examples" / "work" / "lif-li2o-low-index-pareto" / "lif-li2o-low-index-grace.calm"
    assert dedup.REPOSITORY_ROOT == root
    assert dedup.DEFAULT_PROJECT_DIR == audit.DEFAULT_PROJECT_DIR == original
    assert producer.PROJECT_DIR == refine.PROJECT_DIR == components.PROJECT_DIR == partial.PROJECT_DIR == original

    miller = (1, 0, 0)
    name = producer.search_name(miller, miller)
    output = tmp_path / "outputs"
    project_dir = tmp_path / "fixture.calm"
    potential = calm.Potential("ase", "EMT")
    source_structures = {key: calm.tutorial_structure(value)
                         for key, value in (("lif", "cu"), ("li2o", "ni"))}
    monkeypatch.setattr(producer, "tutorial_structure", source_structures.__getitem__)
    monkeypatch.setattr(producer, "MILLERS", (miller,))
    monkeypatch.setattr(producer, "SURFACE_SELECTORS", {
        (producer.MATERIAL_A, miller): {"termination_top": "Cu"},
        (producer.MATERIAL_B, miller): {"termination_bottom": "Ni"},
    })
    monkeypatch.setattr(producer, "OUTPUT_DIR", output)
    monkeypatch.setattr(producer, "BULK_RELAX_CELL", False)
    monkeypatch.setattr(producer, "SURFACE_LAYERS", 2)
    monkeypatch.setattr(producer, "SEARCH_SETTINGS", calm.SearchSettings(
        max_principal_strain=.20, max_supercell_index=3, max_atoms=1000,
        max_candidates=1000, mismatch_weight=.5, surface_symmetry_mode="identity_only",
    ))
    monkeypatch.setattr(refine, "MILLERS", (miller,))
    monkeypatch.setattr(refine, "SEARCH_ORIENTATIONS", {name: (miller, miller)})
    monkeypatch.setattr(refine, "OUTPUT_DIR", output / "refine-relax")
    monkeypatch.setattr(refine, "CHECKPOINT_DIR", output / "refine-relax" / "checkpoints")
    monkeypatch.setattr(refine, "CHECKPOINT_EVERY_N_CANDIDATES", 25)
    monkeypatch.setattr(refine, "MAX_SELECTED_CANDIDATES", 1)
    monkeypatch.setattr(refine, "STRAIN_PARTITION_SETTINGS", calm.StrainPartitionSettings(
        target_metric="potential_energy_density_eV_per_A2", alphas=(0., .5, 1.),
    ))
    monkeypatch.setattr(refine, "REGISTRY_STEPS", 3)
    monkeypatch.setattr(refine, "RELAX_SETTINGS", calm.RelaxSettings(fmax=.5, steps=100, relax_cell=False))
    monkeypatch.setattr(components, "MILLERS", (miller,))
    monkeypatch.setattr(components, "OUTPUT_DIR", output)

    with calm.open_project(project_dir, potential=potential) as project:
        producer.run(project, potential)
    return project_dir, output, potential, name


def test_bounded_manuscript_workflow(manuscript_project, monkeypatch):
    project_dir, output, potential, name = manuscript_project

    # The strain plot needs only step 01, before any refinement snapshots exist.
    with open_existing_snapshot_project(project_dir) as project:
        components.run(project)

    with calm.open_project(project_dir) as project:
        search = project.load(name)
        assert search.verify_identity() and len(search.candidates) == search.n_admitted > 1
        assert list(search.enumeration_summary().values()) == [48, 48, 36, 20, 20]
        assert {(float(r["vacuum_per_side_A"]), float(r["vacuum_total_A"]))
                for r in rows(output / "surface-catalog.csv")} == {(10., 20.)}
        assert (search.surface_a.termination_top, search.surface_b.termination_bottom) == ("Cu", "Ni")
        assert search.surface_a.scientific_id == project.load("LiF_opt-100-shift-0").scientific_id
        assert search.surface_b.scientific_id == project.load("Li2O_opt-100-shift-0").scientific_id
        table = rows(output / "candidates-all.csv")
        assert {row["occurrence_id"] for row in table} == {item.occurrence_id for item in search.candidates}
        assert {row["search_uid"] for row in table} == {project.lineage(name).root_content_id}
        local = rows(output / "pair-local-pareto" / f"{name}.csv")
        assert {row["occurrence_id"] for row in local} == {item.occurrence_id for item in search.pareto}
        # Force one known dominated occurrence through the explicit build path.
        front = {item.occurrence_id for item in search.pareto}
        chosen = next(row for row in refine.all_admitted_rows(project, {name: search})
                      if row["occurrence_id"] not in front)
        monkeypatch.setattr(refine, "select_candidate_rows", lambda *_: [chosen])
        results = refine.run(project, potential)
        summary, = results["summary"]
        key = summary["candidate_key"]
        built_name, strain_name, registry_name, relax_name, energy_name = (
            stage_name(key, stage) for stage in ("built", "strain", "registry", "relaxation", "terminal-energy")
        )

    with open_existing_snapshot_project(project_dir) as project:
        built, strain, registry, relaxation, energy = (
            project.load(stage) for stage in (built_name, strain_name, registry_name, relax_name, energy_name)
        )
        assert built.candidate.occurrence_id == chosen["occurrence_id"]
        assert built.candidate.scientific_id == chosen["scientific_id"]
        assert project.lineage(built.candidate).root_content_id in {
            node["content_id"] for node in project.lineage(name).nodes
        }
        assert project.lineage(strain.source_interface).root_content_id == project.lineage(built_name).root_content_id
        assert project.lineage(registry.source_interface).root_content_id == project.lineage(strain.best_interface).root_content_id
        assert dependencies(project, relax_name)["input_interface", 0] == project.lineage(registry.best_interface).root_content_id
        assert dependencies(project, energy_name)["interface", 0] == dependencies(project, relax_name)["terminal_interface", 0]
        assert energy.calculator_evidence == relaxation.calculator_evidence == registry.calculator == strain.calculator
        assert relaxation.converged and relaxation.max_force_eV_per_A <= refine.RELAX_SETTINGS.fmax
        atoms = built.to_ase()
        normal = np.cross(*atoms.cell.array[:2])
        normal /= np.linalg.norm(normal)
        za = atoms.positions[built.side_a_indices] @ normal
        zb = atoms.positions[built.side_b_indices] @ normal
        assert atoms.pbc.all()
        assert zb.min() - za.max() == pytest.approx(1.5, abs=1e-10)
        assert abs(atoms.cell.array[2] @ normal) - (zb.max() - za.min()) == pytest.approx(1.5, abs=1e-10)
        assert registry.best_point.objective_value == pytest.approx(
            registry.best_point.total_energy_eV / registry.best_interface.area_A2, abs=1e-12)
        raw, = results["unrelaxed_results"]
        assert raw["energy_source"] == summary["unrelaxed_energy_source"] == "registry_selected_total_energy"
        assert raw["energy_eV"] == registry.best_point.total_energy_eV
        assert summary["candidate_snapshot_uid"] == project.lineage(built.candidate).root_content_id
        assert summary["candidate_label"] == chosen["occurrence_id"][-16:]
        assert summary["unrelaxed_energy_eV"] == pytest.approx(registry.best_point.total_energy_eV, abs=1e-12)
        assert summary["relaxation_energy_eV_per_atom"] == pytest.approx(
            (energy.total_energy_eV - registry.best_point.total_energy_eV) / built.n_atoms, abs=1e-12)
        assert summary["terminal_energy_snapshot_uid"] == project.lineage(energy_name).root_content_id
        progress = project.progress(refine.PLAN_NAME)
        assert progress["planned"] == progress["completed"] == 1 and progress["outstanding"] == 0
        assert progress["rows"][0]["effective_seed"] == registry.effective_seed
        for label, source in (("built", built), ("registry", registry.best_interface),
                              ("slab", built.candidate.surface_a), ("relaxed", relaxation.require_converged())):
            path = output / f"{label}.vasp"
            calm.export(source, path, metadata="yaml" if label == "slab" else "json")
            assert calm.verify_export(path, source=source)
        for label, result in (("registry", registry_name), ("energy", energy_name), ("full", None)):
            path = output / f"{label}.jsonl"
            project.export_manifest(path, result=result)
            assert calm.verify_manifest(path, potential=potential)["status"] == "match"
        subprocess.run([sys.executable, "-c", """
import sys
from pathlib import Path
import calm
with calm.open_project(sys.argv[1], read_only=True) as project:
    assert project.progress(sys.argv[2])["completed"] == 1
    for label in ("registry", "energy", "full"):
        manifest = Path(sys.argv[3]) / (label + ".jsonl")
        assert calm.verify_manifest(manifest, potential=project.potential)["status"] == "match"
""", str(project_dir), refine.PLAN_NAME, str(output)], cwd=output, check=True)
        with pytest.raises(calm.UnsupportedOperationError):
            energy.require_source(built)
        with pytest.raises(calm.UnsupportedOperationError):
            energy.require_source(relaxation.interface, calculator_uid="other")
        table = output / "candidates-all.csv"
        table.write_text("occurrence_id,strain_norm,n_atoms_estimate,search_name\n"
                         f"{chosen['occurrence_id']},0.98765,999,wrong-cut\n")
        recovered, = partial.collect_snapshots(project)[3]
        assert recovered["strain_norm"] == summary["strain_norm"]
        assert recovered["n_atoms"] == built.n_atoms and recovered["search_name"] == name
        table.unlink()
        partial.run(project, SimpleNamespace(candidate_table=None,
                    results_dir=refine.OUTPUT_DIR, output_dir=output / "partial", watch=None,
                    summary_only=True, show_legend=False))

    component_rows = rows(output / "candidates-strain-components.csv")
    assert len(component_rows) == search.n_admitted
    for row in component_rows:
        assert float(row["strain_norm"]) ** 2 == pytest.approx(
            float(row["isotropic_strain_norm"]) ** 2 + float(row["deviatoric_strain_norm"]) ** 2,
            abs=1e-14)
    partial_row, = rows(output / "partial" / "partial-relaxation-energy-summary.csv")
    for field in ("candidate_snapshot_uid", "candidate_label", "unrelaxed_energy_source", "search_uid",
                  "registry_snapshot_uid", "relaxation_result_uid", "terminal_energy_snapshot_uid"):
        assert partial_row[field] == summary[field]
    assert float(partial_row["relaxation_energy_eV_per_atom"]) == summary["relaxation_energy_eV_per_atom"]
    assert rows(refine.CHECKPOINT_DIR / "checkpoint-status.csv")[0]["state"] == "complete"
    figures = list(output.rglob("*.png"))
    assert output / "pareto-strain-norm-vs-atoms.png" in figures
    assert output / "isotropic-vs-deviatoric-strain.png" in figures
    assert any(path.parent == refine.OUTPUT_DIR for path in figures)
    assert any(path.parent == output / "partial" for path in figures)
    assert not list(output.rglob("*.pdf"))
    for path in figures:
        with Image.open(path) as image:
            assert image.format == "PNG"
            assert image.info["dpi"] == pytest.approx((300, 300), abs=0.01)
            image.verify()

    def must_not_run(*args, **kwargs):
        pytest.fail("An exact completed calculation was rerun")

    monkeypatch.setattr(calm.Project, "calculate", must_not_run)
    monkeypatch.setattr(refine, "select_candidate_rows", must_not_run)
    monkeypatch.setattr(refine, "registry_controls", must_not_run)
    with calm.open_project(project_dir) as project:
        assert refine.run(project, potential)["summary"] == results["summary"]


def test_terminal_failure_keeps_saved_relaxation_and_retries_only_energy(
    manuscript_project, monkeypatch, capsys,
):
    project_dir, output, potential, _ = manuscript_project
    monkeypatch.setattr(refine, "MAX_SELECTED_CANDIDATES", 2)
    # Plot rendering is covered in the full bounded workflow.
    monkeypatch.setattr(refine, "make_summary_figures", lambda *args, **kwargs: None)
    attempted = []

    calculate = calm.Project.calculate

    def fail_first(self, interface, **kwargs):
        if kwargs.get("operation") != "evaluate_energy":
            assert len(attempted) < 2
            return calculate(self, interface, **kwargs)
        attempted.append(project.lineage(interface).root_content_id)
        if len(attempted) == 1:
            raise calm.CalculationError("terminal evaluation failed")
        return calculate(self, interface, **kwargs)

    monkeypatch.setattr(calm.Project, "calculate", fail_first)
    with calm.open_project(project_dir) as project:
        result = refine.run(project, potential)
    first, second = result["selected_candidates"]
    assert first["occurrence_id"] != second["occurrence_id"]
    key = first["candidate_key"]
    relax_name = stage_name(key, "relaxation")
    energy_name = stage_name(key, "terminal-energy")
    failure, = result["failures"]
    pair, = result["summary"]
    assert failure["candidate_uid"] == first["occurrence_id"]
    assert pair["candidate_uid"] == second["occurrence_id"]
    assert failure["relaxation_converged"] is True
    assert failure["failure_stage"] == "terminal_energy"
    assert failure["failure"] == "terminal evaluation failed"
    assert "Terminal energy failed" in capsys.readouterr().out

    with open_existing_snapshot_project(project_dir) as project:
        saved = project.load(relax_name)
        assert saved.converged and saved.interface.candidate.occurrence_id == first["occurrence_id"]
        assert len(attempted) == 2 and energy_name not in project.names()
        assert dependencies(project, relax_name)["terminal_interface", 0] == attempted[0]
        assert dependencies(project, pair["terminal_energy_snapshot_name"])["interface", 0] == attempted[1]
        uid = project.lineage(relax_name).root_content_id
        for row in (failure, result["relaxation_results"][0]):
            assert row["uid_full"] == uid and row["terminal_interface_uid"] == saved.interface.scientific_id
            assert row["status"] == "completed" and row["converged"] is True
            assert row["max_force_eV_per_A"] == saved.max_force_eV_per_A
            assert row["n_steps"] == saved.n_steps and row["termination_reason"] == saved.termination_reason
            assert row["terminal_energy_status"] == "failed" and row["final_energy_eV"] is None
            assert row["terminal_energy_snapshot_name"] is row["terminal_energy_snapshot_uid"] is None
        _, _, selected, complete, warnings = partial.collect_snapshots(project)
        assert len(selected) == 2 and not warnings
        assert [row["candidate_uid"] for row in complete] == [second["occurrence_id"]]

    for directory in (refine.OUTPUT_DIR, refine.CHECKPOINT_DIR):
        failed, = rows(directory / "incomplete-candidates.csv")
        relaxed, other = rows(directory / "relaxation-results.csv")
        assert failed["relaxation_converged"] == relaxed["converged"] == "True"
        assert failed["uid_full"] == relaxed["uid_full"] == uid
        assert failed["terminal_energy_status"] == relaxed["terminal_energy_status"] == "failed"
        assert other["terminal_energy_status"] == "completed"
    status, = rows(refine.CHECKPOINT_DIR / "checkpoint-status.csv")
    assert status["successful_relaxations"] == "2"
    assert status["complete_relaxation_pairs"] == status["incomplete_candidates"] == "1"

    from ase.calculators.emt import EMT

    with calm.open_project(project_dir) as project, monkeypatch.context() as patch:
        before = project.history()
        patch.setattr(EMT, "calculate", lambda *a, **kw: pytest.fail("evaluated after implementation change"))
        with pytest.raises(RuntimeError, match="incompatible.*implementation"):
            refine.run(project, potential)
        assert project.history() == before and len(attempted) == 2
    with calm.open_project(project_dir) as project:
        retried = refine.run(project, potential)
        assert project.lineage(relax_name).root_content_id == uid
        assert dependencies(project, energy_name)["interface", 0] == attempted[0]
    assert attempted[2:] == [attempted[0]]
    assert len(retried["summary"]) == 2 and not retried["failures"]
    assert retried["summary"][1] == pair


@pytest.mark.parametrize("outcome", ["nonconverged", "failed"])
def test_unsuccessful_relaxation_skips_energy(manuscript_project, monkeypatch, outcome):
    project_dir, _, potential, _ = manuscript_project
    if outcome == "nonconverged":
        settings = calm.RelaxSettings(fmax=1e-8, steps=1, relax_cell=False)
        monkeypatch.setattr(refine, "RELAX_SETTINGS", settings)

    calculate = calm.Project.calculate

    def only_relax(self, *args, **kwargs):
        assert kwargs["operation"] in ("scan_strain_partition", "search_registry", "relax_interface")
        if outcome == "failed" and kwargs["operation"] == "relax_interface":
            raise calm.CalculationError("optimizer failed")
        return calculate(self, *args, **kwargs)

    monkeypatch.setattr(calm.Project, "calculate", only_relax)
    with calm.open_project(project_dir) as project:
        result = refine.run(project, potential)
        failure, = result["failures"]
        assert not result["summary"] and failure["status"] == outcome
        assert failure["failure_stage"] == "relaxation"
        assert failure["terminal_energy_status"] == "not_attempted"
        key = failure["candidate_key"]
        assert stage_name(key, "terminal-energy") not in project.names()
        if outcome == "failed":
            assert failure["failure"] == "optimizer failed"
            assert failure["relaxation_converged"] is None
            assert stage_name(key, "relaxation") not in project.names()
        else:
            saved = project.load(stage_name(key, "relaxation-attempt-1"))
            assert failure["relaxation_converged"] is saved.converged is False
            assert failure["failure"] == saved.termination_reason


def test_partial_scan_with_valid_points_still_stops_refinement(manuscript_project, monkeypatch):
    from ase.calculators.emt import EMT

    project_dir, _, potential, _ = manuscript_project
    original = EMT.get_potential_energy
    sampled = []

    def fail_midpoint(self, atoms, *args, **kwargs):
        alpha = atoms.info["calm:interface_construction"]["settings"]["alpha"]
        sampled.append(alpha)
        if alpha == 0.5:
            raise calm.CalculationError("midpoint failed")
        return original(self, atoms, *args, **kwargs)

    calculate = calm.Project.calculate

    def scan_only(self, *args, **kwargs):
        assert kwargs["operation"] == "scan_strain_partition"
        return calculate(self, *args, **kwargs)

    monkeypatch.setattr(EMT, "get_potential_energy", fail_midpoint)
    monkeypatch.setattr(calm.Project, "calculate", scan_only)
    with calm.open_project(project_dir) as project:
        with pytest.raises(RuntimeError, match="Incomplete strain scan .*partial"):
            refine.run(project, potential)
        assert sampled == [0.0, 0.5, 1.0]
        assert not any(name.endswith("-strain") for name in project.names())
    with calm.open_project(project_dir, read_only=True) as project:
        report = refine.OUTPUT_DIR / "progress"
        partial.run(project, SimpleNamespace(results_dir=refine.OUTPUT_DIR, output_dir=report,
                                             summary_only=True, show_legend=False, watch=None))
        assert "strain partial" in (report / "partial-read-warnings.txt").read_text()
        status, = rows(report / "partial-status.csv")
        assert status["warnings"] == "1" and status["complete_relaxation_pairs"] == "0"


@pytest.mark.parametrize("stage", ["tables", "figures", "status"])
def test_checkpoint_write_failure_does_not_announce_completion(tmp_path, monkeypatch, capsys, stage):
    monkeypatch.setattr(refine, "CHECKPOINT_DIR", tmp_path)
    monkeypatch.setattr(refine, "CHECKPOINT_EVERY_N_CANDIDATES", 1)
    status = tmp_path / "checkpoint-status.csv"
    status.write_text("state\ncomplete\n", encoding="utf-8")
    original = refine.write_csv

    def write(path, *args, **kwargs):
        original(path, *args, **kwargs)
        if stage == "tables" and path.name == "strain-partition-points.csv":
            raise OSError("table write failed")
        if stage == "status" and path.name == status.name:
            raise OSError("status write failed")

    def failed_write(*args, **kwargs):
        if stage == "figures":
            raise OSError("figure write failed")

    monkeypatch.setattr(refine, "write_csv", write)
    monkeypatch.setattr(refine, "make_summary_figures", failed_write)
    results = {key: [] for key in ("selected_candidates", "strain_points", "registry_results",
                                   "registry_trace", "unrelaxed_results", "relaxation_results",
                                   "summary", "failures")}
    with pytest.raises(OSError, match="write failed"):
        state = "starting" if stage == "tables" else "complete"
        refine.checkpoint_results(results, completed=0, total=0, state=state, force=True)
    assert not status.exists()
    assert "[checkpoint]" not in capsys.readouterr().out


@pytest.mark.parametrize("kind", ("missing", "directory", "zero-byte", "empty-sqlite", "legacy"))
def test_all_readers_refuse_uninitialized_or_incompatible_projects(tmp_path, monkeypatch, kind):
    path = tmp_path / "no-store.calm"
    database = path / "calm.sqlite"
    if kind != "missing":
        path.mkdir()
    if kind == "zero-byte":
        database.touch()
    if kind in ("empty-sqlite", "legacy"):
        with sqlite3.connect(database) as conn:
            if kind == "legacy":
                conn.execute("CREATE TABLE schema_version (version TEXT)")
            else:
                conn.execute("VACUUM")
    before = {p.relative_to(tmp_path): p.read_bytes() if p.is_file() else None for p in tmp_path.rglob("*")}
    monkeypatch.setattr(components, "PROJECT_DIR", path)
    monkeypatch.setattr(partial, "parse_args", lambda: SimpleNamespace(project_dir=path, results_dir=tmp_path))
    args = ["--project-dir", str(path)]
    for run in (lambda: dedup.main(args), lambda: audit.main(args), components.main, partial.main,
                lambda: refine.open_project_for_refinement(path)):
        with pytest.raises((FileNotFoundError, calm.ProjectPersistenceError)):
            run()
        assert {p.relative_to(tmp_path): p.read_bytes() if p.is_file() else None
                for p in tmp_path.rglob("*")} == before


def test_producer_guidance_is_specific_to_missing_study_inputs(tmp_path, monkeypatch):
    path = tmp_path / "study.calm"
    monkeypatch.setattr(components, "PROJECT_DIR", path)
    monkeypatch.setattr(partial, "CANDIDATE_TABLE", tmp_path / "candidates-all.csv")
    command = "python 01_search_lif_li2o.py"
    with pytest.raises(SystemExit, match=command):
        study_command(components.main)
    assert not path.exists()
    with calm.open_project(path):
        pass
    with pytest.raises(SystemExit, match=command) as missing:
        study_command(components.main)
    assert "Named search snapshot" in str(missing.value)
    with pytest.raises(SystemExit, match=command):
        study_command(lambda: partial.candidate_index(partial.CANDIDATE_TABLE))

    with pytest.raises(SystemExit, match="--candidate-table"):
        study_command(lambda: partial.candidate_index(tmp_path / "other.csv"))
    partial.CANDIDATE_TABLE.touch()
    with pytest.raises(RuntimeError, match="empty"):
        study_command(lambda: partial.candidate_index(partial.CANDIDATE_TABLE))


def test_unrelated_input_and_storage_errors_keep_their_diagnosis(tmp_path, monkeypatch):
    path = tmp_path / "study.calm"
    path.mkdir()
    database = path / "calm.sqlite"
    with sqlite3.connect(database) as conn:
        conn.execute("CREATE TABLE schema_version (version TEXT)")
    before = database.read_bytes()
    monkeypatch.setattr(components, "PROJECT_DIR", path)
    with pytest.raises(calm.ProjectPersistenceError):
        study_command(components.main)
    assert database.read_bytes() == before

    args = [
        "--project-dir", str(path),
        "--intermatch-elastic-energies", str(tmp_path / "missing.csv"),
        "--intermatch-energy-units", "eV",
        "--intermatch-energy-normalization", "per source supercell",
        "--intermatch-strained-side", "A",
        "--intermatch-thickness-convention", "full slab",
    ]
    with pytest.raises(FileNotFoundError, match="missing.csv") as missing:
        dedup.main(args)
    with pytest.raises(SystemExit, match="--intermatch-elastic-energies") as error:
        study_command(lambda: dedup.main(args))
    assert str(error.value) == str(missing.value)
    assert "01_search_lif_li2o.py" not in str(error.value)
    with pytest.raises(FileNotFoundError):
        study_command(lambda: (tmp_path / "unrelated.txt").read_text())


def test_missing_grace_is_catchable_and_selection_needs_no_calculator(manuscript_project, monkeypatch, capsys):
    project_dir, output, _, _ = manuscript_project
    monkeypatch.setattr(GRACEProvider, "is_available", lambda self: False)
    monkeypatch.setattr(producer, "PROJECT_DIR", output / "unused.calm")
    with pytest.raises(OptionalDependencyError, match="tensorpotential"):
        producer.main()
    assert not producer.PROJECT_DIR.exists()

    with open_existing_snapshot_project(project_dir) as project:
        names = project.names()
        assert refine.run(project, selection_only=True) is None
        plan = refine.OUTPUT_DIR / "selection-plan.csv"
        assert rows(plan)
        preview = capsys.readouterr().out
        assert str(plan) in preview
        assert "python 02_refine_and_relax.py" in preview.splitlines()
        before = plan.read_bytes()
        with pytest.raises(OptionalDependencyError, match="tensorpotential"):
            refine.run(project)
        assert plan.read_bytes() == before
        assert project.names() == names
    with calm.open_project(project_dir, create=False) as project:
        plan.write_bytes(before + b"changed")
        with pytest.raises(SystemExit, match="--selection-only"):
            refine.run(project, save_plan=True)
        assert project.names() == names
        plan.write_bytes(before)
        refine.run(project, save_plan=True)
        plan.unlink()
    with calm.open_project(project_dir, read_only=True) as project:
        assert project.progress(refine.PLAN_NAME)["outstanding"] == 1
        partial.run(project, SimpleNamespace(results_dir=refine.OUTPUT_DIR, output_dir=output / "partial",
                                            summary_only=True, show_legend=False, watch=None))
        status, = rows(output / "partial" / "partial-status.csv")
        assert status["planned"] == status["pending_or_incomplete"] == "1"


def test_optional_manuscript_pdf_and_failed_refresh(tmp_path, monkeypatch):
    from matplotlib import pyplot as plt
    from examples.research import _low_index_manuscript as manuscript

    monkeypatch.setattr(manuscript, "SAVE_PDF", True)
    manuscript.save_figure(plt.figure(), tmp_path, "panel")
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert before["panel.pdf"].startswith(b"%PDF")
    assert before["panel.png"].startswith(b"\x89PNG")

    def interrupted(path, **kwargs):
        path.write_bytes(b"partial")
        raise OSError("interrupted")

    fig = plt.figure()
    monkeypatch.setattr(fig, "savefig", interrupted)
    with pytest.raises(OSError, match="interrupted"):
        manuscript.save_figure(fig, tmp_path, "panel")
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


@pytest.mark.parametrize(("metric", "label"), [
    ("total_energy_eV", "Total energy above minimum (meV)"),
    ("potential_energy_density_eV_per_A2", "Raw energy density above minimum (meV/Å²)"),
])
def test_research_strain_plots_use_saved_objective(manuscript_project, monkeypatch, metric, label):
    from matplotlib import pyplot as plt
    from examples.research._low_index_manuscript import strain_table

    path, output, _, name = manuscript_project
    settings = calm.StrainPartitionSettings(metric, (0., 1.))
    with calm.open_project(path, create=False) as project:
        candidate = project.load(name).require_best()
        project.calculate(candidate.build(), operation="scan_strain_partition", name="strain", settings=settings)
    with calm.open_project(path, read_only=True) as project:
        scan = project.load("strain")
        table = strain_table(project.lineage("strain").root_content_id, "strain", scan)
        best_alpha = scan.best_point.alpha
    assert all(row["objective"] == metric for row in table)
    if metric == "potential_energy_density_eV_per_A2":
        assert all(row[metric] == row["objective_value"] for row in table)
    else:
        assert all("potential_energy_density_eV_per_A2" not in row for row in table)
    metadata = {"point": dict(search_name=name, candidate_label="match", lif_surface="(100)",
                              li2o_surface="(100)", n_atoms_estimate=candidate.n_atoms)}
    for row in table:
        row["candidate_key"] = "point"
    energies = np.array([row["objective_value"] for row in table])
    figures = []

    def verify(fig, out, plot_name):
        assert plot_name == "strain-partition-energy-vs-alpha"
        assert fig._supylabel.get_text() == label
        ax = fig.axes[0]
        np.testing.assert_allclose(ax.lines[0].get_ydata(), 1000 * (energies - min(energies)))
        assert ax.collections[0].get_offsets()[0, 0] == best_alpha
        figures.append(fig)
        plt.close(fig)

    for module in (refine, partial):
        monkeypatch.setattr(module, "save_figure", verify)
        module.plot_strain_partition_grid(table, metadata, ["point"], output_dir=output)
        with pytest.raises(ValueError, match="one common objective"):
            mixed = [dict(table[0], objective_units="wrong unit"), table[1]]
            module.plot_strain_partition_grid(mixed, metadata, ["point"], output_dir=output)
    assert len(figures) == 2


def test_fixed_plan_before_registry_and_duplicate_positions(manuscript_project, monkeypatch):
    path, output, potential, name = manuscript_project
    with calm.open_project(path, create=False) as project:
        assert project.progress()["planned"] is None
        search = project.load(name)
        match = next(c for c in search if not c.is_pareto)
        before = project.names()

        def forbidden(*args, **kwargs):
            pytest.fail("Planning performed a calculation or build")

        with monkeypatch.context() as patch:
            patch.setattr(calm.InterfaceCandidate, "build", forbidden)
            patch.setattr(calm.Potential, "calculator", forbidden)
            patch.setattr(calm.Potential, "validate", forbidden)
            picks = [(name, match.occurrence_id)]
            settings = dict(build=calm.BuildSettings(translation=(1.123456789, -.25), strain_partition="a"),
                            scan=refine.STRAIN_PARTITION_SETTINGS,
                            registry=calm.RegistrySettings(steps=2, seed=14),
                            relaxation=calm.RelaxSettings(fmax=1e-8, steps=1, relax_cell=False))
            plan = project.plan_refinement(picks, **settings)
            repeated = project.plan_refinement(picks * 2, **settings)
            assert [row["position"] for row in repeated.to_rows()] == [0, 1]
            assert project.names() == before
            project.save(plan, name="plan")
            project.save(repeated, name="repeats")
        built = match.build(settings=settings["build"])
        project.save(built, name="item-0-built")
        with project.record():
            scan = calm.scan_strain_partition(built, settings=settings["scan"], potential=potential)
        project.save(scan, name="item-0-strain")
        project.save(search, name="later")
        selected = calm.search_registry(scan.require_best_interface(), settings=settings["registry"],
                                        potential=potential).require_best_interface()
        assert not project.calculate(selected, operation="relax_interface", name="item-0-relaxation",
                                     settings=settings["relaxation"]).converged
    with calm.open_project(path, read_only=True) as project:
        progress = project.progress("plan")
        assert progress["planned"] == progress["outstanding"] == 1
        row, = progress["rows"]
        assert row["occurrence_id"] == match.occurrence_id
        assert row["next_stage"] == "registry" and isinstance(row["effective_seed"], int)
        assert project.progress("repeats")["outstanding"] == 2
        for include in (False, True):
            missing, = project.progress("plan", include_results=include)["rows"]
            assert missing["stages"]["relaxation"]["last_attempt"] is None
        registry = calm.search_registry(scan.require_best_interface(), settings=settings["registry"], potential=potential)
        assert row["effective_seed"] == registry.effective_seed
        with pytest.raises(calm.UnsupportedOperationError):
            scan.require_source(match.build(gap=3.0))
        with pytest.raises(calm.UnsupportedOperationError):
            scan.require_source(built, calculator_uid="other")
    with calm.open_project(path, create=False) as project:
        project.save(match.build(gap=3.0), name="item-1-built")
        with pytest.raises(ValueError, match="Incompatible build"):
            project.progress("repeats")


def test_duplicate_search_roots_and_substituted_pair_key(manuscript_project, monkeypatch):
    path, output, _, name = manuscript_project
    with calm.open_project(path, create=False) as project:
        project.save(project.load(name), name="alias")
        original = dedup._persisted_pair_keys

        def replace_one(*args, **kwargs):
            keys = list(original(*args, **kwargs))
            keys[0] = (999,) * 8
            return tuple(keys)

        monkeypatch.setattr(dedup, "_persisted_pair_keys", replace_one)
        with pytest.raises(RuntimeError, match="pair-key sets differ"):
            dedup.capture_search_ledger(project, name)
    monkeypatch.setattr(dedup, "capture_search_ledger", lambda *_: pytest.fail("replayed an alias"))
    for command in (audit, dedup):
        with pytest.raises(ValueError, match="Duplicate search content"):
            command.main(["--project-dir", str(path), "--output-dir", str(output),
                          "--search-name", name, "--search-name", "alias"])


def test_strain_report_counts_pairs_before_candidates(tmp_path, monkeypatch, capsys):
    from itertools import product

    output = tmp_path / "reports"
    monkeypatch.setattr(components, "OUTPUT_DIR", output)
    left = [calm.generate_surfaces(calm.tutorial_structure("lif"), miller=h, layers=3, vacuum=10)
            .one(termination_top=t) for h, t in zip(components.MILLERS, ("LiF", "LiF", "Li"), strict=True)]
    right = [calm.generate_surfaces(calm.tutorial_structure("li2o"), miller=h, layers=3, vacuum=10)
             .one(termination_bottom=t) for h, t in zip(components.MILLERS, ("O", "Li₂O", "O"), strict=True)]
    pairs = list(product(left, right))
    names = {pair: components.search_name(*pair) for pair in product(components.MILLERS, repeat=2)}
    with calm.open_project(tmp_path / "ionic.calm") as project:
        settings = calm.SearchSettings(max_supercell_index=2, max_principal_strain=.20, max_candidates=250)
        study = project.orientations("study", settings=settings, search_names=names)
        study.extend(surface_pairs=pairs[:-1])
        with pytest.raises(MissingStudy, match="missing"):
            components.run(project)
        study.extend(surface_pairs=pairs)
        components.run(project)
        report = capsys.readouterr().out
        assert "9 complete pairs, 6 observations" in report and "rerun" not in report.lower()
        assert len(rows(output / "candidates-strain-components.csv")) == 6
    with calm.open_project(tmp_path / "empty.calm") as project:
        empty_settings = calm.SearchSettings(max_supercell_index=2, max_atoms=1, max_principal_strain=.2)
        project.orientations("empty", settings=empty_settings, search_names=names).extend(surface_pairs=pairs)
        components.run(project)
        assert "9 complete pairs, 0 observations" in capsys.readouterr().out
    with calm.open_project(tmp_path / "truncated.calm") as project:
        project.orientations("study", settings=settings, search_names=names).extend(surface_pairs=pairs[:-1])
        name = list(names.values())[-1]
        limited = calm.search_interfaces(*pairs[-1], max_supercell_index=2, max_principal_strain=.2,
                                         max_candidates=1)
        assert limited.truncated
        project.save(limited, name=name)
        with pytest.raises(RuntimeError, match="retained 1 of 2"):
            components.run(project)


def test_refresh_is_one_committed_view(manuscript_project, monkeypatch):
    from contextlib import closing
    from calm.project import refinement

    path, output, potential, _ = manuscript_project
    monkeypatch.setattr(refine, "make_summary_figures", lambda *a, **kw: None)
    monkeypatch.setattr(partial, "make_figures", lambda *a, **kw: None)
    calculate = calm.Project.calculate
    pending = []

    def interrupt(self, source, **kwargs):
        if kwargs["operation"] == "evaluate_energy":
            pending.append((source, kwargs))
            raise calm.CalculationError("interruption")
        return calculate(self, source, **kwargs)

    with calm.open_project(path, create=False) as project, monkeypatch.context() as patch:
        patch.setattr(calm.Project, "calculate", interrupt)
        assert not refine.run(project, potential)["summary"]
    with closing(sqlite3.connect(path / "calm.sqlite")) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    args = SimpleNamespace(output_dir=output, summary_only=True, show_legend=False, watch=None)
    original = refinement.read_plan
    with calm.open_project(path, create=False) as writer, calm.open_project(path, read_only=True) as reader:
        def commit_during_refresh(*args):
            plan = original(*args)
            if pending:
                source, kwargs = pending.pop()
                writer.calculate(source, **kwargs)
            return plan

        monkeypatch.setattr(refinement, "read_plan", commit_during_refresh)
        for completed, outstanding in [(0, 1), (1, 0)]:
            partial.run(reader, args)
            assert not pending
            status, = rows(output / "partial-status.csv")
            assert status["planned"] == "1"
            assert int(status["complete_relaxation_pairs"]) == completed
            assert int(status["pending_or_incomplete"]) == outstanding
            assert len(rows(output / "partial-relaxation-energy-summary.csv")) == completed
        view = reader.progress(include_results=True)
        assert view["planned"] is view["outstanding"] is view["completed"] is None
        assert len(partial.collect_snapshots(reader, progress=view)[3]) == 1


def test_stopped_positions_and_successor(manuscript_project, monkeypatch):
    from dataclasses import replace

    path, _, potential, name = manuscript_project
    monkeypatch.setattr(refine, "make_summary_figures", lambda *a, **kw: None)
    settings = calm.RelaxSettings(fmax=0.05, steps=1, relax_cell=False)
    with calm.open_project(path, create=False) as project:
        candidate = project.load(name).require_best()
        picks = [(name, candidate.occurrence_id)] * 2
        original = project.plan_refinement(
            picks, build=refine.BUILD_SETTINGS, scan=refine.STRAIN_PARTITION_SETTINGS,
            registry=calm.RegistrySettings(steps=3, seed=19), relaxation=settings,
        )
        project.save(original, name="original")
        assert len(refine.run(project, potential, plan_name="original")["failures"]) == 2
        history = project.history()
    with calm.open_project(path, create=False) as project:
        stopped = project.progress("original")
        assert stopped["outstanding"] == 2
        attempts = [r["stages"]["relaxation"]["last_attempt"] for r in stopped["rows"]]
        assert len({a["attempt_id"] for a in attempts}) == 2
        for i, attempt in enumerate(attempts):
            assert attempt["status"] == "nonconverged"
            assert attempt["saved_name"] == f"item-{i}-relaxation-attempt-1"
            assert project.load(attempt["saved_name"]).termination_reason == attempt["termination_reason"]
        refine.run(project, potential, plan_name="original")
        assert project.history() == history
        for bad in ([], [0, 0], [-1], [2]):
            with pytest.raises(ValueError, match="positions"):
                project.revise_refinement("original", positions=bad, relaxation=replace(settings, steps=200))
        successor = project.revise_refinement("original", positions=[1], relaxation=replace(settings, steps=200))
        assert project.history() == history and project.load("original") == original
        assert successor.to_rows()[0] == original.to_rows()[0]
        assert successor.to_rows()[1]["effective_seeds"] == original.to_rows()[1]["effective_seeds"]
        with pytest.raises(calm.ProjectPersistenceError):
            project.save(successor, name="original")
        project.save(successor, name="retry")
        position = project.progress("retry", include_results=True)["rows"][1]
        stages = position["stages"]
        source = stages["registry"]["result"].require_best_interface()
        assert not project.calculate(source, operation="relax_interface", settings=settings,
                                     name=stages["relaxation"]["name"]).converged
        history = project.history()
    with calm.open_project(path, create=False) as project:
        for include in (False, True):
            first, second = project.progress("retry", include_results=include)["rows"]
            assert first["stages"]["relaxation"]["last_attempt"] == attempts[0]
            assert second["stages"]["relaxation"]["last_attempt"] is None
        result = refine.run(project, potential, plan_name="retry")
        assert len(result["summary"]) == len(result["failures"]) == 1
        assert project.progress("original") == stopped
        assert project.history()[:len(history)] == history
        new = project.history()[len(history):]
        assert [r["operation"] for r in new] == ["relax_interface", "evaluate_energy"]
        view = project.progress("retry", include_results=True)
        assert view["completed"] == view["outstanding"] == 1
        first, second = view["rows"]
        assert "terminal_eV" not in first and first["occurrence_id"] == second["occurrence_id"]
        assert second["candidate"].occurrence_id == candidate.occurrence_id
        assert second["stages"]["relaxation"]["result"].converged
        assert second["stages"]["relaxation"]["name"] != first["stages"]["relaxation"]["name"]
        for stage in ("built", "strain", "registry"):
            assert second["stages"][stage]["content_id"] == stopped["rows"][1]["stages"][stage]["content_id"]
        for stage in second["stages"].values():
            assert stage["content_id"] == project.lineage(stage["name"]).root_content_id
        registry = second["stages"]["registry"]["result"]
        terminal = second["stages"]["terminal-energy"]["result"]
        delta = (terminal.total_energy_eV - registry.best_point.total_energy_eV) / registry.best_interface.n_atoms
        assert second["relaxation_energy_eV_per_atom"] == pytest.approx(delta)
        assert partial.collect_snapshots(project, progress=view)[3][0]["position"] == 1


def test_grace_workflow_requires_recorded_provider_review(manuscript_project, monkeypatch):
    """Exercise the GRACE provider boundary with EMT in place of a downloaded model."""
    from ase.calculators.emt import EMT

    _, output, _, _ = manuscript_project
    path = output.parent / "simulated-grace.calm"
    monkeypatch.setattr(GRACEProvider, "is_available", lambda self: True)
    monkeypatch.setattr(GRACEProvider, "create", lambda self, spec, **kwargs: EMT())
    monkeypatch.setattr(refine, "make_summary_figures", lambda *a, **kw: None)
    potential = calm.Potential.grace()
    with calm.open_project(path, potential=potential) as project:
        producer.run(project, potential)
        assert len(refine.run(project)["summary"]) == 1
        before = project.history()
    with calm.open_project(path, create=False) as project:
        monkeypatch.setattr(EMT, "calculate", lambda *a, **kw: pytest.fail("evaluated on resume"))
        for script in (producer, refine):
            with pytest.raises(RuntimeError, match="unverifiable.*--accept-unverified"):
                script.run(project, potential)
        assert project.history() == before
        reason = "Independently checked the simulated model and provider"
        assert len(refine.run(project, accept_unverified=reason)["summary"]) == 1
        approvals = project.history()[len(before):]
        assert len(approvals) == 4
        for approval in approvals:
            assert approval["reuse"]["decision"] == "unverifiable"
            assert approval["reuse"]["accepted_reason"] == reason
        with pytest.raises(RuntimeError, match="unverifiable"):
            refine.run(project)


def test_failed_relaxation_has_named_history_without_a_result(manuscript_project, monkeypatch):
    from ase.calculators.emt import EMT

    path, _, potential, _ = manuscript_project
    monkeypatch.setattr(refine, "make_summary_figures", lambda *a, **kw: None)
    calculate = calm.Project.calculate

    def interrupt(self, source, **kwargs):
        if kwargs["operation"] == "relax_interface":
            def fail(*a, **kw):
                raise RuntimeError("interrupted optimizer")

            with monkeypatch.context() as patch:
                patch.setattr(EMT, "calculate", fail)
                return calculate(self, source, **kwargs)
        return calculate(self, source, **kwargs)

    with calm.open_project(path, create=False) as project, monkeypatch.context() as patch:
        patch.setattr(calm.Project, "calculate", interrupt)
        result = refine.run(project, potential)
        assert not result["summary"]
        before = project.history()
    with calm.open_project(path, create=False) as project:
        row, = project.progress(refine.PLAN_NAME)["rows"]
        last = row["stages"]["relaxation"]["last_attempt"]
        assert last["status"] == "failed" and last["saved_name"] is None
        assert last["attempt_id"] == before[-1]["attempt_id"]
        assert last["termination_reason"] == before[-1]["failure"]["message"]
        assert not refine.run(project, potential)["summary"]
        assert project.history() == before


@pytest.mark.parametrize("wrong", ["shift", "settings"])
@pytest.mark.parametrize("exception", [True, False])
def test_unrelated_stop_does_not_suppress_relaxation(manuscript_project, monkeypatch, wrong, exception):
    from dataclasses import replace

    from ase.calculators.emt import EMT

    path, _, potential, _ = manuscript_project
    monkeypatch.setattr(refine, "make_summary_figures", lambda *a, **kw: None)
    settings = calm.RelaxSettings(fmax=1e-8, steps=1, relax_cell=False)
    monkeypatch.setattr(refine, "RELAX_SETTINGS", settings)
    calculate = calm.Project.calculate

    def unrelated(self, source, **kwargs):
        if kwargs["operation"] != "relax_interface":
            return calculate(self, source, **kwargs)
        if wrong == "shift":
            u, v = source.settings.translation
            source = source.candidate.build(settings=replace(source.settings, translation=((u + .25) % 1, v)))
        else:
            kwargs["settings"] = replace(settings, steps=2)
        if exception:
            def fail(*args, **kw):
                raise RuntimeError("unrelated optimizer")

            with monkeypatch.context() as patch:
                patch.setattr(EMT, "calculate", fail)
                with pytest.raises(calm.CalculationError):
                    calculate(self, source, **kwargs)
        else:
            assert not calculate(self, source, **kwargs).converged
        raise calm.CalculationError("pause before approved work")

    with calm.open_project(path, create=False) as project, monkeypatch.context() as patch:
        patch.setattr(calm.Project, "calculate", unrelated)
        refine.run(project, potential)
        before = project.history()
        assert before[-1]["status"] == ("failed" if exception else "completed")
    with calm.open_project(path, create=False) as project:
        for include in (False, True):
            row, = project.progress(refine.PLAN_NAME, include_results=include)["rows"]
            assert row["next_stage"] == "relaxation"
            assert row["stages"]["relaxation"]["last_attempt"] is None
        refine.run(project, potential)
        genuine = project.history()[-1]
        assert genuine["attempt_id"] != before[-1]["attempt_id"]
        assert genuine["result_status"] == "nonconverged"
        row, = project.progress(refine.PLAN_NAME, include_results=True)["rows"]
        source = row["stages"]["registry"]["result"].require_best_interface()
        with pytest.raises(calm.CalculationError, match="pause"):
            unrelated(project, source, operation="relax_interface", name=genuine["requested_name"], settings=settings)
        # An identical anonymous calculation does not own the named stop.
        with project.record():
            repeat = calm.relax_interface(source, potential=potential, settings=settings)
        assert project.lineage(repeat).root_content_id == project.lineage(genuine["saved_name"]).root_content_id
        history = project.history()
    with calm.open_project(path, create=False) as project:
        for include in (False, True):
            row, = project.progress(refine.PLAN_NAME, include_results=include)["rows"]
            last = row["stages"]["relaxation"]["last_attempt"]
            for key in ("attempt_id", "saved_name", "termination_reason"):
                assert last[key] == genuine[key]
            assert "terminal_eV" not in row
        refine.run(project, potential)
        assert project.history() == history


def test_secondary_index_bound_recomputes_the_pooled_front(tmp_path, monkeypatch):
    from itertools import product

    from tests.unit.interface.test_orientation_sweep import _oracle

    cuts = [(1, 0, 0), (1, 1, 0), (1, 1, 1)]
    pairs = list(product(cuts, repeat=2))
    settings = calm.SearchSettings(max_supercell_index=8, max_candidates=250, max_principal_strain=0.15)
    with calm.open_project(tmp_path) as project:
        study = project.orientations("cu-ni", calm.tutorial_structure("cu"), calm.tutorial_structure("ni"),
                                     layers=3, settings=settings)
        study.extend(pairs).require_complete()
        names = [study.search_name(pair) for pair in pairs]
    with calm.open_project(tmp_path, read_only=True) as project:
        searches = {name: project.load(name) for name in names}
        pool = [candidate for search in searches.values() for candidate in search]
        eligible = [candidate for candidate in pool if candidate.k_b <= 5]
        assert (len(pool), len(eligible)) == (189, 65)
        monkeypatch.setattr(refine, "CANDIDATE_SCOPE", "global_pareto")
        for limit, members in ((None, pool), (5, eligible)):
            monkeypatch.setattr(refine, "GLOBAL_MAX_K_B", limit)
            front = refine.select_candidate_rows(project, searches)
            expected = {c.occurrence_id: c for c, keep in zip(members, _oracle(members), strict=True) if keep}
            assert len(front) == len(expected) == 6
            assert {r["occurrence_id"] for r in front} == expected.keys()
            assert {r["pooled_population_size"] for r in front} == {len(members)}
            for row in front:
                candidate = expected[row["occurrence_id"]]
                assert (row["rank"], row["is_pareto"]) == (candidate.rank, candidate.is_pareto)
            if limit is None:
                assert sum(c.k_b <= 5 for c in expected.values()) == 5
                assert sum(c.n_atoms == 6 for c in expected.values()) == 4


def test_restart_approved_constrained_plan_without_preview(manuscript_project, monkeypatch):
    path, _, potential, name = manuscript_project
    monkeypatch.setattr(refine, "CANDIDATE_SCOPE", "global_pareto")
    monkeypatch.setattr(refine, "GLOBAL_MAX_K_B", 2)
    monkeypatch.setattr(refine, "make_summary_figures", lambda *args, **kw: None)
    preview = refine.OUTPUT_DIR / "selection-plan.csv"
    with calm.open_project(path, create=False) as project:
        refine.run(project, selection_only=True)
        proposed, = rows(preview)
        refine.run(project, save_plan=True)
        preview.unlink()
        count = sum(c.k_b <= 2 for c in project.load(name))

    def forbidden(*args, **kwargs):
        pytest.fail("Restart reconstructed the workload")

    monkeypatch.setattr(refine, "select_candidate_rows", forbidden)
    monkeypatch.setattr(refine, "registry_controls", forbidden)
    monkeypatch.setattr(refine, "GLOBAL_MAX_K_B", None)
    with calm.open_project(path, create=False) as project:
        result = refine.run(project, potential)
        saved, = result["selected_candidates"]
        assert saved["occurrence_id"] == proposed["occurrence_id"]
        assert saved["candidate_snapshot_uid"] == proposed["candidate_snapshot_uid"]
        assert saved["analysis_cohort"] == "global_pareto" and saved["max_k_b"] == 2
        assert saved["pooled_pareto"] and saved["pooled_population_size"] == count
        assert saved["pooled_rank"] == int(proposed["pooled_rank"])
        assert saved["rank"] == int(proposed["rank"])
        assert not preview.exists()


def test_saved_plan_rejects_incorrect_ordered_cuts(manuscript_project, monkeypatch):
    path, _, potential, name = manuscript_project
    with calm.open_project(path, create=False) as project:
        refine.run(project, selection_only=True)
        refine.run(project, save_plan=True)
        before = project.history()
        monkeypatch.setattr(refine, "SEARCH_ORIENTATIONS", {name: ((1, 0, 0), (1, 1, 0))})
        with pytest.raises(ValueError, match="Saved cut"):
            refine.run(project, potential)
        assert project.history() == before


def test_approval_preserves_preplan_stopped_checkpoint(manuscript_project, monkeypatch):
    path, _, potential, name = manuscript_project
    monkeypatch.setattr(refine, "RELAX_SETTINGS", calm.RelaxSettings(fmax=1e-8, steps=1, relax_cell=False))
    monkeypatch.setattr(refine, "make_summary_figures", lambda *a, **kw: None)
    with calm.open_project(path, create=False) as project:
        search = project.load(name)
        row, = refine.select_candidate_rows(project, {name: search})
        key = "lif100-li2o100-" + row["occurrence_id"][-16:]
        candidate = search.by_occurrence_id(row["occurrence_id"])
        built = candidate.build(settings=refine.BUILD_SETTINGS)
        project.save(built, name=stage_name(key, "built"))
        scan = project.calculate(built, operation="scan_strain_partition", settings=refine.STRAIN_PARTITION_SETTINGS,
                                 name=stage_name(key, "strain"))
        registry = project.calculate(scan.require_best_interface(), operation="search_registry",
                                     settings=refine.registry_controls(row, 0), name=stage_name(key, "registry"))
        stop = project.calculate(registry.require_best_interface(), operation="relax_interface",
                                 settings=refine.RELAX_SETTINGS, name=stage_name(key, "relaxation"))
        assert not stop.converged
        before = project.history()
        refine.run(project, selection_only=True)
        refine.run(project, save_plan=True)
    with calm.open_project(path, create=False) as project:
        failed, = refine.run(project, potential)["failures"]
        assert failed["candidate_key"] == key
        assert failed["relaxation_snapshot_name"] == stage_name(key, "relaxation-attempt-1")
        assert project.history() == before
