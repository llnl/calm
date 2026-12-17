"""Managed dataset populations, immutable names, and detached reports."""

from dataclasses import replace

import pytest

import calm
from calm.interface.energy.standalone import InterfacialEnergyResult
from calm.interface.refinement import relaxation
from calm.exceptions import ProjectPersistenceError
from calm.project.dataset_settings import DatasetSettings
from calm.interface.settings import EnergyConvention, ReferenceEnergySettings, RelaxSettings
from calm.types import LearningSample
from tests.unit.project import test_campaign_declarations_m07a1 as fixtures
from tests.unit.project import test_snapshot_learning_m07b2a as learning


@pytest.fixture(scope="module")
def population():
    return fixtures.raw_energy_inputs.__wrapped__()


def _identity(project, stage):
    return tuple(project.lineage(item).root_content_id for item in stage.inputs)


def test_explicit_raw_dataset_provenance_policy_for_objects_and_names(tmp_path, population):
    potential, search, recipe = population
    raw = relaxation.evaluate_energy(search.best.build(settings=recipe), potential=potential)
    evidence = {"status": "unknown", "calculator_uid": None, "limitation": "Unidentified test calculator"}
    unknown = replace(raw, calculator_evidence=evidence)
    strict = DatasetSettings("calm.raw_energy.v1")
    permissive = replace(strict, require_complete_provenance=False)
    settings = calm.CampaignSettings(("dataset",), dataset_source="explicit", dataset_settings=strict)
    outcomes = []
    for index, source in enumerate((raw, "saved")):
        path = tmp_path / str(index)
        case = calm.CampaignCase("pair", search.surface_a, search.surface_b,
                                            initial_dataset_results=(source,))
        with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
            with pytest.raises(ProjectPersistenceError, match="calculator identity"):
                project.save(unknown, name="saved")
            with pytest.raises(ValueError, match="Incomplete dataset provenance"):
                project.create_campaign(name="strict", cases=(replace(case, initial_dataset_results=(unknown,)),),
                                        settings=settings)
            with pytest.raises(ProjectPersistenceError, match="calculator identity"):
                project.create_campaign(name="invalid", cases=(replace(case, initial_dataset_results=(unknown,),
                                        dataset_settings=permissive),), settings=settings)
            assert project.names() == ()
            project.save(raw, name="saved")
            campaign = project.create_campaign(name="study", cases=(replace(case, dataset_settings=permissive),),
                                               settings=settings)
            declaration_id = campaign.declaration_id
        with calm.open_project(path) as project:
            campaign = project.load("study")
            assert campaign.declaration_id == declaration_id
            assert campaign.effective_settings[0].dataset_settings == permissive
            initial, = campaign.cases[0].initial_dataset_results
            assert initial.calculator_evidence == raw.calculator_evidence
            report = campaign.run()
            assert report.status == "completed"
            dataset = report.cases[0].dataset
            assert dataset.members[0].calculator_evidence == raw.calculator_evidence
            assert dataset.to_rows()[0]["raw_energy.calculator_id"] == raw.calculator_evidence["calculator_uid"]
            assert dataset.validate().ok
            ids = _identity(project, report.cases[0].stages[-1])
        with calm.open_project(path) as project:
            reopened, = project.load("study").reports()
            assert _identity(project, reopened.cases[0].stages[-1]) == ids
            assert reopened.to_rows() == report.to_rows()
            assert reopened.cases[0].dataset.content_id == dataset.content_id
            assert project.load(dataset.name).members[0].calculator_evidence == raw.calculator_evidence
            assert project.load("saved").calculator_evidence == raw.calculator_evidence
            outcomes.append((declaration_id, ids, dataset.content_id, dataset.to_rows(), report.to_rows()))
    assert outcomes[0] == outcomes[1]


