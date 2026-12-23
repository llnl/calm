"""Only a verified successful execution can supply requested calculator evidence."""

from pathlib import Path

from ase.calculators.emt import EMT
import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.exceptions import ProjectPersistenceError
from calm.project import reuse
from tests.unit import project_inputs
from tests.unit.project import test_snapshot_codecs_m06b3c

cu_ni_interface = test_snapshot_codecs_m06b3c.cu_ni_interface

candidate = project_inputs.candidate
potential = project_inputs.EMT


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


def test_worker_cannot_reuse_the_host_emt_implementation(tmp_path, candidate, monkeypatch):
    import sys
    from calm.calculators import isolated
    from calm.calculators.exceptions import CalculatorBuildError

    worker = calm.Potential.isolated("ase", prefix=sys.prefix)
    item = candidate.build(gap=1.7)
    with calm.open_project(tmp_path / "study", potential=worker) as project:
        project.calculate(item)
        monkeypatch.setattr(isolated, "_bindings", {})
        with pytest.raises(CalculatorBuildError, match="Register"):
            project.calculate(item, reuse=True)


def test_named_reuse_checks_exact_output_and_evidence(tmp_path, candidate, monkeypatch):
    item = candidate.build(gap=1.7)
    fixed = calm.RelaxSettings(fmax=2.0, steps=1)
    kwargs = dict(operation="relax_interface", settings=fixed, retention="trajectory")
    path, trajs = tmp_path / "p", tmp_path / "trajectories"
    with calm.open_project(path, potential=potential, trajectory_directory=trajs) as p:
        earlier = p.calculate(item, **kwargs, name="early")
        later = p.calculate(item, **kwargs, name="late")
        assert earlier.retained.trajectory != later.retained.trajectory
        p.save(candidate.build(gap=2.4), name="retired")
        p.apply_cleanup(p.preview_cleanup(names=["retired"]))
    with calm.open_project(path, create=False, trajectory_directory=trajs) as p:
        for name, expected in (("early", earlier), ("late", later)):
            found = p.calculate(item, **kwargs, name=name, reuse=True)
            assert found.retained.trajectory == expected.retained.trajectory
            assert p.history()[-1]["reuse"]["source"]
        old = p.names()
        for source, controls in [
            (candidate.build(gap=2.1), kwargs),
            (item, dict(kwargs, retention="final")),
            (item, dict(kwargs, settings=calm.RelaxSettings(fmax=0.2, steps=3))),
        ]:
            with pytest.raises(ProjectPersistenceError, match="already bound"):
                p.calculate(source, **controls, name="early", reuse=True)
        assert p.names() == old
        monkeypatch.setattr(EMT, "calculate", lambda *a, **k: pytest.fail("ran calculator"))
        with pytest.raises(ProjectPersistenceError, match="retired"):
            p.calculate(item, name="retired")


def test_verify_input_geometry_settings_and_calculator(cu_ni_interface):
    built = cu_ni_interface
    other = built.candidate.build(gap=2.4, translation=(0.1, 0.2))
    registry = calm.search_registry(built, calculator=EMT(), steps=2, seed=1)
    relaxed = calm.relax_interface(built, calculator=EMT(), settings=calm.RelaxSettings(steps=1))
    for result, evidence in ((registry, registry.calculator), (relaxed, relaxed.calculator_evidence)):
        assert result.require_source(built, settings=result.settings,
                                     calculator_uid=evidence["calculator_uid"]) is result
        with pytest.raises(calm.UnsupportedOperationError, match="geometry"):
            result.require_source(other)
        with pytest.raises(calm.UnsupportedOperationError, match="settings"):
            result.require_source(built, settings=calm.RelaxSettings(steps=10))
        with pytest.raises(calm.UnsupportedOperationError, match="calculator"):
            result.require_source(built, calculator_uid="another")


def test_named_failure_retains_attempt_and_leaves_success_name_available(tmp_path, candidate, monkeypatch):
    item = candidate.build(gap=1.7)

    def fail(*args, **kwargs):
        raise RuntimeError("calculator unavailable")

    with calm.open_project(tmp_path, potential=potential) as project:
        with monkeypatch.context() as context:
            context.setattr(EMT, "calculate", fail)
            with pytest.raises(calm.CalculationError):
                project.calculate(item, name="total", reuse=True)
        assert "total" not in project.names()
        success = project.calculate(item, name="total", reuse=True)
        assert project.load("total").total_energy_eV == success.total_energy_eV
        assert [r["status"] for r in project.history()] == ["failed", "completed"]


