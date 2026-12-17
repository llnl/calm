"""M07A1 immutable declarations, preflight, and persisted campaign snapshots."""

from __future__ import annotations

import subprocess
import sys

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.project.campaign_declarations import Campaign
from calm import CampaignBuildSelection, CampaignCase, CampaignSettings
from calm.calculators.potential import Potential
from calm.interface.settings import BuildSettings, SearchSettings
from calm.exceptions import ProjectPersistenceError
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


def test_save_campaign_respects_explicit_case_selections(tmp_path, surfaces):
    from dataclasses import replace

    a, b = surfaces

    def search(first, second):
        return calm.search_interfaces(
            first, second, max_principal_strain=.1, max_atoms=100,
            max_supercell_index=2, max_candidates=4, surface_symmetry_mode="identity_only",
        )

    ab, ba = search(a, b), search(b, a)
    choices = tuple(
        CampaignBuildSelection("explicit", occurrence_ids=(
            result.candidates[3].occurrence_id, result.candidates[1].occurrence_id,
        ))
        for result in (ab, ba)
    )
    expected = tuple(choice.occurrence_ids for choice in choices)
    assert set(expected[0]).isdisjoint(item.occurrence_id for item in ba.candidates)
    cases = (
        CampaignCase("ab", a, b, initial_search=ab),
        CampaignCase("ba", b, a, initial_search=ba, build_selection=choices[1]),
    )
    settings = CampaignSettings(stages=("build",), build_selection=choices[0],
                                build_settings=BuildSettings(gap=2.4, periodic_gap=2.8))
    path = tmp_path / "selections.calm"
    with calm.open_project(path) as project:
        empty = project.summary()
        invalid = replace(cases[1], build_selection=choices[0])
        with pytest.raises(ValueError, match="ba selected absent candidate occurrences"):
            project.create_campaign(name="bad", cases=(cases[0], invalid), settings=settings)
        assert project.names() == ()
        assert project.summary() == empty
        campaign = project.create_campaign(name="study", cases=cases, settings=settings)
        original_edges = project.lineage("study").edges

    with calm.open_project(path) as project:
        loaded = project.load("study")
        report = loaded.run()
        assert report.status == "completed"
        assert tuple(
            tuple(item.candidate.occurrence_id for item in case.stages[0].results)
            for case in report.cases
        ) == expected
        before = project.summary()
        invalid_controls = replace(loaded.effective_settings[0], build_selection=choices[1])
        invalid = replace(loaded, effective_settings=(invalid_controls, loaded.effective_settings[1]))
        with pytest.raises(ValueError, match="ab selected absent candidate occurrences"):
            project.save(invalid, name="invalid")
        assert project.summary() == before
        project.save(loaded, name="study")
        project.save(loaded, name="alias")

    with calm.open_project(path, read_only=True) as project:
        for name in ("study", "alias"):
            saved = project.load(name)
            assert saved.declaration_id == campaign.declaration_id
            assert tuple(s.build_selection.occurrence_ids for s in saved.effective_settings) == expected
            assert project.lineage(name).edges == original_edges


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
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        project.create_campaign(name="lazy", cases=(case,), settings=settings)
        restored = project.load("lazy")
        assert restored.cases[0].potential.to_spec()["model"] == "EMT"
    assert called == []


def test_campaign_search_build_execution_and_build_only_from_initial_search(tmp_path, surfaces):
    from calm.interface.search import search_interfaces
    from calm.interface.settings import BuildSettings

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

        ambiguous = CampaignCase(name="ambiguous", surface_a=a, surface_b=b,
                                 initial_search=search,
                                 initial_interfaces=(report.cases[0].stages[-1].results[0],))
        with pytest.raises(ValueError, match="cannot combine initial_interfaces and build stage"):
            project.create_campaign(name="ambiguous", cases=(ambiguous,), settings=settings)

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
    from calm.interface.settings import RelaxSettings
    from calm.bulk.material import Material
    from calm.bulk.optimization import optimize_bulk
    from calm.interface.search import search_interfaces
    from calm.interface.settings import BuildSettings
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
    with calm.open_project(tmp_path / "relax-explicit.calm", potential=calm.Potential("ase", "EMT")) as project:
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
        with pytest.raises(ValueError, match="latest attempt"):
            campaign.run(resume=True)
        assert len(project._store.campaign_runs(campaign.declaration_id)) == attempt_count


