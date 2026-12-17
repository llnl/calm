"""Only a verified successful execution can supply requested calculator evidence."""

from pathlib import Path

from ase.calculators.emt import EMT
import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.exceptions import ProjectPersistenceError
from calm.project import reuse
from tests.unit import test_batch_worker_p08 as workers
from tests.unit.interface import test_standalone_strain_partition_m05a1 as strain

candidate = workers.candidate
potential_candidate = strain.potential_candidate
potential = workers.EMT


def test_individual_requires_opt_in_and_verified_identity(
    tmp_path, candidate, monkeypatch
):
    original = EMT.calculate
    calls = []

    def count(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(EMT, "calculate", count)
    item = candidate.build(gap=1.7)
    with calm.open_project(tmp_path / "p", potential=potential) as p:
        first = p.calculate(item)
        second = p.calculate(item)
        assert first.total_energy_eV == second.total_energy_eV
        assert len(calls) == 2
    with calm.open_project(tmp_path / "p") as p:
        result = p.calculate(item, reuse=True)
        assert len(calls) == 2 and result.total_energy_eV == first.total_energy_eV
        history = p.history(result)
        assert (
            len(history) == 3
            and history[-1]["reuse"]["attempt_id"] == history[1]["attempt_id"]
        )
        p.calculate(candidate.build(gap=2.1), reuse=True)
        assert len(calls) == 3
        current = reuse.runtime()
        monkeypatch.setattr(
            reuse, "runtime", lambda: dict(current, implementation="other")
        )
        p.calculate(item, reuse=True)
        assert len(calls) == 4
    with (
        calm.open_project(tmp_path / "geometry") as p,
        pytest.raises(ProjectPersistenceError),
    ):
        p.calculate(item, reuse=True)


def test_convergence_overrides_and_trajectory_evidence(tmp_path, candidate):
    item = candidate.build(gap=1.7)
    settings = calm.RelaxSettings(fmax=2.0, steps=1)
    with calm.open_project(
        tmp_path / "p", potential=potential, trajectory_directory=tmp_path / "trajs"
    ) as p:

        def relax(**kw):
            return p.calculate(
                item,
                operation="relax_interface",
                reuse=True,
                settings=kw.pop("settings", settings),
                **kw,
            )

        assert relax().converged and relax().converged
        assert p.history()[-1]["reuse"]["source"]
        assert relax(retention="history").retained.history
        assert "source" not in p.history()[-1]["reuse"]
        result = relax(retention="trajectory")
        assert (
            relax(retention="trajectory").retained.trajectory
            == result.retained.trajectory
        )
        assert p.history()[-1]["reuse"]["source"]
        Path(result.retained.trajectory.path).write_bytes(b"changed")
        assert (
            relax(retention="trajectory").retained.trajectory
            != result.retained.trajectory
        )
        assert "source" not in p.history()[-1]["reuse"]
        for _ in range(2):
            assert not relax(
                settings=calm.RelaxSettings(fmax=0.0001, steps=1)
            ).converged
            assert "source" not in p.history()[-1]["reuse"]


def _interrupted(project, candidate, monkeypatch):
    item = candidate.build(gap=1.7)
    cases = tuple(
        calm.CampaignCase(
            name, item.surface_a, item.surface_b, initial_interfaces=(item,)
        )
        for name in ("complete", "interrupted")
    )
    campaign = project.create_campaign(
        name="trials",
        cases=cases,
        settings=calm.CampaignSettings(
            stages=("refine", "relax", "energy"),
            potential=potential,
            registry_settings=calm.RegistrySettings(steps=2, seed=137),
            relax_settings=calm.RelaxSettings(fmax=5.0, steps=1),
        ),
    )
    original = project._execute_refinement_stage

    def interrupt(campaign, case, *args, **kwargs):
        if case.name == "interrupted":
            raise KeyboardInterrupt
        return original(campaign, case, *args, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(project, "_execute_refinement_stage", interrupt)
        with pytest.raises(KeyboardInterrupt):
            campaign.run()
    assert campaign.reports()[0].cases[0].status == "completed"


@pytest.mark.parametrize("mode", ["default", "implementation", "retention", "force"])
def test_campaign_resume_validates_each_boundary(
    tmp_path, potential_candidate, monkeypatch, mode
):
    candidate, potential = potential_candidate
    with calm.open_project(tmp_path, potential=potential) as p:
        _interrupted(p, candidate, monkeypatch)
    with calm.open_project(tmp_path) as p:
        campaign = p.load("trials")
        old = campaign.reports()[0]
        if mode == "implementation":
            saved = reuse.runtime()
            monkeypatch.setattr(
                reuse, "runtime", lambda: dict(saved, implementation="changed")
            )
        def unexpected_read(*args):
            pytest.fail("Calculator recovery must consume the attempt snapshot")

        monkeypatch.setattr(p._store, "campaign_checkpoints_by_stage", unexpected_read)
        resumed = campaign.run(
            resume=True,
            reuse=mode != "force",
            retention="history" if mode == "retention" else None,
        )
        assert resumed.status == "completed"
        expected = {"default": [True] * 3, "retention": [True, False, False]}.get(
            mode, [False] * 3
        )
        for report in (resumed, campaign.reports()[-1]):
            assert [stage.reused for stage in report.cases[0].stages] == expected
            assert not any(stage.reused for stage in report.cases[1].stages)
            assert all(
                stage.source_run_id == old.run_id
                for stage in report.cases[0].stages
                if stage.reused
            )
            original = old.cases[0].stages
            assert (
                original[0].results[0].effective_seed
                == report.cases[0].stages[0].results[0].effective_seed
            )
            assert (
                original[-1].results[0].total_energy_eV
                == report.cases[0].stages[-1].results[0].total_energy_eV
            )


def test_reuse_provenance_and_changed_wrapper(tmp_path, candidate, monkeypatch):
    from functools import wraps
    from calm.interface.refinement import relaxation

    item = candidate.build()
    with calm.open_project(tmp_path, potential=potential) as p:
        first = p.calculate(item)
        before = p.lineage(first).to_rows()
        assert p.calculate(item, reuse=True).total_energy_eV == first.total_energy_eV
        assert before == p.lineage(first).to_rows()
        assert not any(row.get("kind") == "operation_attempt" for row in before)
        original = relaxation.evaluate_energy
        calls = []

        @wraps(original)
        def changed(*args, **kwargs):
            calls.append(1)
            return original(*args, **kwargs)

        monkeypatch.setattr(relaxation, "evaluate_energy", changed)
        p.calculate(item, reuse=True)
        assert calls == [1] and "source" not in p.history()[-1]["reuse"]
        reuse.runtime()["implementation"] = "tampered"
        assert reuse.runtime()["implementation"] != "tampered"


@pytest.mark.parametrize("change", ["runtime", "redirected"])
def test_geometry_requires_matching_implementation_and_ordered_output(
    tmp_path, candidate, monkeypatch, change
):
    a, b = candidate.surface_a, candidate.surface_b
    case = calm.CampaignCase("one", a, b)
    settings = calm.CampaignSettings(
        stages=("search", "build"),
        search_settings=calm.SearchSettings(
            max_supercell_index=2, max_principal_strain=0.1, max_candidates=2
        ),
        build_selection=calm.CampaignBuildSelection("top", n=1),
        build_settings=calm.BuildSettings(),
    )
    with calm.open_project(tmp_path) as p:
        campaign = p.create_campaign(name="check", cases=(case,), settings=settings)

        def interrupt(*args, **kwargs):
            raise KeyboardInterrupt

        with monkeypatch.context() as m:
            m.setattr(p, "_selection_for_search", interrupt)
            with pytest.raises(KeyboardInterrupt):
                campaign.run()
        if change == "runtime":
            saved = reuse.runtime()
            monkeypatch.setattr(
                reuse, "runtime", lambda: dict(saved, implementation="changed")
            )
        else:
            other = calm.search_interfaces(
                b, a, max_supercell_index=2, max_principal_strain=0.1, max_candidates=1
            )
            p.save(other, name="other")
            with p._store._writer() as conn:
                conn.exec_driver_sql(
                    "UPDATE campaign_checkpoints SET output_content_id=(SELECT content_id FROM names WHERE name='other') WHERE stage='search'"
                )
        report = campaign.run(resume=True)
        search, build = report.cases[0].stages
        assert not search.reused and build.status == "completed"
        assert search.results[0].surface_a.scientific_id == a.scientific_id
