"""M07A1 immutable declarations, preflight, and persisted campaign snapshots."""

from __future__ import annotations

import subprocess
import sys

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.project.campaign_declarations import Campaign
from calm import CampaignBuildSelection, CampaignDeclarationCase as CampaignCase, CampaignDeclarationSettings as CampaignSettings
from calm.public.inputs.potentials import Potential
from calm.public.inputs.settings import BuildSettings, SearchSettings
from calm.public.errors import ProjectPersistenceError
from calm.project.snapshot_project import SnapshotProject


@pytest.fixture(scope="module")
def surfaces():
    from calm.bulk.material import Material
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure
    cu = Material.from_ase(tutorial_structure("cu"))
    ni = Material.from_ase(tutorial_structure("ni"))
    return (
        generate_surfaces(cu, miller=(1, 0, 0), layers=2, vacuum=8.).one(),
        generate_surfaces(ni, miller=(1, 0, 0), layers=2, vacuum=8.).one(),
    )


def test_typed_declarations_are_immutable_and_validate_build_modes(surfaces):
    a, b = surfaces
    dimensions = {"orientation": "100"}
    case = CampaignCase(name="cu-ni", surface_a=a, surface_b=b, dimensions=dimensions,
                        build_settings=BuildSettings(gap=2.4))
    dimensions["orientation"] = "changed"
    assert case.dimensions["orientation"] == "100"
    with pytest.raises(TypeError):
        case.dimensions["x"] = "bad"
    assert CampaignBuildSelection("pareto_top", n=2).mode == "pareto_top"
    assert CampaignBuildSelection("top", n=1, by="d_area").by == "d_area"
    explicit = CampaignBuildSelection("explicit", occurrence_ids=("occ:a", "occ:b"))
    assert explicit.to_dict()["occurrence_ids"] == ["occ:a", "occ:b"]
    with pytest.raises(ValueError):
        CampaignBuildSelection("explicit", occurrence_ids=("occ:a", "occ:a"))
    with pytest.raises(ValueError):
        CampaignSettings(stages=("build",))


def test_campaign_declaration_direct_and_exact_name_resolution_dedup_roundtrip(tmp_path, surfaces):
    a, b = surfaces
    path = tmp_path / "campaign.calm"
    settings = CampaignSettings(stages=("search",), search_settings=SearchSettings(max_atoms=100))
    case_a = CampaignCase(name="pair-1", surface_a=a, surface_b=b, dimensions={"batch": "x"})
    case_b = CampaignCase(name="pair-2", surface_a=a, surface_b=b)
    with calm.open_project(path) as project:
        assert isinstance(project, SnapshotProject)
        project.save(a, name="a")
        project.save(b, name="b")
        named = CampaignCase(name="named", surface_a="a", surface_b="b")
        first = project.create_campaign(name="study", cases=(case_a, case_b), settings=settings)
        assert first.cases[0].name == "pair-1"
        loaded = project.load("study")
        assert isinstance(loaded, Campaign)
        assert tuple(case.name for case in loaded.cases) == ("pair-1", "pair-2")
        assert loaded.cases[0].surface_a.scientific_id == a.scientific_id
        assert loaded.effective_settings[0].search_settings.max_atoms == 100
        # A separate declaration proving that exact saved names are resolved at
        # creation time into actual retained Surface dependencies.
        named_campaign = project.create_campaign(name="named-study", cases=(named,), settings=settings)
        assert isinstance(named_campaign.cases[0].surface_a, type(a))
        again = project.create_campaign(name="study", cases=(case_a, case_b), settings=settings)
        assert again.declaration_id == first.declaration_id
        assert len(project.lineage("study").nodes) < 10  # shared surfaces deduplicate
        with pytest.raises(ProjectPersistenceError):
            project.create_campaign(name="study", cases=(case_b,), settings=settings)
        with pytest.raises(ValueError):
            project.create_campaign(name="bad", cases=(case_a, case_a), settings=settings)
    script = (
        "import sys,calm; p=calm.open_project(sys.argv[1]); c=p.load('study'); "
        "print(c.declaration_id,','.join(x.name for x in c.cases)); p.close()"
    )
    result = subprocess.run([sys.executable, "-c", script, str(path)], check=True,
                            capture_output=True, text=True)
    assert result.stdout.strip().endswith("pair-1,pair-2")


