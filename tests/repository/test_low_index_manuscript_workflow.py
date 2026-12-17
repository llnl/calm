"""Bounded, calculator-backed qualification of the manuscript entry points."""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

import calm
from calm.project.snapshot_project import open_existing_snapshot_project
from examples.research import lif_li2o_low_index_dedup_comparison as dedup
from examples.research import lif_li2o_low_index_pareto as producer
from examples.research import lif_li2o_low_index_redundancy_audit as audit
from examples.research import lif_li2o_low_index_refine_relax as refine
from examples.research import lif_li2o_low_index_strain_components as components
from examples.research import lif_li2o_plot_partial_refine_relax as partial
from examples.research._low_index_manuscript import stage_name


def rows(path):
    with Path(path).open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def dependencies(project, name):
    graph = project.lineage(name)
    return {(edge["role"], edge["ordinal"]): edge["dependency_id"]
            for edge in graph.edges if edge["owner_id"] == graph.root_content_id}


def test_bounded_manuscript_workflow(tmp_path, monkeypatch):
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
        components.run(project)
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
    assert (output / "pareto-strain-norm-vs-atoms.pdf").stat().st_size > 0
    assert (output / "isotropic-vs-deviatoric-strain.pdf").stat().st_size > 0

    def must_not_run(*args, **kwargs):
        pytest.fail("An exact completed calculation was rerun")

    for operation in ("scan_strain_partition", "search_registry", "relax_interface", "evaluate_energy"):
        monkeypatch.setattr(refine, operation, must_not_run)
    with calm.open_project(project_dir) as project:
        assert refine.run(project, potential)["summary"] == results["summary"]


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
