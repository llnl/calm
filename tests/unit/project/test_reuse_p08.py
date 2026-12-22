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