def test_preflight_rejects_contradictions_unused_controls_and_missing_prerequisites(surfaces):
    a, b = surfaces
    case = CampaignCase(name="c", surface_a=a, surface_b=b)
    with pytest.raises(ValueError, match="explicit build_selection"):
        CampaignSettings(stages=("search", "build"))
    with pytest.raises(ValueError, match="refine stage"):
        CampaignSettings(stages=("search",), strain_settings=calm.StrainPartitionSettings(
            target_metric="potential_energy_density_eV_per_A2"))
    with pytest.raises(ValueError, match="Potential specification"):
        CampaignSettings(stages=("search", "relax"))
    with pytest.raises(ValueError, match="requires energy_convention"):
        CampaignCase(name="bad", surface_a=a, surface_b=b,
                     reference_settings=calm.ReferenceEnergySettings())
    assert case.name == "c"


def test_creation_and_loading_do_not_initialize_potential_or_execute_calculations(tmp_path, surfaces, monkeypatch):
    a, b = surfaces
    called = []
    def forbidden(*_args, **_kwargs):
        called.append(True)
        raise AssertionError("calculator execution during declaration persistence")
    monkeypatch.setattr(Potential, "calculator", forbidden)
    case = CampaignCase(name="calculator-declared", surface_a=a, surface_b=b)
    settings = CampaignSettings(stages=("search",), search_settings=SearchSettings(max_atoms=100),
                                potential=Potential("ase", "EMT"))
    path = tmp_path / "lazy.calm"
    with calm.open_project(path) as project:
        project.create_campaign(name="lazy", cases=(case,), settings=settings)
        restored = project.load("lazy")
        assert restored.cases[0].potential.to_spec()["model"] == "EMT"
    assert called == []


def test_campaign_search_build_execution_and_build_only_from_initial_search(tmp_path, surfaces):
    from calm.interface.search import search_interfaces
    from calm.public.inputs.settings import BuildSettings

    a, b = surfaces
    search = search_interfaces(a, b, max_principal_strain=.1, max_atoms=100,
                               max_supercell_index=2, max_candidates=4,
                               surface_symmetry_mode="identity_only")
    selection_modes = (
        CampaignBuildSelection("pareto_top", n=1),
        CampaignBuildSelection("top", n=1, by="score"),
        CampaignBuildSelection("explicit", occurrence_ids=(search.candidates[0].occurrence_id,)),
    )
    with calm.open_project(tmp_path / "execute.calm") as project:
        project.save(a, name="a")
        project.save(b, name="b")
        for index, selection in enumerate(selection_modes):
            case = CampaignCase(name=f"build-{index}", surface_a=a, surface_b=b,
                                initial_search=search)
            settings = CampaignSettings(stages=("build",), build_selection=selection,
                                        build_settings=BuildSettings(gap=2.4, periodic_gap=2.4))
            # Build-only declarations consume the exact explicitly supplied search.
            campaign = project.create_campaign(name=f"build-{index}", cases=(case,), settings=settings)
            report = campaign.run()
            assert report.status == "completed"
            assert len(report.cases[0].stages[-1].results) == 1

        search_case = CampaignCase(name="search", surface_a=a, surface_b=b)
        search_campaign = project.create_campaign(name="search-only", cases=(search_case,),
            settings=CampaignSettings(stages=("search",), search_settings=SearchSettings(
                max_principal_strain=.1, max_atoms=100, max_supercell_index=2,
                max_candidates=4, surface_symmetry_mode="identity_only")))
        result = search_campaign.run()
        assert result.cases[0].stages[0].results[0].scientific_id == search.scientific_id
        assert search_campaign.run().attempt == 2
        assert len(search_campaign.reports()) == 2