def test_managed_relaxation_after_search_build_and_nonconvergence_evidence(tmp_path, surfaces):
    from calm.interface.settings import BuildSettings, RelaxSettings

    a, b = surfaces
    potential = Potential("ase", "EMT", device=None, options={"asap_cutoff": False})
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
    with calm.open_project(tmp_path / "relax-built.calm", potential=calm.Potential("ase", "EMT")) as project:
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
    from calm.interface.settings import (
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

    with calm.open_project(tmp_path / "refinement.calm", potential=calm.Potential("ase", "EMT")) as project:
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
    from calm.interface.settings import RegistrySettings, RelaxSettings, StrainPartitionSettings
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
    with calm.open_project(tmp_path / "partial-refine.calm", potential=calm.Potential("ase", "EMT")) as project:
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
        resumed = campaign.run(resume=True)
        assert resumed.attempt == attempts_before + 1
        assert resumed.cases[0].stages[0].status == "failed"


def test_resume_reexecutes_refinement_after_downstream_relaxation_failure(tmp_path, monkeypatch):
    from calm.interface.refinement import relaxation as relaxation_module
    from calm.interface.refinement import registry_search as registry_module
    from calm.interface.refinement import scan as scan_module
    from calm.interface.settings import RegistrySettings, RelaxSettings, StrainPartitionSettings
    from tests.unit.interface import test_standalone_strain_partition_m05a1 as fixture_module

    candidate, potential = fixture_module.potential_candidate.__wrapped__()
    interface = candidate.build()
    stage_settings = StrainPartitionSettings(
        "potential_energy_density_eV_per_A2", alphas=(0.0, .5, 1.0))
    case = CampaignCase(name="retry-refinement", surface_a=interface.surface_a,
                        surface_b=interface.surface_b, initial_interfaces=(interface,))
    registry_settings = RegistrySettings(steps=4, translation_step=.04, seed=19)
    settings = CampaignSettings(stages=("refine", "relax"), potential=potential,
        strain_settings=stage_settings, registry_settings=registry_settings,
        relax_settings=RelaxSettings(fmax=.05, steps=10),
        on_error="record")
    calls = {"scan": 0, "registry": 0, "relax": 0}
    original_scan = scan_module.scan_strain_partition
    original_registry = registry_module.search_registry
    original_relax = relaxation_module.relax_interface

    def counted_scan(*args, **kwargs):
        calls["scan"] += 1
        return original_scan(*args, **kwargs)

    def fail_relax_once(*args, **kwargs):
        calls["relax"] += 1
        if calls["relax"] == 1:
            raise RuntimeError("injected downstream failure")
        return original_relax(*args, **kwargs)

    def counted_registry(*args, **kwargs):
        calls["registry"] += 1
        return original_registry(*args, **kwargs)

    monkeypatch.setattr(scan_module, "scan_strain_partition", counted_scan)
    monkeypatch.setattr(registry_module, "search_registry", counted_registry)
    monkeypatch.setattr(relaxation_module, "relax_interface", fail_relax_once)
    with calm.open_project(tmp_path / "resume-refine.calm", potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="resume-refine", cases=(case,), settings=settings)
        first = campaign.run()
        assert first.status == "failed"
        assert first.cases[0].stages[0].status == "completed"
        assert first.cases[0].stages[1].status == "failed"
        assert calls == {"scan": 1, "registry": 1, "relax": 1}
        row = project._store.campaign_checkpoints_by_stage(first.run_id, 0, "refine")[0]
        prior = {key: row[key] for key in row}
        inputs = (interface,)
        # Check the validator against the complete ordered stage results.
        decoded_outputs = tuple(
            __import__("calm.project.storage.codecs", fromlist=["decode_stored_record"]).decode_stored_record(
                project._store.read_snapshot(item["output_content_id"]))
            for item in project._store.campaign_checkpoints_by_stage(first.run_id, 0, "refine")
        )
        reason = project._calculator_checkpoint_ineligibility("refine", prior, decoded_outputs,
            campaign.effective_settings[0], campaign.cases[0], inputs)
        assert "resource compatibility evidence" in reason

        resumed = campaign.run(resume=True)
        assert resumed.status in {"completed", "failed"}
        assert resumed.reused is False
        assert resumed.cases[0].stages[0].reused is False
        assert calls["scan"] == 2
        assert calls["registry"] == 2
        assert calls["relax"] == 2
        assert resumed.cases[0].stages[0].results[0].best_interface.scientific_id == \
            first.cases[0].stages[0].results[0].best_interface.scientific_id
        assert resumed.cases[0].stages[0].results[1].requested_seed == 19
        checkpoint = project._store.campaign_checkpoints_by_stage(resumed.run_id, 0, "refine")[0]
        assert "reused_from_run" not in checkpoint["diagnostics"]
        assert "resource compatibility evidence" in checkpoint["diagnostics"]["resume_ineligible_reason"]


def _with_changed_raw_scan_minimum(scan):
    """Inject changed energy evidence without violating the scan codec contract."""
    from dataclasses import replace

    assert scan.status == "completed"
    assert scan.objective == "potential_energy_density_eV_per_A2"
    alternative = next(point for point in scan.points
                       if point.status == "completed" and point.interface.scientific_id
                       != scan.best_interface.scientific_id)
    # Model changed provider energy at one calculated geometry. Keep the raw
    # energy and E/A objective consistent, and select the actual new minimum.
    energy = (scan.best_point.objective_value - 1.0) * alternative.area_A2
    changed = replace(alternative, total_energy_eV=energy,
                      objective_value=energy / alternative.area_A2)
    points = tuple(changed if point is alternative else point for point in scan.points)
    best = min(points, key=lambda point: point.objective_value)
    assert best is changed
    return replace(scan, points=points, best_point=best)


def test_resume_recomputes_changed_refinement_and_relaxes_new_terminal(tmp_path, monkeypatch):
    from calm.interface.refinement import relaxation as relaxation_module
    from calm.interface.refinement import scan as scan_module
    from calm.interface.settings import RelaxSettings, StrainPartitionSettings
    from tests.unit.interface import test_standalone_strain_partition_m05a1 as fixture_module

    candidate, potential = fixture_module.potential_candidate.__wrapped__()
    interface = candidate.build()
    scan_settings = StrainPartitionSettings(
        "potential_energy_density_eV_per_A2", alphas=(0.0, .5, 1.0))
    campaign_settings = CampaignSettings(stages=("refine", "relax"), potential=potential,
        strain_settings=scan_settings, relax_settings=RelaxSettings(fmax=.05, steps=10),
        on_error="record")
    case = CampaignCase(name="changed-refinement", surface_a=interface.surface_a,
                        surface_b=interface.surface_b, initial_interfaces=(interface,))
    original_scan = scan_module.scan_strain_partition
    original_relax = relaxation_module.relax_interface
    scans = []
    relaxed_ids = []

    def changed_scan(*args, **kwargs):
        result = original_scan(*args, **kwargs)
        scans.append(result)
        if len(scans) == 2:
            return _with_changed_raw_scan_minimum(result)
        return result

    def count_relax(value, **kwargs):
        relaxed_ids.append(value.scientific_id)
        if len(relaxed_ids) == 1:
            raise RuntimeError("retry after completed refinement")
        return original_relax(value, **kwargs)

    monkeypatch.setattr(scan_module, "scan_strain_partition", changed_scan)
    monkeypatch.setattr(relaxation_module, "relax_interface", count_relax)
    with calm.open_project(tmp_path / "changed-refinement.calm", potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="changed-refinement", cases=(case,), settings=campaign_settings)
        original_report = campaign.run()
        original_terminal = original_report.cases[0].stages[0].results[0].best_interface
        assert original_report.cases[0].stages[1].status == "failed"
        resumed = campaign.run(resume=True)
        new_scan = resumed.cases[0].stages[0].results[0]
        assert new_scan.best_interface.scientific_id != original_terminal.scientific_id
        assert resumed.cases[0].stages[1].status in {"completed", "failed"}
        assert relaxed_ids[-1] == new_scan.best_interface.scientific_id
        assert len(relaxed_ids) == 2


def test_failed_refinement_retry_does_not_reuse_or_run_relaxation(tmp_path, monkeypatch):
    from dataclasses import replace

    from calm.interface.refinement import relaxation as relaxation_module
    from calm.interface.refinement import scan as scan_module
    from calm.interface.settings import RelaxSettings, StrainPartitionSettings
    from tests.unit.interface import test_standalone_strain_partition_m05a1 as fixture_module

    candidate, potential = fixture_module.potential_candidate.__wrapped__()
    interface = candidate.build()
    scan_settings = StrainPartitionSettings(
        "potential_energy_density_eV_per_A2", alphas=(0.0, .5, 1.0))
    case = CampaignCase(name="partial-resume", surface_a=interface.surface_a,
                        surface_b=interface.surface_b, initial_interfaces=(interface,))
    completed = scan_module.scan_strain_partition(interface, potential=potential, settings=scan_settings)
    failed_point = next(point for point in completed.points if point is not completed.best_point)
    partial = replace(completed, status="partial", points=tuple(
        replace(point, status="failed", total_energy_eV=None, objective_value=None,
                objective_units=None, failure="injected sample failure")
        if point is failed_point else point for point in completed.points
    ))
    scan_calls, relax_calls = [], []
    monkeypatch.setattr(scan_module, "scan_strain_partition",
                        lambda *_a, **_k: (scan_calls.append(1) or partial))
    monkeypatch.setattr(relaxation_module, "relax_interface",
                        lambda *_a, **_k: (relax_calls.append(1) or None))
    settings = CampaignSettings(stages=("refine", "relax"), potential=potential,
        strain_settings=scan_settings, relax_settings=RelaxSettings(steps=2), on_error="record")
    with calm.open_project(tmp_path / "partial-resume.calm", potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="partial-resume", cases=(case,), settings=settings)
        first = campaign.run()
        assert [outcome.status for outcome in first.cases[0].stages] == ["failed", "not_run"]
        resumed = campaign.run(resume=True)
        assert [outcome.status for outcome in resumed.cases[0].stages] == ["failed", "not_run"]
        assert resumed.reused is False
        assert len(scan_calls) == 2 and relax_calls == []


def _report_evidence(project, report):
    """Compare complete ordered scientific content, not object identity or labels."""
    def content_ids(values):
        ids = tuple(project._stored_content_id(value) for value in values)
        assert None not in ids
        return ids

    return (
        report.run_id, report.attempt, report.status, report.reused, report.source_run_ids,
        tuple((case.case.name, case.status, case.reused, case.source_run_id,
               tuple((stage.stage, stage.status, stage.reused, stage.source_run_id,
                      content_ids(stage.inputs), content_ids(stage.results), stage.failure)
                     for stage in case.stages)) for case in report.cases),
    )


@pytest.mark.parametrize("retry_outcome", ["changed", "failed"])
def test_resume_with_completed_downstream_checkpoint(tmp_path, monkeypatch, retry_outcome):
    from copy import deepcopy

    from calm.interface.refinement import relaxation as relaxation_module
    from calm.interface.refinement import scan as scan_module
    from calm.interface.settings import RelaxSettings, StrainPartitionSettings
    from tests.unit.interface import test_standalone_strain_partition_m05a1 as fixture_module

    candidate, potential = fixture_module.potential_candidate.__wrapped__()
    interface = candidate.build()
    cases = tuple(CampaignCase(name=name, surface_a=interface.surface_a,
                              surface_b=interface.surface_b, initial_interfaces=(interface,))
                  for name in ("completed-first", "failed-second"))
    settings = CampaignSettings(
        stages=("refine", "relax"), potential=potential, on_error="record",
        strain_settings=StrainPartitionSettings(
            "potential_energy_density_eV_per_A2", alphas=(0.0, .5, 1.0)),
        relax_settings=RelaxSettings(fmax=.05, steps=100),
    )
    original_scan = scan_module.scan_strain_partition
    original_relax = relaxation_module.relax_interface
    scan_calls = []
    relax_calls = []

    def controlled_scan(source, **kwargs):
        scan_calls.append(source.scientific_id)
        call = len(scan_calls)
        if call == 2:
            raise RuntimeError("injected failure in second case of first attempt")
        if call == 3 and retry_outcome == "failed":
            raise RuntimeError("injected failure in first case during resume")
        result = original_scan(source, **kwargs)
        if call == 3 and retry_outcome == "changed":
            # Inject a different valid raw-energy minimum to test coordinator
            # propagation, not a change in the scientific ranking algorithm.
            return _with_changed_raw_scan_minimum(result)
        return result

    def counted_relax(source, **kwargs):
        relax_calls.append(source.scientific_id)
        return original_relax(source, **kwargs)

    monkeypatch.setattr(scan_module, "scan_strain_partition", controlled_scan)
    monkeypatch.setattr(relaxation_module, "relax_interface", counted_relax)
    path = tmp_path / "completed-downstream.calm"
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="study", cases=cases, settings=settings)
        first = campaign.run()
        assert first.status == "partial"
        old_refine, old_relax = first.cases[0].stages
        assert old_refine.status == old_relax.status == "completed"
        assert old_relax.results[0].converged
        assert first.cases[1].status == "failed"
        old_terminal_id = old_refine.results[0].best_interface.scientific_id
        assert relax_calls == [old_terminal_id]
        prior_rows = deepcopy(project._store.campaign_checkpoints(first.run_id))
        prior_run = deepcopy(project._store.campaign_runs(campaign.declaration_id)[0])
        prior_relax_rows = project._store.campaign_checkpoints_by_stage(first.run_id, 0, "relax")
        assert prior_relax_rows and all(row["status"] == "completed" and row["output_content_id"]
                                        for row in prior_relax_rows)
        prior_report = _report_evidence(project, first)
        assert _report_evidence(project, campaign.reports()[0]) == prior_report

        resumed = campaign.run(resume=True)
        assert resumed.attempt == 2 and resumed.run_id != first.run_id
        assert len(scan_calls) == 4
        refinement, relaxation = resumed.cases[0].stages
        assert not refinement.reused and not relaxation.reused
        assert refinement.source_run_id is None and relaxation.source_run_id is None
        assert refinement.inputs[0].scientific_id == interface.scientific_id
        if retry_outcome == "changed":
            assert refinement.status == relaxation.status == "completed"
            new_terminal = refinement.results[0].best_interface
            assert new_terminal.scientific_id != old_terminal_id
            assert relaxation.inputs[0].scientific_id == new_terminal.scientific_id
            assert relaxation.results[0].input_interface.scientific_id == new_terminal.scientific_id
            assert relax_calls[1] == new_terminal.scientific_id and len(relax_calls) == 3
            current_rows = project._store.campaign_checkpoints_by_stage(resumed.run_id, 0, "relax")
            assert current_rows[0]["input_content_id"] == project._stored_content_id(new_terminal)
            assert current_rows[0]["output_content_id"] != prior_relax_rows[0]["output_content_id"]
        else:
            assert refinement.status == "failed" and relaxation.status == "not_run"
            assert relaxation.inputs == relaxation.results == ()
            # Only the second case can relax during this attempt.
            assert len(relax_calls) == 2
            current_rows = project._store.campaign_checkpoints_by_stage(resumed.run_id, 0, "relax")
            assert all(row["status"] == "not_run" and row["output_content_id"] is None
                       for row in current_rows)
        assert all("reused_from_run" not in row["diagnostics"] for row in current_rows)
        assert project._store.campaign_checkpoints(first.run_id) == prior_rows
        assert project._store.campaign_runs(campaign.declaration_id)[0] == prior_run
        resumed_report = _report_evidence(project, resumed)
        assert _report_evidence(project, campaign.reports()[0]) == prior_report
        assert _report_evidence(project, campaign.reports()[1]) == resumed_report

    with calm.open_project(path) as project:
        previous, current = project.load("study").reports()
        assert _report_evidence(project, previous) == prior_report
        assert _report_evidence(project, current) == resumed_report
        assert project._store.campaign_checkpoints(first.run_id) == prior_rows
        assert project._store.campaign_runs(campaign.declaration_id)[0] == prior_run