@pytest.mark.parametrize("mode", ["interface", "raw_energy", "thermodynamic", "learning", "explicit"])
def test_managed_dataset_matches_explicit_population(tmp_path, population, mode, monkeypatch):
    potential, search, recipe = population
    interface = search.best.build(settings=recipe)
    schema = {"explicit": "interface", "learning": "interface_learning"}.get(mode, mode)
    settings = learning.settings() if mode == "learning" else DatasetSettings(f"calm.{schema}.v1")
    options = {}
    initial = {}
    a, b = search.surface_a, search.surface_b
    if mode == "explicit":
        initial["initial_dataset_results"] = ("saved", interface.candidate.build(settings=replace(recipe, alpha=.8)))
    elif mode == "interface":
        initial["initial_search"] = search
        options.update(build_selection=calm.CampaignBuildSelection("top", n=1), build_settings=recipe)
    else:
        initial["initial_interfaces"] = (interface,)
        options["potential"] = potential
        if mode in {"learning", "thermodynamic"}:
            options["energy_convention"] = EnergyConvention("interface_excess_strained_bulk", 2)
        if mode == "learning":
            options["relax_settings"] = RelaxSettings(fmax=.5, steps=5)
    stages = {"explicit": (), "interface": ("build",), "learning": ("relax", "energy")}.get(mode, ("energy",))
    path = tmp_path / "project"
    oracle_path = tmp_path / "oracle"
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        if mode == "explicit":
            project.save(interface, name="saved")
            monkeypatch.setattr(type(potential), "calculator", lambda *_: pytest.fail("calculator initialized"))
            monkeypatch.setattr(relaxation, "evaluate_energy", lambda *_: pytest.fail("energy evaluated"))
        case = calm.CampaignCase("pair", a, b, **initial,
            dataset_settings=settings, dataset_source=mode, dataset_name="chosen" if mode == "explicit" else None)
        campaign = project.create_campaign(name="study", cases=(case,), settings=calm.CampaignSettings(
            (*stages, "dataset"), **options))
        assert project.lineage(campaign).root_content_id == campaign.declaration_id
    with calm.open_project(path) as project:
        campaign = project.load("study")
        assert campaign.cases[0].dataset_settings == settings
        report = campaign.run()
        case_report, = report.cases
        assert report.status == "completed", case_report.stages[-1].failure
        dataset = case_report.dataset
        assert dataset.name == ("chosen" if mode == "explicit" else "study_pair_dataset")
        if mode == "explicit":
            expected = (interface, initial["initial_dataset_results"][1])
        elif mode == "interface":
            expected = case_report.stages[0].results
        elif mode == "raw_energy":
            expected = case_report.stages[0].results
        else:
            terminal = next(item for item in case_report.stages[-2].results if isinstance(item, InterfacialEnergyResult))
            expected = ((LearningSample(case_report.stages[0].results[0], terminal.energy, terminal),)
                        if mode == "learning" else (terminal,))
        with calm.open_project(oracle_path, potential=calm.Potential("ase", "EMT")) as oracle:
            direct = oracle.create_dataset(dataset.name, expected, settings=settings)
            assert direct.content_id == dataset.content_id and direct.to_rows() == dataset.to_rows()
        if mode == "learning":
            assert dataset.validate().valid and not dataset.validate_ml().valid
        ids = _identity(project, case_report.stages[-1])
    with calm.open_project(path) as project:
        reopened, = project.load("study").reports()
        assert _identity(project, reopened.cases[0].stages[-1]) == ids
        assert project.load(dataset.name).content_id == dataset.content_id
    assert reopened.to_rows() == report.to_rows()
    assert reopened.to_rows()[0]["dataset_n_items"] == len(expected)
    assert reopened.cases[0].dataset.to_rows() == dataset.to_rows()


def test_managed_dataset_preflight(population, tmp_path):
    potential, search, recipe = population
    interface = search.best.build(settings=recipe)
    a, b = search.surface_a, search.surface_b
    case = calm.CampaignCase("pair", a, b)
    settings = calm.CampaignSettings(("dataset",), dataset_settings=DatasetSettings(), dataset_source="explicit")
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        for candidate, controls, message in (
            (case, settings, "requires initial_dataset_results"),
            (case, replace(settings, dataset_source="raw_energy"), "requires schema"),
            (replace(case, surface_a=b, surface_b=a, initial_dataset_results=(interface,)), settings, "ordered case surfaces"),
            (replace(case, initial_dataset_results=(interface,)), replace(settings, dataset_source="interface"), "unused"),
            (replace(case, initial_interfaces=(interface,)), replace(settings, stages=("energy", "dataset"),
                potential=potential, dataset_source="learning", dataset_settings=learning.settings()), "requires a relax stage"),
            (replace(case, initial_dataset_results=(interface,), dataset_name="study"), settings, "collides"),
        ):
            with pytest.raises(ValueError, match=message):
                project.create_campaign(name="study", cases=(candidate,), settings=controls)
        with pytest.raises(ValueError, match="only .* substitutions"):
            replace(settings, dataset_name_template="{case.__class__}")
        assert not project.names()