def test_managed_relaxation_explicit_input_parity_persistence_and_resume_guard(tmp_path):
    from calm.interface.refinement.relaxation import relax_interface
    from calm.public.inputs.settings import RelaxSettings
    from calm.bulk.material import Material
    from calm.bulk.optimization import optimize_bulk
    from calm.interface.search import search_interfaces
    from calm.public.inputs.settings import BuildSettings
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure

    potential = Potential("ase", "EMT", device=None, options={"asap_cutoff": False})
    materials = tuple(
        optimize_bulk(Material.from_ase(tutorial_structure(name)), calculator=potential.calculator(),
                      relax_cell=False, steps=100).material
        for name in ("cu", "ni")
    )
    assert all(material is not None for material in materials)
    surfaces = tuple(generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
                     for material in materials)
    search = search_interfaces(*surfaces, max_principal_strain=.05, max_atoms=100,
        max_supercell_index=2, max_candidates=1, surface_symmetry_mode="identity_only")
    interface = search.best.build(settings=BuildSettings(alpha=.4, gap=2.4,
                                                         periodic_gap=9.0, translation=(.2, .35)))
    settings = RelaxSettings(fmax=.02, steps=35, relax_cell=False)
    standalone = relax_interface(interface, potential=potential, settings=settings)
    case = CampaignCase(name="explicit-relax", surface_a=interface.surface_a,
                        surface_b=interface.surface_b, initial_interfaces=(interface,))
    declaration_settings = CampaignSettings(stages=("relax",), relax_settings=settings,
                                            potential=potential)
    with calm.open_project(tmp_path / "relax-explicit.calm") as project:
        campaign = project.create_campaign(name="explicit-relax", cases=(case,), settings=declaration_settings)
        report = campaign.run()
        assert report.status == ("completed" if standalone.converged else "failed")
        managed = report.cases[0].stages[0].results[0]
        assert type(managed).__name__ == "RelaxationResult"
        assert managed.converged is standalone.converged
        assert managed.status == standalone.status
        assert managed.input_interface.scientific_id == standalone.input_interface.scientific_id
        assert managed.terminal_interface.scientific_id == standalone.terminal_interface.scientific_id
        assert managed.n_steps == standalone.n_steps
        assert managed.max_force_eV_per_A == pytest.approx(standalone.max_force_eV_per_A, abs=1e-12)
        assert managed.calculator_evidence["calculator_uid"] == standalone.calculator_evidence["calculator_uid"]

        persisted = campaign.reports()[0].cases[0].stages[0]
        restored = persisted.results[0]
        assert restored.status == managed.status
        assert restored.terminal_interface.scientific_id == managed.terminal_interface.scientific_id
        assert restored.calculator_evidence["calculator_uid"] == managed.calculator_evidence["calculator_uid"]
        attempt_count = len(project._store.campaign_runs(campaign.declaration_id))
        with pytest.raises(ValueError, match="resume=True is temporarily unsupported"):
            campaign.run(resume=True)
        assert len(project._store.campaign_runs(campaign.declaration_id)) == attempt_count


def test_managed_relaxation_after_search_build_and_nonconvergence_evidence(tmp_path, surfaces):
    from calm.public.inputs.settings import BuildSettings, RelaxSettings

    a, b = surfaces
    potential = Potential("ase", "EMT", options={"asap_cutoff": False})
    case = CampaignCase(name="built-relax", surface_a=a, surface_b=b)
    settings = CampaignSettings(
        stages=("search", "build", "relax"),
        search_settings=SearchSettings(max_principal_strain=.1, max_atoms=100,
            max_supercell_index=2, max_candidates=1, surface_symmetry_mode="identity_only"),
        build_selection=CampaignBuildSelection("top", n=1),
        build_settings=BuildSettings(gap=2.4, periodic_gap=2.4),
        relax_settings=RelaxSettings(fmax=.02, steps=35, relax_cell=False),
        potential=potential,
    )
    with calm.open_project(tmp_path / "relax-built.calm") as project:
        campaign = project.create_campaign(name="built-relax", cases=(case,), settings=settings)
        report = campaign.run()
        assert report.status in {"completed", "failed"}
        assert tuple(stage.stage for stage in report.cases[0].stages) == ("search", "build", "relax")
        relaxed = report.cases[0].stages[-1]
        assert len(relaxed.results) == 1
        assert type(relaxed.results[0]).__name__ == "RelaxationResult"

        nonconverged_settings = CampaignSettings(
            stages=("relax",), potential=potential,
            relax_settings=RelaxSettings(fmax=1e-14, steps=1, relax_cell=False),
        )
        source = report.cases[0].stages[1].results[0]
        explicit = CampaignCase(name="limited-relax", surface_a=a, surface_b=b,
                                initial_interfaces=(source,))
        limited = project.create_campaign(name="limited-relax", cases=(explicit,), settings=nonconverged_settings)
        failed = limited.run()
        assert failed.status == "failed"
        outcome = failed.cases[0].stages[0]
        assert outcome.status == "failed"
        evidence = outcome.results[0]
        assert evidence.status == "nonconverged"
        assert evidence.converged is False and evidence.interface is None
        assert evidence.terminal_interface is not None
        restored = limited.reports()[0].cases[0].stages[0].results[0]
        assert restored.status == "nonconverged"
        assert restored.terminal_interface.scientific_id == evidence.terminal_interface.scientific_id