def test_resume_reexecutes_completed_relaxation_in_interrupted_multicase_run(tmp_path, monkeypatch, surfaces):
    from calm.interface.refinement import relaxation as relaxation_module
    from calm.interface.settings import RelaxSettings
    potential = Potential("ase", "EMT", options={"asap_cutoff": False})
    candidate, potential = __import__("tests.unit.interface.test_standalone_strain_partition_m05a1",
        fromlist=["potential_candidate"]).potential_candidate.__wrapped__()
    first_interface = candidate.build()
    second_interface = first_interface.candidate.build(settings=calm.BuildSettings(translation=(.25, .35)))
    cases = (
        CampaignCase(name="first-relax", surface_a=first_interface.surface_a,
                     surface_b=first_interface.surface_b, initial_interfaces=(first_interface,)),
        CampaignCase(name="second-relax", surface_a=second_interface.surface_a,
                     surface_b=second_interface.surface_b, initial_interfaces=(second_interface,)),
    )
    settings = CampaignSettings(stages=("relax",), potential=potential,
        relax_settings=RelaxSettings(fmax=.05, steps=10), on_error="record")
    original = relaxation_module.relax_interface
    calls = []

    def interrupt_second_once(interface, **kwargs):
        calls.append(interface.scientific_id)
        if interface.scientific_id == second_interface.scientific_id and calls.count(interface.scientific_id) == 1:
            raise KeyboardInterrupt()
        return original(interface, **kwargs)

    monkeypatch.setattr(relaxation_module, "relax_interface", interrupt_second_once)
    with calm.open_project(tmp_path / "resume-relax.calm", potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="resume-relax", cases=cases, settings=settings)
        with pytest.raises(KeyboardInterrupt):
            campaign.run()
        before = project._store.campaign_runs(campaign.declaration_id)
        assert before[-1]["status"] == "interrupted"
        first_checkpoint = project._store.campaign_checkpoints_by_stage(before[-1]["run_id"], 0, "relax")[0]
        assert first_checkpoint["status"] == "completed"
        first_relax_result = __import__("calm.project.storage.codecs", fromlist=["decode_stored_record"]).decode_stored_record(
            project._store.read_snapshot(first_checkpoint["output_content_id"]))
        reason = project._calculator_checkpoint_ineligibility(
            "relax", first_checkpoint, (first_relax_result,), campaign.effective_settings[0],
            campaign.cases[0], (first_interface,))
        assert "resource compatibility evidence" in reason
        assert calls.count(first_interface.scientific_id) == 1

        resumed = campaign.run(resume=True)
        assert resumed.status in {"completed", "partial"}
        assert resumed.reused is False
        assert resumed.cases[0].stages[0].reused is False
        assert calls.count(first_interface.scientific_id) == 2
        assert calls.count(second_interface.scientific_id) == 2
        rerun = project._store.campaign_checkpoints_by_stage(resumed.run_id, 0, "relax")[0]
        assert "reused_from_run" not in rerun["diagnostics"]
        assert "resource compatibility evidence" in rerun["diagnostics"]["resume_ineligible_reason"]


