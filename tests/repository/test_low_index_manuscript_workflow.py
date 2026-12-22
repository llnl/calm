"""Bounded, calculator-backed qualification of the manuscript entry points."""

from __future__ import annotations

import csv
import sqlite3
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
from examples.research._low_index_manuscript import stage_name, study_command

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
        assert summary["unrelaxed_energy_eV"] == pytest.approx(registry.best_point.total_energy_eV, abs=1e-12)
        assert summary["relaxation_energy_eV_per_atom"] == pytest.approx(
            (energy.total_energy_eV - registry.best_point.total_energy_eV) / built.n_atoms, abs=1e-12)
        assert summary["terminal_energy_snapshot_uid"] == project.lineage(energy_name).root_content_id
        partial.run(project, SimpleNamespace(candidate_table=output / "candidates-all.csv",
                    results_dir=refine.OUTPUT_DIR, output_dir=output / "partial", watch=None,
                    summary_only=True, show_legend=False))

    component_rows = rows(output / "candidates-strain-components.csv")
    assert len(component_rows) == search.n_admitted
    for row in component_rows:
        assert float(row["strain_norm"]) ** 2 == pytest.approx(
            float(row["isotropic_strain_norm"]) ** 2 + float(row["deviatoric_strain_norm"]) ** 2,
            abs=1e-14)
    partial_row, = rows(output / "partial" / "partial-relaxation-energy-summary.csv")
    for field in ("search_uid", "registry_snapshot_uid", "relaxation_result_uid", "terminal_energy_snapshot_uid"):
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

    for operation in ("scan_strain_partition", "search_registry", "relax_interface", "evaluate_energy"):
        monkeypatch.setattr(refine, operation, must_not_run)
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

    def fail_first(interface, **kwargs):
        attempted.append(project.lineage(interface).root_content_id)
        if len(attempted) == 1:
            raise calm.CalculationError("terminal evaluation failed")
        return calm.evaluate_energy(interface, **kwargs)

    monkeypatch.setattr(refine, "evaluate_energy", fail_first)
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
        candidates = partial.candidate_index(output / "candidates-all.csv")
        _, _, selected, complete, warnings = partial.collect_snapshots(project, candidates)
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

    def unexpected(*args, **kwargs):
        pytest.fail("Retry reran an already saved calculation")

    for operation in ("scan_strain_partition", "search_registry", "relax_interface"):
        monkeypatch.setattr(refine, operation, unexpected)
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
    if outcome == "failed":
        def fail(*args, **kwargs):
            raise calm.CalculationError("optimizer failed")

        monkeypatch.setattr(refine, "relax_interface", fail)
    else:
        settings = calm.RelaxSettings(fmax=1e-8, steps=1, relax_cell=False)
        monkeypatch.setattr(refine, "RELAX_SETTINGS", settings)

    def unexpected(*args, **kwargs):
        pytest.fail("Energy requested without a converged relaxation")

    monkeypatch.setattr(refine, "evaluate_energy", unexpected)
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
            saved = project.load(stage_name(key, "relaxation"))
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

    def unexpected(*args, **kwargs):
        pytest.fail("Started registry search with a partial scan")

    monkeypatch.setattr(EMT, "get_potential_energy", fail_midpoint)
    monkeypatch.setattr(refine, "search_registry", unexpected)
    with calm.open_project(project_dir) as project:
        with pytest.raises(RuntimeError, match="Incomplete strain scan .*partial"):
            refine.run(project, potential)
        assert sampled == [0.0, 0.5, 1.0]
        assert not any(name.endswith("-strain") for name in project.names())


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