def test_managed_refinement_parity_sequential_relaxation_and_persistence(tmp_path):
    from calm.bulk.material import Material
    from calm.bulk.optimization import optimize_bulk
    from calm.interface.refinement.registry_search import search_registry
    from calm.interface.refinement.scan import scan_strain_partition
    from calm.interface.search import search_interfaces
    from calm.public.inputs.settings import (
        BuildSettings, EnergyConvention, RegistrySettings, RelaxSettings,
        StrainPartitionSettings,
    )
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure

    # Construct optimized Cu/Ni sources with the exact ASE EMT spec used by
    # managed operations (ASE EMT's default asap_cutoff option is explicit).
    potential = Potential("ase", "EMT", device=None, options={"asap_cutoff": False})
    materials = tuple(
        optimize_bulk(Material.from_ase(tutorial_structure(element)),
                      calculator=potential.calculator(), relax_cell=False, steps=100).material
        for element in ("cu", "ni")
    )
    surfaces = tuple(generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
                     for material in materials)
    interface_search = search_interfaces(*surfaces, max_principal_strain=.05, max_atoms=100,
        max_supercell_index=2, max_candidates=1, surface_symmetry_mode="identity_only")
    initial = interface_search.best.build(settings=BuildSettings(
        alpha=.4, gap=2.6, periodic_gap=5.0, translation=(.2, .3)))
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    raw_settings = StrainPartitionSettings("potential_energy_density_eV_per_A2", alphas=(0.0, .5, 1.0))
    gamma_settings = StrainPartitionSettings("gamma_eV_per_A2", alphas=(0.0, .5, 1.0))
    registry_settings = RegistrySettings(steps=5, translation_step=.04, seed=41)

    expected_raw = scan_strain_partition(initial, potential=potential, settings=raw_settings)
    expected_gamma = scan_strain_partition(initial, potential=potential, settings=gamma_settings,
                                           convention=convention)
    expected_registry = search_registry(initial, potential=potential, settings=registry_settings)
    assert expected_raw.status == expected_gamma.status == expected_registry.status == "completed"
    assert all(point.references is not None for point in expected_gamma.points)
    expected_scan_then_registry = search_registry(expected_raw.best_interface,
        potential=potential, settings=registry_settings)

    with calm.open_project(tmp_path / "refinement.calm") as project:
        def run_refinement(name, **controls):
            case = CampaignCase(name=name, surface_a=surfaces[0], surface_b=surfaces[1],
                                initial_interfaces=(initial,))
            settings = CampaignSettings(stages=("refine",), potential=potential, **controls)
            return project.create_campaign(name=name, cases=(case,), settings=settings)

        raw_campaign = run_refinement("raw-refine", strain_settings=raw_settings)
        raw_report = raw_campaign.run()
        raw_managed = raw_report.cases[0].stages[0].results[0]
        assert type(raw_managed).__name__ == "StrainPartitionScan"
        assert [point.interface.scientific_id for point in raw_managed.points] == [
            point.interface.scientific_id for point in expected_raw.points]
        assert [point.objective_value for point in raw_managed.points] == pytest.approx(
            [point.objective_value for point in expected_raw.points], abs=1e-12)
        assert raw_managed.best_interface.scientific_id == expected_raw.best_interface.scientific_id

        gamma_campaign = run_refinement("gamma-refine", strain_settings=gamma_settings,
                                        strain_convention=convention)
        gamma_report = gamma_campaign.run()
        gamma_managed = gamma_report.cases[0].stages[0].results[0]
        assert gamma_managed.status == "completed"
        assert [point.objective_value for point in gamma_managed.points] == pytest.approx(
            [point.objective_value for point in expected_gamma.points], abs=1e-12)
        assert [point.references.target_interface_id for point in gamma_managed.points] == [
            point.references.target_interface_id for point in expected_gamma.points]

        registry_campaign = run_refinement("registry-refine", registry_settings=registry_settings)
        registry_report = registry_campaign.run()
        registry_managed = registry_report.cases[0].stages[0].results[0]
        assert registry_managed.operation_id == expected_registry.operation_id
        assert registry_managed.best_interface.scientific_id == expected_registry.best_interface.scientific_id
        assert registry_managed.best_point.objective_value == pytest.approx(
            expected_registry.best_point.objective_value, abs=1e-12)
        assert [record.to_dict() for record in registry_managed.proposal_trace] == [
            record.to_dict() for record in expected_registry.proposal_trace]

        sequential = run_refinement("sequential-refine", strain_settings=raw_settings,
                                    registry_settings=registry_settings)
        seq_report = sequential.run()
        scan_managed, registry_seq_managed = seq_report.cases[0].stages[0].results
        assert scan_managed.best_interface.scientific_id == expected_raw.best_interface.scientific_id
        assert registry_seq_managed.source_interface.scientific_id == expected_raw.best_interface.scientific_id
        assert registry_seq_managed.best_interface.scientific_id == expected_scan_then_registry.best_interface.scientific_id
        assert [record.to_dict() for record in registry_seq_managed.proposal_trace] == [
            record.to_dict() for record in expected_scan_then_registry.proposal_trace]

        persisted_results = sequential.reports()[0].cases[0].stages[0].results
        assert [type(item).__name__ for item in persisted_results] == [
            "StrainPartitionScan", "RegistrySearchResult"]
        assert persisted_results[0].best_interface.scientific_id == scan_managed.best_interface.scientific_id
        assert [record.to_dict() for record in persisted_results[1].proposal_trace] == [
            record.to_dict() for record in registry_seq_managed.proposal_trace]

        relax_case = CampaignCase(name="refine-relax", surface_a=surfaces[0], surface_b=surfaces[1],
                                  initial_interfaces=(initial,))
        refine_relax = project.create_campaign(name="refine-relax", cases=(relax_case,), settings=
            CampaignSettings(stages=("refine", "relax"), potential=potential,
                strain_settings=raw_settings, relax_settings=RelaxSettings(fmax=.05, steps=10)))
        chained = refine_relax.run()
        assert chained.cases[0].stages[0].status == "completed"
        assert chained.cases[0].stages[1].inputs[0].scientific_id == expected_raw.best_interface.scientific_id