def test_resume_reexecutes_nonconverged_relaxation_and_reexecutes_unknown_compatibility(tmp_path, monkeypatch):
    from calm.interface.refinement import relaxation as relaxation_module
    from calm.interface.refinement import scan as scan_module
    from calm.interface.settings import RelaxSettings
    from tests.unit.interface import test_standalone_strain_partition_m05a1 as fixture_module

    candidate, potential = fixture_module.potential_candidate.__wrapped__()
    interface = candidate.build()
    case = CampaignCase(name="retry-nonconverged", surface_a=interface.surface_a,
                        surface_b=interface.surface_b, initial_interfaces=(interface,))
    settings = CampaignSettings(stages=("relax",), potential=potential,
        relax_settings=RelaxSettings(fmax=1e-14, steps=1), on_error="record")
    original = relaxation_module.relax_interface
    calls = []
    retry_calls = []
    scan_calls = []
    original_scan = scan_module.scan_strain_partition

    def count_relax(*args, **kwargs):
        calls.append(1)
        retry_calls.append(1)
        return original(*args, **kwargs)

    def count_scan(*args, **kwargs):
        scan_calls.append(1)
        return original_scan(*args, **kwargs)

    monkeypatch.setattr(relaxation_module, "relax_interface", count_relax)
    monkeypatch.setattr(scan_module, "scan_strain_partition", count_scan)
    with calm.open_project(tmp_path / "retry-nonconverged.calm", potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="retry-nonconverged", cases=(case,), settings=settings)
        first = campaign.run()
        assert first.status == "failed"
        assert first.cases[0].stages[0].results[0].converged is False
        second = campaign.run(resume=True)
        assert second.status == "failed"
        assert second.reused is False
        assert len(calls) == 2
        diagnostic = project._store.campaign_checkpoints_by_stage(second.run_id, 0, "relax")[0]["diagnostics"]
        assert "unsuccessful" in diagnostic["resume_ineligible_reason"]

        # Compatibility alone is deliberately made unavailable for the eligibility
        # probe; scientific runtime resolution remains usable during reexecution.
        successful = project.create_campaign(name="unknown-resource-retry", cases=(case,),
            settings=CampaignSettings(stages=("refine", "relax"), potential=potential,
                strain_settings=__import__("calm.interface.settings", fromlist=["StrainPartitionSettings"]).StrainPartitionSettings(
                    "potential_energy_density_eV_per_A2", alphas=(0.0, .5, 1.0)),
                relax_settings=RelaxSettings(fmax=.05, steps=10), on_error="record"))
        successful_relax_calls = []
        def fail_relax_once(*args, **kwargs):
            successful_relax_calls.append(1)
            retry_calls.append(1)
            if len(successful_relax_calls) == 1:
                raise RuntimeError("force failed attempt before compatibility retry")
            return original(*args, **kwargs)

        monkeypatch.setattr(relaxation_module, "relax_interface", fail_relax_once)
        initial = successful.run()
        assert initial.status == "failed"
        monkeypatch.setattr(relaxation_module, "relax_interface", count_relax)
        calls_before = len(retry_calls)
        scan_calls_before = len(scan_calls)
        reexecuted = successful.run(resume=True)
        assert reexecuted.status == "completed"
        assert reexecuted.reused is False
        assert len(retry_calls) == calls_before + 1
        assert len(scan_calls) == scan_calls_before + 1
        diagnostic = project._store.campaign_checkpoints_by_stage(reexecuted.run_id, 0, "refine")[0]["diagnostics"]
        assert "calculator provider does not expose" in diagnostic["resume_ineligible_reason"]


@pytest.mark.parametrize("build_settings", [
    BuildSettings(gap=2.4, periodic_gap=2.4),
    BuildSettings(strain_partition="a", alpha=.3, gap=2.4, periodic_gap=2.4,
                  translation=(1.25, -.5)),
], ids=["canonical", "normalized"])
def test_persisted_report_retains_reused_status_and_source_attempt(tmp_path, surfaces, monkeypatch,
                                                                   build_settings):
    from calm.interface.model import InterfaceCandidate

    case = CampaignCase(name="reuse-provenance", surface_a=surfaces[0], surface_b=surfaces[1])
    second_case = CampaignCase(name="retry-case", surface_a=surfaces[0], surface_b=surfaces[1])
    settings = CampaignSettings(stages=("search", "build"),
        search_settings=SearchSettings(max_principal_strain=.1, max_atoms=100,
            max_supercell_index=2, max_candidates=1, surface_symmetry_mode="identity_only"),
        build_selection=CampaignBuildSelection("top", n=1),
        build_settings=build_settings, on_error="record")
    original = InterfaceCandidate.build
    calls = []

    def fail_once(self, *args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise ValueError("one-time build failure")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(InterfaceCandidate, "build", fail_once)
    project_path = tmp_path / "reuse-provenance.calm"
    with calm.open_project(project_path) as project:
        campaign = project.create_campaign(name="reuse-provenance", cases=(case, second_case), settings=settings)
        first = campaign.run()
        assert first.status == "partial"
        assert first.cases[0].stages[1].status == "completed"
        assert first.cases[1].stages[1].status == "failed"
        second = campaign.run(resume=True)
        assert second.status == "completed"
        assert len(calls) == 3  # Only the failed build is executed again.
        assert second.reused is True
        immediate = second
        assert immediate.reused is True
        assert immediate.cases[0].stages[1].reused is True
        assert immediate.cases[1].stages[1].reused is False
        assert immediate.cases[1].stages[1].source_run_id is None
        immediate_evidence = _report_evidence(project, immediate)
        assert _report_evidence(project, campaign.reports()[-1]) == immediate_evidence
        reused_outcome = next(stage for stage in immediate.cases[0].stages if stage.reused)
        assert reused_outcome.source_run_id == first.run_id
        assert immediate.source_run_ids == (first.run_id,)
    with calm.open_project(project_path) as reopened:
        persisted = reopened.load("reuse-provenance").reports()[-1]
        assert _report_evidence(reopened, persisted) == immediate_evidence
        assert persisted.reused is True
        reused_outcome = next(stage for stage in persisted.cases[0].stages if stage.reused)
        assert reused_outcome.source_run_id == first.run_id
        assert persisted.source_run_ids == (first.run_id,)


def test_geometry_only_resume_does_not_initialize_calculator(tmp_path, surfaces, monkeypatch):
    from calm.interface.model import InterfaceCandidate
    from calm.interface.search import search_interfaces
    from calm.calculators.potential import Potential as PotentialSpec
    from calm.interface.settings import BuildSettings

    search = search_interfaces(*surfaces, max_principal_strain=.1, max_atoms=100,
        max_supercell_index=2, max_candidates=1, surface_symmetry_mode="identity_only")
    case = CampaignCase(name="geometry-only", surface_a=surfaces[0], surface_b=surfaces[1],
                        initial_search=search)
    settings = CampaignSettings(stages=("build",), build_selection=CampaignBuildSelection("top", n=1),
        build_settings=BuildSettings(gap=2.4, periodic_gap=2.4))
    original = InterfaceCandidate.build
    attempts = []

    def fail_build_once(self, *args, **kwargs):
        attempts.append(1)
        if len(attempts) == 1:
            raise ValueError("injected build failure")
        return original(self, *args, **kwargs)

    def forbidden_calculator(*_args, **_kwargs):
        raise AssertionError("geometry-only resume initialized a calculator")

    monkeypatch.setattr(InterfaceCandidate, "build", fail_build_once)
    monkeypatch.setattr(PotentialSpec, "calculator", forbidden_calculator)
    with calm.open_project(tmp_path / "geometry-resume.calm") as project:
        campaign = project.create_campaign(name="geometry-resume", cases=(case,), settings=settings)
        assert campaign.run().status == "failed"
        resumed = campaign.run(resume=True)
        assert resumed.status == "completed"
        assert len(attempts) == 2


def test_campaign_failure_policies_empty_selection_and_missing_stage_input(surfaces):
    a, b = surfaces
    selection = CampaignBuildSelection("top", n=1)
    case = CampaignCase(name="failed-build", surface_a=a, surface_b=b)
    build = CampaignSettings(stages=("search", "build"), build_selection=selection,
                             search_settings=SearchSettings(max_candidates=0, max_atoms=100,
                                 max_supercell_index=2, surface_symmetry_mode="identity_only"))
    with calm.open_project(__import__("tempfile").mkdtemp() + "/fail.calm", potential=Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="empty", cases=(case,), settings=build)
        failed = campaign.run()
        assert failed.status == "failed"
        assert failed.cases[0].stages[0].status == "completed"
        assert failed.cases[0].stages[1].status == "failed"
        with pytest.raises(ValueError, match="relax has no eligible input interfaces"):
            project.create_campaign(name="missing-relax-input", cases=(case,),
                settings=CampaignSettings(stages=("search", "relax"), potential=Potential("ase", "EMT"))).run()


@pytest.fixture(scope="module")
def raw_energy_inputs():
    from calm.bulk.material import Material
    from calm.bulk.optimization import optimize_bulk
    from calm.interface.search import search_interfaces
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure

    potential = Potential("ase", "EMT", options={"asap_cutoff": False})
    # Use the Potential-backed path so bulk optimization records the same
    # calculator specification as refinement, relaxation, and raw energy.
    materials = tuple(optimize_bulk(Material.from_ase(tutorial_structure(element)),
        potential=potential, relax_cell=False, steps=100).material
        for element in ("cu", "ni"))
    a, b = (generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.).one()
            for material in materials)
    search = search_interfaces(a, b, max_principal_strain=.05, max_atoms=100,
        max_supercell_index=2, max_candidates=1, surface_symmetry_mode="identity_only")
    build = BuildSettings(alpha=.4, gap=2.4, periodic_gap=9., translation=(.2, .35))
    return potential, search, build


