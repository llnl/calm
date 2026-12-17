"""Focused subprocess qualification of campaign lock/restart behavior."""

from __future__ import annotations

import os
import subprocess
import sys
import time

import pytest

pytest.importorskip("sqlalchemy")


def test_interrupted_process_lock_and_resume_after_committed_search_checkpoint(tmp_path):
    project_dir = tmp_path / "interrupted.calm"
    marker = tmp_path / "build-started"
    source = r'''
import pathlib, sys, time
import calm
from calm.bulk.material import Material
from calm.structure.tutorials import tutorial_structure
from calm.slab.surface import generate_surfaces
from calm.interface.model import InterfaceCandidate
from calm.project.campaign_declarations import CampaignCase, CampaignSettings, CampaignBuildSelection
from calm.interface.settings import SearchSettings, BuildSettings
a=generate_surfaces(Material.from_ase(tutorial_structure("cu")),miller=(1,0,0),layers=2,vacuum=8).one()
b=generate_surfaces(Material.from_ase(tutorial_structure("ni")),miller=(1,0,0),layers=2,vacuum=8).one()
orig=InterfaceCandidate.build
def wait_build(self,*args,**kwargs):
 pathlib.Path(sys.argv[2]).write_text("ready")
 while True: time.sleep(1)
InterfaceCandidate.build=wait_build
p=calm.open_project(sys.argv[1])
c=p.create_campaign(name="run",cases=(CampaignCase(name="pair",surface_a=a,surface_b=b),),
 settings=CampaignSettings(stages=("search","build"),
 search_settings=SearchSettings(max_principal_strain=.1,max_atoms=100,max_supercell_index=2,
 max_candidates=2,surface_symmetry_mode="identity_only"),
 build_selection=CampaignBuildSelection("top",n=1),
 build_settings=BuildSettings(gap=2.4,periodic_gap=2.4)))
c.run()
'''
    child = subprocess.Popen(
        [sys.executable, "-c", source, str(project_dir), str(marker)],
        cwd=os.getcwd(), env={**os.environ, "SPGLIB_OLD_ERROR_HANDLING": "False", "PYTHONPATH": "."},
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and not marker.exists() and child.poll() is None:
            time.sleep(0.05)
        assert marker.exists(), "child never reached build after search checkpoint"
        # A second process loads the declaration and is rejected by the held lock.
        import calm
        competitor = r'''import sys,calm
p=calm.open_project(sys.argv[1]); c=p.load("run")
try: c.run()
except Exception as exc:
 print(type(exc).__name__, str(exc)); p.close(); raise SystemExit(0)
raise SystemExit(8)
'''
        second = subprocess.run([sys.executable, "-c", competitor, str(project_dir)],
            capture_output=True, text=True, check=True,
            env={**os.environ, "SPGLIB_OLD_ERROR_HANDLING":"False", "PYTHONPATH":"."})
        assert "ProjectPersistenceError" in second.stdout and "lock" in second.stdout.lower()
        child.terminate()
        child.wait(timeout=10)
        with calm.open_project(project_dir) as project:
            campaign = project.load("run")
            partial, = campaign.reports()
            assert partial.cases[0].status == "unfinished"
            assert [stage.status for stage in partial.cases[0].stages] == ["completed", "unfinished"]
            report = campaign.run(resume=True)
            assert report.attempt == 2
            assert report.reused is True
            assert report.cases[0].stages[0].reused is True
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        child.stdout.close()
        child.stderr.close()


def test_campaign_report_outputs_materialize_detached_in_fresh_process(tmp_path):
    project_dir = tmp_path / "reports.calm"
    script = r'''
import sys
import calm
from calm.bulk.material import Material
from calm.structure.tutorials import tutorial_structure
from calm.slab.surface import generate_surfaces
from calm.project.campaign_declarations import CampaignCase, CampaignSettings
from calm.interface.settings import SearchSettings
a=generate_surfaces(Material.from_ase(tutorial_structure("cu")),miller=(1,0,0),layers=2,vacuum=8).one()
b=generate_surfaces(Material.from_ase(tutorial_structure("ni")),miller=(1,0,0),layers=2,vacuum=8).one()
p=calm.open_project(sys.argv[1]); c=p.create_campaign(name="search",cases=(CampaignCase(name="pair",surface_a=a,surface_b=b),),
 settings=CampaignSettings(stages=("search",),search_settings=SearchSettings(max_principal_strain=.1,max_atoms=100,
 max_supercell_index=2,max_candidates=2,surface_symmetry_mode="identity_only")))
c.run(); p.close()
'''
    completed = subprocess.run([sys.executable, "-c", script, str(project_dir)],
                   capture_output=True, text=True, env={**os.environ, "SPGLIB_OLD_ERROR_HANDLING":"False", "PYTHONPATH":"."})
    assert completed.returncode == 0, f"stdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
    reader = r'''
import sys,calm
p=calm.open_project(sys.argv[1]); c=p.load("search"); r=c.reports()[0]
assert r.cases[0].stages[0].results[0].scientific_id
p.close()
assert r.cases[0].stages[0].results[0].n_retained >= 0
print(r.status, r.cases[0].stages[0].results[0].n_retained)
'''
    result = subprocess.run([sys.executable, "-c", reader, str(project_dir)],
                            capture_output=True, text=True,
                            env={**os.environ, "SPGLIB_OLD_ERROR_HANDLING":"False", "PYTHONPATH":"."})
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert result.stdout.startswith("completed ")


def test_reopen_retains_existing_campaign_lock_and_rejects_unrelated_files(tmp_path):
    import calm
    from calm.exceptions import ProjectPersistenceError
    from calm.project.campaign_declarations import CampaignCase, CampaignSettings
    from calm.project.snapshot_project import open_snapshot_project
    from calm.bulk.material import Material
    from calm.structure.tutorials import tutorial_structure
    from calm.slab.surface import generate_surfaces
    from calm.interface.settings import SearchSettings

    a = generate_surfaces(Material.from_ase(tutorial_structure("cu")), miller=(1,0,0), layers=2, vacuum=8).one()
    b = generate_surfaces(Material.from_ase(tutorial_structure("ni")), miller=(1,0,0), layers=2, vacuum=8).one()
    project_path = tmp_path / "lock-policy.calm"
    with open_snapshot_project(project_path) as project:
        campaign = project.create_campaign(name="ok", cases=(CampaignCase("pair", a, b),),
            settings=CampaignSettings(stages=("search",), search_settings=SearchSettings(
                max_principal_strain=.1,max_atoms=100,max_supercell_index=2,max_candidates=1,
                surface_symmetry_mode="identity_only")))
        campaign.run()
    lock = project_path / ".campaign.lock"
    assert lock.exists()
    size = lock.stat().st_size
    with calm.open_project(project_path):
        pass
    assert lock.exists() and lock.stat().st_size == size
    unrelated = project_path / "unrelated.txt"
    unrelated.write_text("do not accept")
    with pytest.raises(ProjectPersistenceError):
        calm.open_project(project_path)
    empty = tmp_path / "missing-db.calm"
    empty.mkdir()
    (empty / ".campaign.lock").touch()
    with pytest.raises(ProjectPersistenceError):
        calm.open_project(empty)
    assert not (empty / "calm.sqlite").exists()


def test_checkpoint_batch_rollback_when_one_output_reference_is_missing(tmp_path):
    from sqlalchemy import event
    from sqlalchemy.exc import IntegrityError

    import calm
    from calm.exceptions import ProjectPersistenceError
    from calm.project.storage.codecs import encode_material

    a, b = (calm.generate_surfaces(calm.tutorial_structure(symbol), miller=(1, 0, 0),
                                   layers=2, vacuum=8.).one() for symbol in ("cu", "ni"))
    path = tmp_path / "rollback-checkpoint.calm"
    run_id = "checkpoint-rollback-test"
    scope = dict(run_id=run_id, case_ordinal=0, stage="search")

    def checkpoint(ordinal, output):
        return dict(scope, item_ordinal=ordinal, status="completed",
                    output_content_id=output, diagnostics={})

    with calm.open_project(path) as project:
        campaign = project.create_campaign(
            name="rollback", cases=(calm.CampaignCase("case", a, b),),
            settings=calm.CampaignSettings(stages=("search",),
                                           search_settings=calm.SearchSettings(max_atoms=100)),
        )
        store = project._store
        store.write_campaign_run(run_id=run_id, campaign_id=campaign.declaration_id,
                                 attempt=99, started_at="test-start", status="running")
        output_id = store.write_snapshot(encode_material(a.material))
        second_id = store.write_snapshot(encode_material(b.material))
        assert output_id != second_id
        missing_id = "snapshot:v1:" + "f" * 64
        inserts = []

        # Observe the real database operations. A failure before the first
        # successful write cannot demonstrate rollback of a partially written batch.
        def observe(phase):
            def record(conn, cursor, statement, parameters, context, many):
                if context.isinsert and context.compiled.statement.table.name == "campaign_checkpoints":
                    values = context.compiled_parameters[0]
                    inserts.append((phase, values["item_ordinal"], values["output_content_id"]))
            return record

        event.listen(store._engine, "before_cursor_execute", observe("attempt"))
        event.listen(store._engine, "after_cursor_execute", observe("success"))
        with pytest.raises(ProjectPersistenceError) as caught:
            store.write_campaign_stage_checkpoint(
                **scope, checkpoints=(checkpoint(0, output_id), checkpoint(1, missing_id)),
            )
        cause = caught.value.__cause__
        assert isinstance(cause, IntegrityError)
        assert "FOREIGN KEY constraint failed" in str(cause.orig)
        assert inserts == [("attempt", 0, output_id), ("success", 0, output_id),
                           ("attempt", 1, missing_id)]

    with calm.open_project(path) as project:
        assert project._store.campaign_checkpoints(run_id) == ()
        project._store.write_campaign_stage_checkpoint(
            **scope, checkpoints=(checkpoint(0, output_id), checkpoint(1, second_id)),
        )
    with calm.open_project(path, read_only=True) as project:
        rows = project._store.campaign_checkpoints(run_id)
        assert [(row["item_ordinal"], row["output_content_id"]) for row in rows] == [
            (0, output_id), (1, second_id),
        ]


def test_unexpected_programming_exception_is_not_downgraded_to_scientific_failure(tmp_path, monkeypatch):
    import calm
    import calm.interface.search as search_module
    from calm.project.campaign_declarations import CampaignCase, CampaignSettings
    from calm.interface.settings import SearchSettings
    from calm.bulk.material import Material
    from calm.structure.tutorials import tutorial_structure
    from calm.slab.surface import generate_surfaces
    a = generate_surfaces(Material.from_ase(tutorial_structure("cu")), miller=(1,0,0), layers=2, vacuum=8.).one()
    b = generate_surfaces(Material.from_ase(tutorial_structure("ni")), miller=(1,0,0), layers=2, vacuum=8.).one()
    project = calm.open_project(tmp_path / "unexpected.calm")
    campaign = project.create_campaign(
        name="unexpected", cases=(CampaignCase(name="case", surface_a=a, surface_b=b),),
        settings=CampaignSettings(stages=("search",), search_settings=SearchSettings(max_atoms=100), on_error="record"))
    monkeypatch.setattr(search_module, "search_interfaces", lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("programming defect")))
    with pytest.raises(AssertionError, match="programming defect"):
        campaign.run()
    project.close()