def test_managed_bulk_scan_and_registry_reuse(tmp_path, monkeypatch):
    material = calm.Material.from_ase(calm.tutorial_structure("cu"))
    bulk = calm.BulkOptimizationSettings(relax_cell=False)
    scan = calm.StrainPartitionSettings(target_metric="potential_energy_density_eV_per_A2", alphas=(0., .5, 1.))
    registry = calm.RegistrySettings(steps=4, seed=15)
    surfaces = []
    for key in ("cu", "ni"):
        source = calm.Material.from_ase(calm.tutorial_structure(key))
        optimized = calm.optimize_bulk(source, settings=bulk, potential=potential).require_converged()
        surfaces.append(calm.generate_surfaces(optimized, miller=(1, 0, 0), layers=2).one())
    cu_ni_interface = calm.search_interfaces(*surfaces, max_supercell_index=2).require_best().build(gap=2.4)
    sources = [(material, "optimize_bulk", bulk), (cu_ni_interface, "scan_strain_partition", scan),
               (cu_ni_interface, "search_registry", registry)]
    with calm.open_project(tmp_path, potential=potential) as p:
        for source, operation, controls in sources:
            p.calculate(source, operation=operation, settings=controls, name=operation, reuse=True)
    with calm.open_project(tmp_path, create=False) as p:
        for source, operation, controls in sources:
            result = p.calculate(source, operation=operation, settings=controls, name=operation, reuse=True)
            assert p.history()[-1]["reuse"]["source"]
            if operation == "search_registry":
                assert result.effective_seed == p.load(operation).effective_seed
                assert sum(r["is_selected"] for r in result.to_rows()) == 1
            if operation == "scan_strain_partition":
                assert sum(r["is_selected"] for r in result.to_rows()) == 1
        from dataclasses import replace

        with pytest.raises(ProjectPersistenceError, match="already bound"):
            p.calculate(cu_ni_interface, operation="search_registry", name="search_registry",
                        settings=replace(registry, seed=16), reuse=True)
        monkeypatch.setattr(EMT, "calculate", lambda *args: pytest.fail("unexpected evaluation"))
        for source, operation, controls in sources:
            with pytest.raises(ProjectPersistenceError, match="already bound"):
                p.calculate(source, operation=operation, settings=controls, name=operation, reuse=True)


def test_refinement_plans_and_reuse_keep_strain_objectives_distinct(tmp_path, potential_candidate):
    match, potential = potential_candidate
    search = calm.search_interfaces(
        match.surface_a, match.surface_b, max_supercell_index=2, max_principal_strain=.05,
        max_atoms=100, max_candidates=None, surface_symmetry_mode="identity_only",
    ).require_complete()
    match = search.require_best()
    build = calm.BuildSettings(alpha=.5, gap=2.4, periodic_gap=2.6, translation=(.5, .5))
    registry = calm.RegistrySettings(steps=2, seed=14)
    relaxation = calm.RelaxSettings(fmax=5., steps=1, relax_cell=False)
    settings = {
        "legacy": calm.StrainPartitionSettings("potential_energy_density_eV_per_A2", (0., 1.)),
        "total": calm.StrainPartitionSettings("total_energy_eV", (0., 1.)),
    }
    path = tmp_path / "objectives.calm"
    scan_rows = {}
    with calm.open_project(path, potential=potential) as p:
        p.save(search, name="search")
        for label, controls in settings.items():
            plan = p.plan_refinement(
                [("search", match.occurrence_id)], build=build, scan=controls,
                registry=registry, relaxation=relaxation, labels=[label],
            )
            p.save(plan, name=f"{label}-plan")
            source = match.build(settings=build)
            p.save(source, name=f"{label}-built")
            scan = p.calculate(source, operation="scan_strain_partition", settings=controls,
                               name=f"{label}-strain", reuse=True)
            assert not p.history()[-1]["reuse"].get("source")
            scan_rows[label] = scan.to_rows()
            point = scan.require_best_interface()
            state, = p.progress(f"{label}-plan")["rows"]
            assert state["next_stage"] == "registry"
            refined = p.calculate(point, operation="search_registry", settings=registry,
                                  name=f"{label}-registry", reuse=True)
            assert state["effective_seed"] == refined.effective_seed
            relaxed = p.calculate(refined.require_best_interface(), operation="relax_interface",
                                  settings=relaxation, name=f"{label}-relaxation", reuse=True)
            p.calculate(relaxed.require_converged(), name=f"{label}-terminal-energy", reuse=True)
        names = p.names()
        ids = {name: p.lineage(name).root_content_id for name in names}
        assert ids["total-strain"] != ids["legacy-strain"]
        assert ids["total-plan"] != ids["legacy-plan"]
    with calm.open_project(path, create=False) as p:
        for label, other in (("legacy", "total"), ("total", "legacy")):
            source = p.load(f"{label}-built")
            scan = p.load(f"{label}-strain")
            assert scan.to_rows() == scan_rows[label]
            assert scan.require_best_interface().candidate.occurrence_id == match.occurrence_id
            result, = p.progress(f"{label}-plan", include_results=True)["rows"]
            assert result["status"] == "completed"
            registry_result = result["stages"]["registry"]["result"]
            relaxation_result = result["stages"]["relaxation"]["result"]
            assert registry_result.require_source(scan.require_best_interface()) is registry_result
            assert relaxation_result.require_source(registry_result.require_best_interface()) is relaxation_result
            kwargs = dict(operation="scan_strain_partition", name=f"{label}-strain")
            assert p.check_reuse(source, settings=settings[label], **kwargs)["decision"] == "verified"
            before = p.history()
            assert p.check_reuse(source, settings=settings[other], **kwargs)["decision"] == "incompatible"
            with pytest.raises(ProjectPersistenceError, match="different settings"):
                p.calculate(source, settings=settings[other], reuse=True, **kwargs)
            assert p.history() == before
        assert names == p.names()
        assert {name: p.lineage(name).root_content_id for name in names} == ids