def _raw_energy_report_signature(project, report):
    case, = report.cases
    stage = case.stages[-1]
    return (report.run_id, report.status, case.status, stage.stage, stage.status, stage.failure,
            stage.reused, stage.source_run_id,
            tuple((type(value), project.lineage(value).root_content_id) for value in stage.inputs),
            tuple((type(value), project.lineage(value).root_content_id) for value in stage.results))


@pytest.mark.parametrize("source", ["initial", "build", "refine", "relax", "initial_relaxation"])
def test_managed_raw_energy_exact_input_and_reopened_parity(tmp_path, raw_energy_inputs, source):
    from calm.interface.refinement.relaxation import EnergyResult, evaluate_energy, relax_interface
    from calm.interface.settings import RelaxSettings, StrainPartitionSettings

    potential, search, build = raw_energy_inputs
    initial = search.best.build(settings=build)
    relax = RelaxSettings(fmax=.02, steps=200, relax_cell=True)
    controls = {}
    if source == "build":
        inputs = {"initial_search": search}
        controls.update(build_selection=CampaignBuildSelection("top", n=1), build_settings=build)
    elif source == "initial_relaxation":
        initial_relaxation = relax_interface(initial, potential=potential, settings=relax)
        assert initial_relaxation.converged
        inputs = {"initial_relaxations": (initial_relaxation,)}
    else:
        inputs = {"initial_interfaces": (initial,)}
        if source == "relax":
            controls["relax_settings"] = relax
        elif source == "refine":
            controls["strain_settings"] = StrainPartitionSettings(
                "potential_energy_density_eV_per_A2", alphas=(0., .5, 1.))
    upstream = (source,) if source in {"build", "refine", "relax"} else ()
    path = tmp_path / "energy.calm"
    case = CampaignCase("raw", search.surface_a, search.surface_b, **inputs)
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="raw", cases=(case,), settings=CampaignSettings(
            stages=(*upstream, "energy"), potential=potential, **controls))
        report = campaign.run()
        assert report.status == "completed", [stage.failure for stage in report.cases[0].stages]
        stages = report.cases[0].stages
        if source == "refine":
            expected = stages[0].results[0].best_interface
            assert expected.scientific_id != initial.scientific_id
        elif upstream:
            expected = stages[0].results[0]
        else:
            expected = initial_relaxation if source == "initial_relaxation" else initial
        stage = stages[-1]
        target, = stage.inputs
        managed, = stage.results
        assert type(target) is type(expected)
        assert project.lineage(target).root_content_id == project.lineage(expected).root_content_id
        interface = expected.interface if source in {"relax", "initial_relaxation"} else expected
        standalone = evaluate_energy(interface, potential=potential)
        assert isinstance(managed, EnergyResult)
        assert managed.interface.scientific_id == interface.scientific_id
        assert managed.total_energy_eV == pytest.approx(standalone.total_energy_eV, abs=1e-12, rel=0)
        assert managed.calculator_evidence == standalone.calculator_evidence
        signature = _raw_energy_report_signature(project, report)
    with calm.open_project(path) as project:
        reopened, = project.load("raw").reports()
        assert _raw_energy_report_signature(project, reopened) == signature


def test_managed_raw_energy_keeps_successes_after_item_failure(tmp_path, raw_energy_inputs, monkeypatch):
    from calm.calculators.exceptions import CalculatorExecutionError
    from calm.interface.refinement import relaxation

    potential, search, build = raw_energy_inputs
    first = search.best.build(settings=build)
    bad = search.best.build(settings=BuildSettings(alpha=.1))
    last = search.best.build(settings=BuildSettings(alpha=.9))
    original = relaxation.evaluate_energy

    def evaluate(interface, **kwargs):
        if interface.scientific_id == bad.scientific_id:
            raise CalculatorExecutionError("injected energy failure")
        return original(interface, **kwargs)

    monkeypatch.setattr(relaxation, "evaluate_energy", evaluate)
    path = tmp_path / "energy-failure.calm"
    case = CampaignCase("raw", search.surface_a, search.surface_b, initial_interfaces=(first, bad, last))
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="raw", cases=(case,), settings=CampaignSettings(
            stages=("energy",), potential=potential))
        report = campaign.run()
        stage, = report.cases[0].stages
        assert report.status == stage.status == "failed"
        assert stage.failure["items"] == [{"ordinal": 1, "type": "CalculatorExecutionError",
                                           "message": "injected energy failure"}]
        assert [item.interface.scientific_id for item in stage.results] == [first.scientific_id, last.scientific_id]
        rows = project._store.campaign_checkpoints_by_stage(report.run_id, 0, "energy")
        assert [row["status"] for row in rows] == ["completed", "failed", "completed"]
        assert [row["input_content_id"] for row in rows] == [
            project.lineage(item).root_content_id for item in (first, bad, last)]
        assert rows[1]["output_content_id"] is None
        signature = _raw_energy_report_signature(project, report)
    with calm.open_project(path) as project:
        reopened, = project.load("raw").reports()
        assert _raw_energy_report_signature(project, reopened) == signature


def test_managed_raw_energy_resume_reevaluates_even_completed_checkpoint(tmp_path, raw_energy_inputs, monkeypatch):
    from calm.interface.refinement import relaxation

    potential, search, build = raw_energy_inputs
    original = relaxation.evaluate_energy
    calls = []

    def evaluate(interface, **kwargs):
        calls.append(interface.scientific_id)
        if len(calls) == 2:
            raise RuntimeError("injected second-case failure")
        return original(interface, **kwargs)

    monkeypatch.setattr(relaxation, "evaluate_energy", evaluate)
    cases = tuple(CampaignCase(name, search.surface_a, search.surface_b, initial_search=search)
                  for name in ("completed", "failed"))
    with calm.open_project(tmp_path / "energy-resume.calm", potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="raw", cases=cases, settings=CampaignSettings(
            stages=("build", "energy"), potential=potential, build_settings=build,
            build_selection=CampaignBuildSelection("top", n=1)))
        first = campaign.run()
        assert first.status == "partial"
        resumed = campaign.run(resume=True)
        assert resumed.status == "completed"
        assert len(calls) == 4 and calls[:2] == calls[2:]
        for index, case in enumerate(resumed.cases):
            geometry, energy = case.stages
            assert geometry.reused and geometry.source_run_id == first.run_id
            assert not energy.reused and energy.source_run_id is None
            row, = project._store.campaign_checkpoints_by_stage(resumed.run_id, index, "energy")
            assert "reexecuted" in row["diagnostics"]["resume_ineligible_reason"]