def test_managed_dataset_resume_reselects_and_respects_names(tmp_path, population, monkeypatch):
    potential, search, recipe = population
    interface = search.best.build(settings=recipe)
    cases = tuple(calm.CampaignCase(name, search.surface_a, search.surface_b,
        initial_interfaces=(interface,)) for name in ("ok", "conflict", "upstream_failure"))
    settings = calm.CampaignSettings(("energy", "dataset"), potential=potential,
        dataset_source="raw_energy", dataset_settings=DatasetSettings("calm.raw_energy.v1"))
    raw = relaxation.evaluate_energy(interface, potential=potential)
    calls = []

    def evaluate(*args, **kwargs):
        calls.append(1)
        if len(calls) == 3:
            raise ValueError("injected energy failure")
        return raw

    monkeypatch.setattr(relaxation, "evaluate_energy", evaluate)
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        occupied = project.create_dataset("study_conflict_dataset", [replace(raw, total_energy_eV=raw.total_energy_eV + 1)],
                                          settings=settings.dataset_settings)
        campaign = project.create_campaign(name="study", cases=cases, settings=settings)
        first = campaign.run()
        assert first.status == "partial"
        assert [case.stages[-1].status for case in first.cases] == ["completed", "failed", "not_run"]
        resumed = campaign.run(resume=True)
        assert len(calls) == 6
        assert [case.stages[-1].status for case in resumed.cases] == ["completed", "failed", "completed"]
        assert resumed.cases[0].dataset.content_id == first.cases[0].dataset.content_id
        assert not resumed.cases[0].stages[-1].reused
        assert "already bound" in resumed.cases[1].stages[-1].failure["message"]
        assert project.load(occupied.name).content_id == occupied.content_id
        loaded = project.load("study").reports()[-1]
        assert loaded.to_rows() == resumed.to_rows()
        assert _identity(project, loaded.cases[1].stages[-1]) == _identity(project, resumed.cases[1].stages[-1])


def test_managed_dataset_join_preflight_rejects_invalid_evidence(tmp_path, population):
    potential, search, recipe = population
    interface = search.best.build(settings=recipe)
    relaxed = relaxation.relax_interface(interface, potential=potential, settings=RelaxSettings(fmax=.5, steps=5))
    assert relaxed.converged
    raw = relaxation.evaluate_energy(interface, potential=potential)
    case = calm.CampaignCase("pair", search.surface_a, search.surface_b)
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        with pytest.raises(ValueError, match="same exact Interface"):
            project.create_campaign(name="study", cases=(replace(case, initial_dataset_results=(LearningSample(relaxed, raw),)),
                ), settings=calm.CampaignSettings(("dataset",), dataset_source="explicit", dataset_settings=learning.settings()))
        with pytest.raises(ValueError, match="does not support manual"):
            project.create_campaign(name="study", cases=(replace(case, initial_relaxations=(relaxed,)),),
                settings=calm.CampaignSettings(("energy", "dataset"), potential=potential,
                    energy_convention=EnergyConvention("interface_excess_strained_bulk", 2),
                    reference_settings=ReferenceEnergySettings(), dataset_source="learning", dataset_settings=learning.settings()))
        assert not project.names()


def test_dataset_checkpoint_error_aborts_attempt(tmp_path, population, monkeypatch):
    _, search, recipe = population
    interface = search.best.build(settings=recipe)
    case = calm.CampaignCase("pair", search.surface_a, search.surface_b, initial_dataset_results=(interface,))
    settings = calm.CampaignSettings(("dataset",), dataset_source="explicit", dataset_settings=DatasetSettings())
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        campaign = project.create_campaign(name="study", cases=(case,), settings=settings)

        def fail(*args, **kwargs):
            raise ProjectPersistenceError("injected checkpoint failure")

        with monkeypatch.context() as patch:
            patch.setattr(project, "_write_stage_checkpoint", fail)
            with pytest.raises(ProjectPersistenceError, match="injected checkpoint failure"):
                campaign.run()
        original = project.load("study_pair_dataset").content_id
        assert campaign.run(resume=True).cases[0].dataset.content_id == original