def test_named_decision_and_override_preserve_execution_evidence(tmp_path, candidate, monkeypatch):
    source = candidate.build(gap=1.7)
    controls = dict(name="accepted", operation="relax_interface", settings=calm.RelaxSettings(fmax=2, steps=1))
    with calm.open_project(tmp_path, potential=potential) as project:
        assert project.check_reuse(source, **controls)["decision"] == "missing"
        result = project.calculate(source, **controls)
        assert result.converged
        before = project.history()
    with calm.open_project(tmp_path, read_only=True) as project:
        verified = project.check_reuse(source, **controls)
        assert verified["decision"] == "verified"
        assert verified["attempt_id"] == before[-1]["attempt_id"]
        assert project.history() == before
    with calm.open_project(tmp_path, create=False) as project:
        for item, request in (
            (candidate.build(gap=2.1), controls),
            (source, dict(controls, settings=calm.RelaxSettings(fmax=2, steps=2))),
            (source, dict(controls, retention="history")),
        ):
            check = project.check_reuse(item, **request)
            assert check["decision"] == "incompatible" and check["source"] == verified["source"]
            with pytest.raises(ProjectPersistenceError, match="already bound"):
                project.calculate(item, **request, reuse=True)
        with monkeypatch.context() as patch:
            patch.setattr(EMT, "calculate", lambda *a, **kw: pytest.fail("evaluated"))
            assert project.check_reuse(source, **controls)["decision"] == "incompatible"
            with pytest.raises(ProjectPersistenceError, match="implementation"):
                project.calculate(source, **controls, reuse=True)
            with pytest.raises(ValueError, match="unverifiable"):
                project.calculate(source, **controls, reuse=True, accept_unverified="cannot override a mismatch")
        assert project.history() == before
        monkeypatch.setattr(reuse, "_identity", lambda *_: None)
        assert project.check_reuse(source, **controls)["decision"] == "unverifiable"
        with pytest.raises(ProjectPersistenceError, match="unverified"):
            project.calculate(source, **controls, reuse=True)
        assert project.history() == before
        reason = "Compared the installed provider and model against the run log"
        project.calculate(source, **controls, reuse=True, accept_unverified=reason)
        decision = project.history()[-1]["reuse"]
        assert decision["accepted_reason"] == reason and decision["source"] == verified["source"]
        assert project.check_reuse(source, **controls)["decision"] == "unverifiable"
        assert project.load("accepted").converged


def test_named_reuse_does_not_substitute_an_identical_new_execution(tmp_path, candidate, monkeypatch):
    original = EMT.calculate
    item = candidate.build()
    with calm.open_project(tmp_path, potential=potential) as project:
        project.calculate(item, name="first")
        producer = project.history()[-1]["attempt_id"]
        monkeypatch.setattr(EMT, "calculate", lambda *a, **kw: original(*a, **kw))
        project.calculate(item, name="second")
        assert project.lineage("first").root_content_id == project.lineage("second").root_content_id
        first = project.check_reuse(item, name="first", operation="evaluate_energy")
        assert first["decision"] == "incompatible" and first["attempt_id"] == producer
        assert project.check_reuse(item, name="second", operation="evaluate_energy")["decision"] == "verified"