def test_managed_manual_references_require_typed_evidence_before_execution(tmp_path, raw_energy_inputs, monkeypatch):
    from calm.interface.model import InterfaceCandidate
    from calm.interface.settings import EnergyConvention, ReferenceEnergySettings

    potential, search, build = raw_energy_inputs
    case = CampaignCase("derived", search.surface_a, search.surface_b, initial_search=search,
                        energy_convention=EnergyConvention("interface_excess_strained_bulk", n_interfaces=2),
                        reference_settings=ReferenceEnergySettings(
                            bulk_a_eV_per_formula_unit=-1., bulk_b_eV_per_formula_unit=-2.,
                            n_formula_units_a=2, n_formula_units_b=2))

    def forbidden_build(*args, **kwargs):
        pytest.fail("manual reference declaration started scientific execution")

    monkeypatch.setattr(InterfaceCandidate, "build", forbidden_build)
    with calm.open_project(tmp_path / "unsupported-energy.calm", potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="derived", cases=(case,), settings=CampaignSettings(
            stages=("build", "energy"), potential=potential, build_settings=build,
            build_selection=CampaignBuildSelection("top", n=1)))
        with pytest.raises(ValueError, match="require typed reference_evidence"):
            campaign.run()
        assert not campaign.reports()


@pytest.fixture
def managed_manual_inputs(raw_energy_inputs):
    from calm.interface.refinement.relaxation import evaluate_energy, relax_interface
    from calm.interface.settings import EnergyConvention, ReferenceEnergySettings, RelaxSettings
    from tests.unit.interface.test_standalone_manual_references_m05c import _manual_evidence

    potential, search, build = raw_energy_inputs

    def prepare(formula):
        target = interface = search.best.build(settings=build)
        relaxation = None
        if formula == "work_of_adhesion_relaxed_surfaces":
            target = relaxation = relax_interface(interface, potential=potential,
                settings=RelaxSettings(fmax=.5, steps=3, relax_cell=False))
            assert relaxation.converged
            interface = relaxation.interface
        convention = EnergyConvention(formula, n_interfaces=2)
        raw = evaluate_energy(interface, potential=potential)
        evidence = _manual_evidence(interface, raw, convention, relaxation)
        if formula == "interface_excess_strained_bulk":
            a, b = evidence.interface_formula_units
            values = dict(bulk_a_eV_per_formula_unit=-.123, bulk_b_eV_per_formula_unit=.234,
                          n_formula_units_a=a, n_formula_units_b=b)
        else:
            values = dict(surface_a_total_energy_eV=.81, surface_b_total_energy_eV=1.37)
        references = ReferenceEnergySettings(**values, reference_evidence=evidence,
                                             metadata={"source": "external fixture"})
        return potential, search, target, convention, raw, references

    return prepare


@pytest.mark.parametrize("formula", ["interface_excess_strained_bulk",
    "work_of_separation_unrelaxed_surfaces", "work_of_adhesion_relaxed_surfaces"])
def test_managed_manual_reference_parity_and_reopened_execution(tmp_path, managed_manual_inputs, formula, monkeypatch):
    from calm.interface.energy import standalone
    from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult
    from calm.project.storage.codecs import _encode_manual_evidence

    def forbid_calculated(*args, **kwargs):
        pytest.fail("Manual reference processing invoked calculated references")

    monkeypatch.setattr(standalone, "evaluate_reference_energies", forbid_calculated)
    potential, search, target, convention, raw, settings = managed_manual_inputs(formula)
    expected_refs = standalone.manual_reference_energies(raw, convention=convention, settings=settings)
    expected = standalone.derive_interfacial_energy(raw, expected_refs, convention=convention)
    inputs = ({"initial_relaxations": (target,)} if isinstance(target, RelaxationResult)
              else {"initial_interfaces": (target,)})
    # Exercise both declaration serialization paths.
    case_controls = {} if isinstance(target, RelaxationResult) else {
        "energy_convention": convention, "reference_settings": settings}
    base_controls = {"energy_convention": convention, "reference_settings": settings} if not case_controls else {}
    case = CampaignCase("manual", search.surface_a, search.surface_b, **inputs, **case_controls)
    path = tmp_path / "manual.calm"
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="manual", cases=(case,), settings=CampaignSettings(
            stages=("energy",), potential=potential, **base_controls))
        declaration_id = campaign.declaration_id
        target_id = project.lineage(target).root_content_id

    with calm.open_project(path) as project:
        campaign = project.load("manual")
        assert campaign.declaration_id == declaration_id == project.lineage(campaign).root_content_id
        decoded = campaign.effective_settings[0].reference_settings
        declared = (campaign.cases[0] if case_controls else campaign.settings).reference_settings
        for restored in (decoded, declared):
            assert isinstance(restored.reference_evidence, standalone.ManualReferenceEvidence)
            assert restored.to_dict() == settings.to_dict()
            from calm.serialization.json import canonical_json
            assert canonical_json(_encode_manual_evidence(restored.reference_evidence)) == canonical_json(
                _encode_manual_evidence(settings.reference_evidence))
        report = campaign.run()
        stage, = report.cases[0].stages
        assert report.status == stage.status == "completed", stage.failure
        actual_target, = stage.inputs
        assert type(actual_target) is type(target)
        assert project.lineage(actual_target).root_content_id == target_id
        actual_raw, refs, derived = stage.results
        assert isinstance(actual_raw, EnergyResult)
        assert isinstance(refs, standalone.ReferenceEnergySet)
        assert isinstance(derived, standalone.InterfacialEnergyResult)
        assert actual_raw.total_energy_eV == pytest.approx(raw.total_energy_eV, rel=0, abs=1e-12)
        assert refs.origin == "manual_reference_settings"
        assert refs.compatibility["manual_reference_evidence"]["independent_energy_verification"] is False
        assert project.lineage(refs).root_content_id == project.lineage(expected_refs).root_content_id
        assert derived.value_eV_per_A2 == pytest.approx(expected.value_eV_per_A2, rel=0, abs=1e-13)
        assert derived.value_J_per_m2 == pytest.approx(expected.value_J_per_m2, rel=0, abs=1e-12)
        print(f"{formula}: {derived.value_eV_per_A2:.16g} eV/Å²; "
              f"managed - standalone: {derived.value_eV_per_A2 - expected.value_eV_per_A2:.16g} eV/Å²")
        signature = _raw_energy_report_signature(project, report)
    with calm.open_project(path) as project:
        reopened, = project.load("manual").reports()
        assert _raw_energy_report_signature(project, reopened) == signature


