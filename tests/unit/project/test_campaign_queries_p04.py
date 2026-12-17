"""P04 campaign predicates over real checkpoints and their retained scientific inputs."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.interface.settings import BuildSettings, RelaxSettings, SearchSettings
from calm.project.storage.history import campaign_attempt_sql


@pytest.fixture(scope="module")
def campaign_project(tmp_path_factory):
    path = tmp_path_factory.mktemp("campaign-queries")
    potential = calm.Potential("ase", "EMT")
    a, b = (
        calm.generate_surfaces(
            calm.tutorial_structure(element), miller=(1, 0, 0), layers=2
        ).one()
        for element in ("cu", "ni")
    )
    settings = calm.CampaignSettings(
        stages=("search", "build"),
        search_settings=SearchSettings(
            max_supercell_index=2,
            max_candidates=2,
            max_principal_strain=0.1,
            surface_symmetry_mode="identity_only",
        ),
        build_selection=calm.CampaignBuildSelection("top", n=2),
        build_settings=BuildSettings(gap=2.4),
    )
    with calm.open_project(path, potential=potential) as project:
        campaign = project.create_campaign(
            name="build", cases=(calm.CampaignCase("pair", a, b),), settings=settings
        )
        for _ in range(2):
            report = campaign.run()
            assert report.status == "completed"
        targets = report.cases[0].stages[-1].results
        assert len(targets) == 2
        case = calm.CampaignCase("pair", a, b, initial_interfaces=targets)
        for stage, controls in (
            ("energy", {}),
            ("relax", {"relax_settings": RelaxSettings(fmax=1e-14, steps=1)}),
        ):
            report = project.create_campaign(
                name=stage,
                cases=(case,),
                settings=calm.CampaignSettings(
                    (stage,), potential=potential, **controls
                ),
            ).run()
            assert report.status == ("failed" if stage == "relax" else "completed")
    with calm.open_project(path, read_only=True) as project:
        yield project


@pytest.mark.parametrize(
    "direction,role", [("producer", "outputs"), ("consumer", "inputs")]
)
def test_projected_links_match_reopened_history(campaign_project, direction, role):
    project = campaign_project
    attempts = project.history()
    assert len(attempts) == 6
    expected = {
        (dep["content_id"], row["attempt_id"], row["operation"], row["status"])
        for row in attempts
        for dep in row[role]
    }
    with project._store._reader() as conn:
        rows = conn.exec_driver_sql(campaign_attempt_sql(direction)).all()
    actual = []
    for content_id, payload in rows:
        record = json.loads(payload)
        actual.append(
            (content_id, record["attempt_id"], record["operation"], record["status"])
        )
    assert sorted(actual) == sorted(expected)


def test_campaign_stage_predicates_preserve_attempt_boundaries(campaign_project):
    project = campaign_project

    def stage(direction, operation, status):
        return direction, (
            "and",
            ("operation", "==", operation),
            ("status", "==", status),
        )

    built = project.structures().where(stage("producer", "campaign.build", "completed"))
    assert built.count() == 2
    assert built.where(stage("consumer", "campaign.energy", "completed")).count() == 2
    assert built.where(stage("consumer", "campaign.relax", "failed")).count() == 2
    assert built.where(stage("consumer", "campaign.energy", "failed")).count() == 0
    failed = stage("producer", "campaign.relax", "failed")
    assert project.results().where(failed).count() == 2
    terminals = project.structures().where(failed).page()
    assert len(terminals) == 2
    for entry in terminals:
        assert entry.details["stage"] == "relaxed"
        (attempt,) = project.history(entry, direction="upstream")
        assert attempt["operation"] == "campaign.relax"
        assert attempt["status"] == "failed"


def test_study_membership_and_named_scope(campaign_project):
    p = campaign_project
    assert (
        p.results()
        .where(("or", ("study", "==", "energy"), ("study", "==", "relax")))
        .count()
        == 4
    )
    with pytest.raises(KeyError):
        p.results().where(("not", ("study", "==", "unknown"))).count()
    assert (
        p.candidates().where("study", "==", "build").count()
        == p.candidates(study="build").count()
        == 2
    )