def test_managed_partial_refinement_retains_evidence_and_halts_dependents(tmp_path, monkeypatch):
    from calm.bulk.material import Material
    from calm.bulk.optimization import optimize_bulk
    from calm.interface.refinement import scan as scan_module
    from calm.interface.refinement.scan import scan_strain_partition
    from calm.interface.search import search_interfaces
    from calm.public.inputs.settings import RegistrySettings, RelaxSettings, StrainPartitionSettings
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure

    potential = Potential("ase", "EMT", device=None, options={"asap_cutoff": False})
    materials = tuple(optimize_bulk(Material.from_ase(tutorial_structure(element)),
        calculator=potential.calculator(), relax_cell=False, steps=100).material for element in ("cu", "ni"))
    surfaces = tuple(generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
                     for material in materials)
    search = search_interfaces(*surfaces, max_principal_strain=.05, max_atoms=100,
        max_supercell_index=2, max_candidates=1, surface_symmetry_mode="identity_only")
    interface = search.best.build()
    complete = scan_strain_partition(interface, potential=potential,
        settings=StrainPartitionSettings("potential_energy_density_eV_per_A2", alphas=(0.0, .5, 1.0)))
    # Preserve valid samples while adding failure evidence in the middle alpha.
    from dataclasses import replace as dataclass_replace
    from calm.interface.refinement.scan import StrainPartitionSample
    points = (complete.points[0], StrainPartitionSample(
        alpha=.5, interface=complete.points[1].interface, status="failed",
        total_energy_eV=None, area_A2=complete.points[1].area_A2,
        objective_value=None, objective_units=None,
        _scientific_state=complete.points[1].scientific_state,
        failure="injected midpoint failure"), complete.points[2])
    partial = dataclass_replace(complete, points=points, best_point=complete.points[0], status="partial")
    monkeypatch.setattr(scan_module, "scan_strain_partition", lambda *_args, **_kwargs: partial)
    case = CampaignCase(name="partial-refine", surface_a=surfaces[0], surface_b=surfaces[1],
                        initial_interfaces=(interface,))
    settings = CampaignSettings(stages=("refine", "relax"), potential=potential,
        strain_settings=complete.settings, registry_settings=RegistrySettings(steps=2, seed=5),
        relax_settings=RelaxSettings(steps=2))
    with calm.open_project(tmp_path / "partial-refine.calm") as project:
        campaign = project.create_campaign(name="partial-refine", cases=(case,), settings=settings)
        report = campaign.run()
        refinement, relaxation = report.cases[0].stages
        assert refinement.status == "failed"
        assert len(refinement.results) == 1
        assert refinement.results[0].status == "partial"
        assert refinement.results[0].best_interface is not None
        assert relaxation.status == "not_run"
        restored = campaign.reports()[0].cases[0].stages[0].results[0]
        assert restored.status == "partial"
        assert restored.best_interface.scientific_id == complete.best_interface.scientific_id
        attempts_before = len(project._store.campaign_runs(campaign.declaration_id))
        with pytest.raises(ValueError, match="refinement or relaxation"):
            campaign.run(resume=True)
        assert len(project._store.campaign_runs(campaign.declaration_id)) == attempts_before