@pytest.mark.parametrize("failure", ["target", "derivation"])
def test_managed_manual_reference_failure_keeps_earlier_evidence(tmp_path, managed_manual_inputs, failure, monkeypatch):
    from calm.interface.energy import standalone
    from calm.interface.refinement.relaxation import EnergyResult

    potential, search, target, convention, _, settings = managed_manual_inputs("interface_excess_strained_bulk")
    other = search.best.build(settings=BuildSettings(alpha=.9))
    targets = (target, other) if failure == "target" else (target,)
    case = CampaignCase("manual", search.surface_a, search.surface_b, initial_interfaces=targets)

    def forbid_calculated(*args, **kwargs):
        pytest.fail("Manual reference processing fell back to calculated references")

    monkeypatch.setattr(standalone, "evaluate_reference_energies", forbid_calculated)
    if failure == "derivation":
        def fail_derivation(*args, **kwargs):
            raise ValueError("injected manual derivation failure")

        monkeypatch.setattr(standalone, "derive_interfacial_energy", fail_derivation)
    path = tmp_path / "manual-failure.calm"
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="manual", cases=(case,), settings=CampaignSettings(
            stages=("energy",), potential=potential, energy_convention=convention, reference_settings=settings))
        report = campaign.run()
        stage, = report.cases[0].stages
        assert report.status == stage.status == "failed"
        if failure == "target":
            assert "different exact target state" in stage.failure["message"]
            assert stage.failure["items"][0]["ordinal"] == 1
            assert tuple(map(type, stage.results)) == (EnergyResult, standalone.ReferenceEnergySet,
                                                      standalone.InterfacialEnergyResult, EnergyResult)
            assert stage.results[-1].interface.scientific_id == other.scientific_id
        else:
            assert stage.failure["message"] == "injected manual derivation failure"
            assert tuple(map(type, stage.results)) == (EnergyResult, standalone.ReferenceEnergySet)
        assert stage.results[1].origin == "manual_reference_settings"
        signature = _raw_energy_report_signature(project, report)
    with calm.open_project(path) as project:
        reopened, = project.load("manual").reports()
        assert _raw_energy_report_signature(project, reopened) == signature


@pytest.mark.parametrize("formula", ["interface_excess_strained_bulk",
    "work_of_separation_unrelaxed_surfaces", "work_of_adhesion_relaxed_surfaces"])
def test_managed_calculated_reference_parity_and_reopen(tmp_path, raw_energy_inputs, formula, monkeypatch):
    from calm.interface.energy import standalone
    from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult, evaluate_energy
    from calm.interface.settings import EnergyConvention, RelaxSettings

    potential, search, build = raw_energy_inputs
    interface = search.best.build(settings=build)
    convention = EnergyConvention(formula, n_interfaces=2)
    adhesion = formula == "work_of_adhesion_relaxed_surfaces"
    surface_relaxation = RelaxSettings(fmax=.5, steps=100, relax_cell=False) if adhesion else None
    relax_settings = RelaxSettings(fmax=.5, steps=3, relax_cell=False) if adhesion else RelaxSettings()
    stages = ("relax", "energy") if adhesion else ("energy",)
    targets = (interface, interface) if formula == "work_of_separation_unrelaxed_surfaces" else (interface,)
    case = CampaignCase("derived", search.surface_a, search.surface_b, initial_interfaces=targets)
    observed = []
    evaluate_references = standalone.evaluate_reference_energies

    def capture_target(target, **kwargs):
        observed.append(target)
        return evaluate_references(target, **kwargs)

    monkeypatch.setattr(standalone, "evaluate_reference_energies", capture_target)
    path = tmp_path / "derived.calm"
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="derived", cases=(case,), settings=CampaignSettings(
            stages=stages, potential=potential, energy_convention=convention,
            relax_settings=relax_settings, surface_relaxation=surface_relaxation))
        report = campaign.run()
        stage = report.cases[0].stages[-1]
        assert report.status == stage.status == "completed", stage.failure
        assert len(stage.inputs) == len(observed) == len(targets)
        assert len(stage.results) == 3 * len(targets)
        if adhesion:
            target = report.cases[0].stages[0].results[0]
            assert isinstance(target, RelaxationResult) and target.converged and not target.settings.relax_cell
            assert target is stage.inputs[0] is observed[0]
            interface = target.interface
        expected_raw = evaluate_energy(interface, potential=potential)
        expected_refs = evaluate_references(stage.inputs[0], convention=convention, potential=potential,
                                            surface_relaxation=surface_relaxation)
        expected = standalone.derive_interfacial_energy(expected_raw, expected_refs, convention=convention)
        for ordinal in range(len(targets)):
            raw, refs, derived = stage.results[3 * ordinal:3 * ordinal + 3]
            assert isinstance(raw, EnergyResult)
            assert isinstance(refs, standalone.ReferenceEnergySet)
            assert isinstance(derived, standalone.InterfacialEnergyResult)
            assert derived.energy is raw and derived.references is refs
            assert raw.interface.scientific_id == refs.target_interface_id == interface.scientific_id
            assert raw.total_energy_eV == pytest.approx(expected_raw.total_energy_eV, rel=0, abs=1e-12)
            assert [r.side for r in refs.references] == ["a", "b"]
            assert [r.total_energy_eV for r in refs.references] == pytest.approx(
                [r.total_energy_eV for r in expected_refs.references], rel=0, abs=1e-12)
            assert refs.calculator_evidence == expected_refs.calculator_evidence
            assert refs.compatibility == expected_refs.compatibility
            if adhesion:
                assert refs.compatibility["target_relaxation"]["settings"] == relax_settings.to_dict()
                assert all(ref.convergence_evidence["converged"] for ref in refs.references)
            assert derived.value_eV_per_A2 == pytest.approx(expected.value_eV_per_A2, rel=0, abs=1e-13)
            assert derived.value_J_per_m2 == pytest.approx(expected.value_J_per_m2, rel=0, abs=1e-12)
            print(f"{formula}: {derived.value_eV_per_A2:.16g} eV/Å²; "
                  f"managed - standalone: {derived.value_eV_per_A2 - expected.value_eV_per_A2:.16g} eV/Å²")
        signature = _raw_energy_report_signature(project, report)
    with calm.open_project(path) as project:
        reopened, = project.load("derived").reports()
        assert _raw_energy_report_signature(project, reopened) == signature


@pytest.mark.parametrize("failed_operation", ["references", "derivation"])
def test_managed_calculated_reference_failure_preserves_evidence(tmp_path, raw_energy_inputs,
                                                                failed_operation, monkeypatch):
    from calm.interface.energy import standalone
    from calm.interface.refinement.relaxation import EnergyResult
    from calm.interface.settings import EnergyConvention, RelaxSettings

    potential, search, build = raw_energy_inputs
    interface = search.best.build(settings=build)
    reference_failure = failed_operation == "references"
    formula = "work_of_adhesion_relaxed_surfaces" if reference_failure else "interface_excess_strained_bulk"
    surface_relaxation = RelaxSettings(fmax=.5, steps=100, relax_cell=False) if reference_failure else None
    message = "converged fixed-cell relaxation result" if reference_failure else "injected derivation failure"
    if not reference_failure:
        def fail_derivation(*args, **kwargs):
            raise ValueError(message)

        monkeypatch.setattr(standalone, "derive_interfacial_energy", fail_derivation)
    case = CampaignCase("derived", search.surface_a, search.surface_b, initial_interfaces=(interface,))
    path = tmp_path / "failure.calm"
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="derived", cases=(case,), settings=CampaignSettings(
            stages=("energy",), potential=potential, energy_convention=EnergyConvention(formula, 2),
            surface_relaxation=surface_relaxation))
        report = campaign.run()
        stage, = report.cases[0].stages
        assert report.status == stage.status == "failed"
        assert message in stage.failure["message"]
        expected_types = (EnergyResult,) if reference_failure else (EnergyResult, standalone.ReferenceEnergySet)
        assert tuple(map(type, stage.results)) == expected_types
        assert stage.results[0].interface.scientific_id == interface.scientific_id
        if not reference_failure:
            assert stage.results[1].target_interface_id == interface.scientific_id
        signature = _raw_energy_report_signature(project, report)
    with calm.open_project(path) as project:
        reopened, = project.load("derived").reports()
        assert _raw_energy_report_signature(project, reopened) == signature


def test_campaign_comparison_summaries_are_equivalent_after_closure(tmp_path, surfaces, monkeypatch):
    from calm.interface.model import InterfaceCandidate

    a, b = surfaces
    search = SearchSettings(max_candidates=1, max_atoms=100, max_supercell_index=2,
                            surface_symmetry_mode="identity_only")
    cases = (CampaignCase("ok", a, b, dimensions={"family": "A"}),
             CampaignCase("failed", a, b, dimensions={"family": "B"}),
             CampaignCase("empty", a, b, search_settings=SearchSettings(max_candidates=0)))
    original = InterfaceCandidate.build
    calls = []

    def fail_second(self, *args, **kwargs):
        calls.append(self)
        if len(calls) == 2:
            raise ValueError("injected build failure")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(InterfaceCandidate, "build", fail_second)
    path = tmp_path / "summary.calm"
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        report = project.create_campaign(name="summary", cases=cases, settings=CampaignSettings(
            stages=("search", "build", "energy"), search_settings=search,
            build_selection=CampaignBuildSelection("top", n=1), potential=Potential("ase", "EMT"))).run()
    with calm.open_project(path) as project:
        reopened, = project.load("summary").reports()
    assert len(calls) == 2
    assert isinstance(report.comparison(), calm.CampaignComparison)
    assert report.comparison().to_rows() == reopened.comparison().to_rows()
    ok, failed, empty = report.to_rows()
    assert tuple(ok) == ("case_name", "status", "dimension_family", "failure_type", "failure_message",
        "search_n_accepted_correspondences", "search_n_admitted", "search_n_retained", "search_truncated",
        "build_n_selected", "build_n_completed", "refine_n_completed", "relax_n_converged",
        "energy_n_completed", "thermodynamic_n_completed", "dataset_n_items", "reused")
    assert (ok["build_n_selected"], ok["build_n_completed"], ok["energy_n_completed"]) == (1, 1, 1)
    assert ok["thermodynamic_n_completed"] is None
    assert (failed["build_n_selected"], failed["build_n_completed"], failed["energy_n_completed"]) == (1, 0, None)
    assert failed["failure_type"] == "ValueError" and failed["failure_message"] == "injected build failure"
    assert (empty["search_n_retained"], empty["build_n_selected"], empty["dimension_family"]) == (0, 0, None)
    assert reopened.comparison().rank_by("build_n_completed").to_rows() == report.comparison().rank_by(
        "build_n_completed").to_rows()


def test_campaign_comparison_grouping_ranking_and_tables(tmp_path, monkeypatch):
    import builtins
    import csv
    from calm.project.campaign_declarations import CampaignCaseResult, CampaignReport, CampaignStageOutcome

    settings = CampaignSettings(stages=("build",), build_selection=CampaignBuildSelection("top", n=1))
    cases = tuple(CampaignCaseResult(CampaignCase(name, "a", "b", dimensions={"group": group}), status,
        (CampaignStageOutcome("build", status),), settings) for name, group, status in (
            ("missing", "B", "not_run"), ("a", "A", "failed"), ("b", "B", "failed"), ("c", "B", "failed")))
    report = CampaignReport("view", "run", 1, "failed", cases)
    comparison = report.comparison()
    detached = comparison.to_rows()
    detached[0]["case_name"] = "changed"
    assert comparison.to_rows()[0]["case_name"] == "missing"
    groups = comparison.group_by("dimension_group")
    assert isinstance(groups[0], calm.CampaignComparisonGroup)
    assert [item.key for item in groups] == [("B",), ("A",)]
    assert [item["case_name"] for item in groups[0].comparison.to_rows()] == ["missing", "b", "c"]
    ranked = comparison.rank_by("build_n_completed", ascending=False, group_by=("dimension_group",))
    assert [(item["case_name"], item["rank"]) for item in ranked.to_rows()] == [
        ("b", 1), ("c", 1), ("missing", None), ("a", 1)]
    with pytest.raises(KeyError, match="Unknown"):
        comparison.group_by("unknown")
    with pytest.raises(KeyError, match="Unknown"):
        comparison.rank_by("unknown")
    with pytest.raises(ValueError, match="no finite"):
        comparison.rank_by("energy_n_completed")
    with pytest.raises(ValueError, match="no finite"):
        comparison.rank_by("reused")
    path = tmp_path / "report.csv"
    report.write_table(path)
    with pytest.raises(FileExistsError):
        ranked.write_table(path)
    ranked.write_table(path, overwrite=True)
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [item["rank"] for item in rows] == ["1", "1", "", "1"]
    with pytest.raises(ValueError, match="csv"):
        report.write_table(tmp_path / "bad.json")
    with pytest.raises(FileNotFoundError):
        report.write_table(tmp_path / "absent" / "report.csv")
    empty = CampaignReport("empty", "run", 1, "completed", ())
    empty.write_table(path, overwrite=True)
    assert path.read_text().startswith("case_name,status,failure_type,")
    try:
        import pandas as pd
    except ModuleNotFoundError as exc:
        if exc.name != "pandas":
            raise
    else:
        frame = report.to_dataframe()
        assert isinstance(frame, pd.DataFrame)
        assert tuple(frame.columns) == tuple(report.to_rows()[0])
        assert ranked.to_dataframe()["case_name"].tolist() == ["b", "c", "missing", "a"]
    original_import = builtins.__import__

    def without_pandas(name, *args, **kwargs):
        if name == "pandas":
            raise ImportError("injected missing pandas")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_pandas)
    with pytest.raises(ImportError, match="requires pandas"):
        report.to_dataframe()


def test_campaign_comparison_checks_energy_conventions_within_ranked_population(raw_energy_inputs):
    from dataclasses import replace
    from calm.interface.energy.standalone import derive_interfacial_energy, evaluate_reference_energies
    from calm.interface.refinement.relaxation import evaluate_energy
    from calm.project.campaign_declarations import CampaignCaseResult, CampaignReport, CampaignStageOutcome
    from calm.interface.settings import EnergyConvention

    potential, search, build = raw_energy_inputs
    settings = CampaignSettings(stages=("energy",), potential=potential)
    interface = search.best.build(settings=build)
    raw = evaluate_energy(interface, potential=potential)
    bulk = EnergyConvention("interface_excess_strained_bulk", 2)
    separation = EnergyConvention("work_of_separation_unrelaxed_surfaces", 2)

    def derived(convention):
        refs = evaluate_reference_energies(interface, convention=convention, potential=potential)
        return derive_interfacial_energy(raw, refs, convention=convention)

    def case(name, item, group="bulk"):
        declaration = CampaignCase(name, search.surface_a, search.surface_b, dimensions={"group": group})
        energy = CampaignStageOutcome("energy", "completed", (interface,), (raw, item.references, item))
        return CampaignCaseResult(declaration, "completed", (energy,), settings)

    value = derived(bulk)
    mixed = case("mixed", replace(value, convention=replace(bulk, area_source="prototype_interface_area")), "other")
    cases = (case("first", value), case("tie", value), case("next", replace(value, value_eV_per_A2=value.value_eV_per_A2 + 1)),
             case("separation", derived(separation), "separation"))
    report = CampaignReport("energy", "run", 1, "completed", cases)
    metric = "energy_min_interface_excess_energy_eV_per_A2"
    rows = report.comparison().rank_by(metric).to_rows()
    assert [item["rank"] for item in rows] == [1, 1, 2, None]
    assert rows[-1][metric] is None
    assert rows[-1]["energy_min_work_of_separation_eV_per_A2"] is not None
    assert all(item["thermodynamic_n_completed"] == 1 for item in rows)
    comparison = replace(report, cases=(*cases, mixed)).comparison()
    with pytest.raises(ValueError, match="Incompatible scientific quantities or conventions"):
        comparison.rank_by(metric)
    assert [row["rank"] for row in comparison.rank_by(metric, group_by=("dimension_group",)).to_rows()] == [1, 1, 2, None, 1]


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