def test_campaign_failure_policies_empty_selection_and_unsupported_stage(surfaces):
    a, b = surfaces
    selection = CampaignBuildSelection("top", n=1)
    case = CampaignCase(name="failed-build", surface_a=a, surface_b=b)
    build = CampaignSettings(stages=("search", "build"), build_selection=selection,
                             search_settings=SearchSettings(max_candidates=0, max_atoms=100,
                                 max_supercell_index=2, surface_symmetry_mode="identity_only"))
    with calm.open_project(__import__("tempfile").mkdtemp() + "/fail.calm") as project:
        campaign = project.create_campaign(name="empty", cases=(case,), settings=build)
        failed = campaign.run()
        assert failed.status == "failed"
        assert failed.cases[0].stages[0].status == "completed"
        assert failed.cases[0].stages[1].status == "failed"
        with pytest.raises(ValueError):
            project.create_campaign(name="unsupported-stage", cases=(case,),
                settings=CampaignSettings(stages=("search", "relax"), potential=Potential("ase", "EMT"))).run()


def test_campaign_failure_handling_raise_record_skip_and_resume_reuses_search(tmp_path, surfaces, monkeypatch):
    import calm.interface.search as search_module
    a, b = surfaces
    case = CampaignCase(name="case", surface_a=a, surface_b=b)
    settings = CampaignSettings(stages=("search",), search_settings=SearchSettings(
        max_atoms=100, max_supercell_index=2, max_candidates=4,
        surface_symmetry_mode="identity_only"), on_error="record")
    with calm.open_project(tmp_path / "failures.calm") as project:
        campaign = project.create_campaign(name="recover", cases=(case,), settings=settings)
        original = search_module.search_interfaces
        calls = []
        def fail_once(*args, **kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("injected search failure")
            return original(*args, **kwargs)
        monkeypatch.setattr(search_module, "search_interfaces", fail_once)
        failed = campaign.run()
        assert failed.status == "failed"
        assert campaign.reports()[0].cases[0].stages[0].status == "failed"
        resumed = campaign.run(resume=True)
        assert resumed.status == "completed" and resumed.attempt == 2
        assert len(calls) == 2
        assert campaign.reports()[0].status == "failed"
        assert campaign.reports()[1].status == "completed"


def test_search_stage_failure_policies_and_interruption_resume(tmp_path, surfaces, monkeypatch):
    import calm.interface.search as search_module
    original = search_module.search_interfaces
    a, b = surfaces
    case = CampaignCase(name="case", surface_a=a, surface_b=b)
    settings = CampaignSettings(stages=("search",), search_settings=SearchSettings(
        max_atoms=100, max_supercell_index=2, max_candidates=4,
        surface_symmetry_mode="identity_only"), on_error="skip")
    project = calm.open_project(tmp_path / "skip.calm")
    campaign = project.create_campaign(name="skip", cases=(case,), settings=settings)
    monkeypatch.setattr(search_module, "search_interfaces", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("skip me")))
    skipped = campaign.run()
    assert skipped.status == "skipped" and skipped.cases[0].status == "skipped"
    project.close()

    interrupted_project = calm.open_project(tmp_path / "interrupted.calm")
    campaign = interrupted_project.create_campaign(name="interrupt", cases=(case,),
        settings=CampaignSettings(stages=("search",), search_settings=settings.search_settings, on_error="record"))
    count = []
    def fail_once(*args, **kwargs):
        count.append(1)
        if len(count) == 1:
            raise RuntimeError("injected interrupted-state retry")
        return original(*args, **kwargs)
    monkeypatch.setattr(search_module, "search_interfaces", fail_once)
    failed = campaign.run()
    assert failed.status == "failed"
    report = campaign.run(resume=True)
    assert report.status == "completed" and report.attempt == 2
    interrupted_project.close()
