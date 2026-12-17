"""No additional ASE requests, bounded trajectories and portable final evidence."""

from dataclasses import replace
import subprocess
import sys

import numpy as np
import pytest
from ase.calculators.calculator import Calculator, all_changes
from ase.calculators.emt import EMT
from ase.optimize import BFGS

import calm

POTENTIAL = calm.Potential("ase", "EMT")


class CountingEMT(EMT):
    calm_spec = POTENTIAL.to_spec()

    def __init__(self):
        super().__init__()
        self.calls = []

    def get_property(self, name, atoms=None, allow_calculation=True):
        self.calls.append((name, allow_calculation))
        return super().get_property(name, atoms, allow_calculation)


class Partial(Calculator):
    implemented_properties = ["energy", "forces"]
    calm_spec = POTENTIAL.to_spec()

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.results = {
            key: 1.0 if key == "energy" else np.zeros((len(self.atoms), 3))
            for key in properties
        }


@pytest.fixture(scope="module")
def built():
    a, b = [
        calm.generate_surfaces(
            calm.tutorial_structure(key), miller=(1, 0, 0), layers=2
        ).one()
        for key in ("cu", "ni")
    ]
    return calm.search_interfaces(
        a, b, max_supercell_index=1, max_principal_strain=0.1
    )[0].build(gap=1.6)


@pytest.mark.parametrize("level", ["final", "history", "trajectory"])
def test_identical_requests_against_independent_ase_control(level, built, tmp_path):
    reference = built.to_ase()
    reference.calc = CountingEMT()
    control = BFGS(reference, logfile=None)
    control.run(fmax=0.001, steps=3)
    energy = reference.get_potential_energy()
    forces = reference.get_forces()
    expected_calls = reference.calc.calls.copy()
    calc = CountingEMT()
    path = tmp_path / "result.traj" if level == "trajectory" else None
    result = calm.relax_interface(
        built, calculator=calc, retention=level, trajectory=path, fmax=0.001, steps=3
    )
    assert calc.calls == expected_calls
    recorded = result.retained
    assert recorded.energy_eV == energy
    np.testing.assert_array_equal(recorded.forces_eV_per_A, forces)
    np.testing.assert_array_equal(
        recorded.stress_eV_per_A3, reference.calc.results["stress"]
    )
    assert recorded.level == level
    assert result.n_steps == control.nsteps == 3
    if level == "final":
        assert not recorded.history
    else:
        assert [s.step for s in recorded.history] == list(range(result.n_steps + 1))
        assert recorded.history[-1].energy_eV == energy
        assert recorded.history[-1].max_force_eV_per_A == pytest.approx(
            np.linalg.norm(forces, axis=1).max()
        )
    if path is None:
        assert recorded.trajectory is None and not list(tmp_path.iterdir())
    else:
        with recorded.trajectory.open() as frames:
            assert len(frames) == recorded.trajectory.frames == result.n_steps + 1
            np.testing.assert_array_equal(frames[0].positions, built.to_ase().positions)
            np.testing.assert_array_equal(frames[-1].positions, reference.positions)
            for frame, point in zip(frames, recorded.history, strict=True):
                assert frame.info == {
                    "calm_owner": recorded.trajectory.owner,
                    "step": point.step,
                }
                assert frame.get_potential_energy() == point.energy_eV
                assert (
                    np.linalg.norm(frame.get_forces(), axis=1).max()
                    == point.max_force_eV_per_A
                )
    pytest.importorskip("sqlalchemy")
    with calm.open_project(tmp_path / "study", potential=POTENTIAL) as p:
        p.save(result, name="trial")
        assert p.load("trial").retained == recorded
        assert (
            p.results()
            .where("retention", "==", level)
            .where("has_stress", "==", True)
            .count()
            == 1
        )
    assert calc.calls == expected_calls


def test_unavailable_results_and_stale_cache(built, tmp_path):
    from calm.operations.retention import final_values

    energy = calm.evaluate_energy(built, calculator=Partial())
    assert energy.retained.energy_eV == 1.0
    assert energy.retained.forces_eV_per_A is energy.retained.stress_eV_per_A3 is None
    relaxation = calm.relax_interface(built, calculator=Partial(), retention="history")
    assert relaxation.retained.energy_eV == 1.0
    assert relaxation.retained.forces_eV_per_A is not None
    assert relaxation.retained.stress_eV_per_A3 is None
    atoms = built.to_ase()
    atoms.calc = CountingEMT()
    assert final_values(atoms, None).energy_eV is None
    atoms.get_forces()
    atoms.positions[0, 0] += 1
    assert final_values(atoms, None).forces_eV_per_A is None
    pytest.importorskip("sqlalchemy")
    with calm.open_project(tmp_path, potential=POTENTIAL) as p:
        p.save(energy, name="single")
        p.save(relaxation, name="relax")
        assert p.results().where("has_forces", "==", False).count() == 1
        assert p.results().where("has_stress", "==", False).count() == 2
        assert p.load("single").retained == energy.retained


def test_move_reopen_and_remap_bulk(tmp_path, built):
    pytest.importorskip("sqlalchemy")
    path = tmp_path / "original"
    external = tmp_path / "scratch"
    result = calm.optimize_bulk(
        calm.tutorial_structure("cu"),
        potential=POTENTIAL,
        retention="trajectory",
        trajectory=external / "cu.traj",
        steps=4,
    )
    ref = result.retained.trajectory
    assert ref.verify(check=False) == "unverified"
    assert ref.verify() == "match"
    with calm.open_project(path, potential=POTENTIAL) as p:
        p.save(result, name="cu")
        p.save(built, name="structure")
    moved = path.rename(tmp_path / "moved")
    relocated = external.rename(tmp_path / "transferred")
    assert not list(moved.glob("*.traj"))
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import calm,sys
with calm.open_project(sys.argv[1], read_only=True) as p:
    assert p.summary()["results"]==1
    assert p.results().where("retention","==","trajectory").count()==1
    assert p.load("cu").retained.trajectory.verify()=="missing"
    assert p.load("structure").candidate.build().n_atoms>0
""",
            str(moved),
        ],
        check=True,
    )
    with calm.open_project(moved, read_only=True) as p:
        restored = p.load("cu")
        assert restored.retained == result.retained
        ref = restored.retained.trajectory
        assert ref.verify() == "missing"
        with pytest.raises(FileNotFoundError):
            ref.open()
        mapping = {external: relocated}
        assert ref.verify(remap=mapping) == "match"
        with ref.open(remap=mapping) as frames:
            assert len(frames) == restored.n_steps + 1
            np.testing.assert_array_equal(frames[-1].cell, restored.terminal_atoms.cell)
        with ref.location(remap=mapping).open("ab") as stream:
            stream.write(b"modified")
        assert ref.verify(remap=mapping) == "changed"
        with pytest.raises(ValueError, match="checksum"):
            ref.open(remap=mapping)
        assert p.results().where("has_forces", "==", True).count() == 1


def test_policy_precedence_and_no_scope_leak(tmp_path, built):
    pytest.importorskip("sqlalchemy")
    with calm.open_project(
        tmp_path / "study", potential=POTENTIAL, retention="history"
    ) as p:
        assert (
            calm.relax_interface(built, potential=POTENTIAL, steps=1).retained.level
            == "final"
        )
        with p._record():
            result = calm.relax_interface(built, potential=POTENTIAL, steps=1)
            assert result.retained.level == "history"
            result = calm.relax_interface(
                built, potential=POTENTIAL, steps=1, retention="final"
            )
            assert result.retained.level == "final"
        case = calm.CampaignCase(
            name="one",
            surface_a=built.surface_a,
            surface_b=built.surface_b,
            initial_interfaces=(built,),
        )
        settings = calm.CampaignSettings(
            stages=("relax",),
            relax_settings=calm.RelaxSettings(fmax=10, steps=2),
            potential=POTENTIAL,
        )
        c = p.create_campaign(name="study", cases=(case,), settings=settings)
        assert c.run().cases[0].stages[0].results[0].retained.level == "history"
        assert (
            c.run(retention="final").cases[0].stages[0].results[0].retained.level
            == "final"
        )
        folder = tmp_path / "external"
        ref = (
            c.run(retention="trajectory", trajectory_directory=folder)
            .cases[0]
            .stages[0]
            .results[0]
            .retained.trajectory
        )
        assert ref.location().parent == folder and ref.verify() == "match"
        assert c.reports()[-1].cases[0].stages[0].results[0].retained.trajectory == ref
        assert len(list(folder.iterdir())) == 1
    with pytest.raises(ValueError, match="outside"):
        calm.open_project(
            tmp_path / "study",
            potential=POTENTIAL,
            retention="trajectory",
            trajectory_directory=tmp_path / "study",
        )


def test_failed_and_conflicting_exports_leave_no_partial_file(
    tmp_path, built, monkeypatch
):
    path = tmp_path / "explicit.traj"
    with pytest.raises(ValueError, match="Provide trajectory"):
        calm.relax_interface(built, potential=POTENTIAL, retention="trajectory")
    with pytest.raises(ValueError, match="trajectory path"):
        calm.relax_interface(built, potential=POTENTIAL, trajectory=path)

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(BFGS, "run", interrupt)
    with pytest.raises(KeyboardInterrupt):
        calm.relax_interface(
            built, potential=POTENTIAL, retention="trajectory", trajectory=path
        )
    assert not list(tmp_path.iterdir())
    path.write_bytes(b"preserve")
    with pytest.raises(FileExistsError):
        calm.relax_interface(
            built, potential=POTENTIAL, retention="trajectory", trajectory=path
        )
    assert path.read_bytes() == b"preserve"


def test_invalid_evidence_cannot_be_saved(tmp_path, built):
    pytest.importorskip("sqlalchemy")
    energy = calm.evaluate_energy(built, potential=POTENTIAL)
    assert replace(energy, total_energy_eV=8.0).retained is None
    with calm.open_project(tmp_path, potential=POTENTIAL) as p:
        for bad in (
            replace(energy.retained, energy_eV=8.0),
            replace(energy.retained, forces_eV_per_A=((0.0, 0.0, 0.0),)),
        ):
            with pytest.raises(
                (ValueError, calm.exceptions.ProjectPersistenceError),
                match="[Rr]etained",
            ):
                p.save(replace(energy, _measurement=bad), name="wrong")
            assert not p.names()


def test_managed_ownership_and_project_directory(tmp_path, built):
    pytest.importorskip("sqlalchemy")
    path = tmp_path / "study"
    with calm.open_project(path, potential=POTENTIAL) as p:
        with p._record():
            with pytest.raises(ValueError, match="outside"):
                calm.relax_interface(
                    built,
                    potential=POTENTIAL,
                    retention="trajectory",
                    trajectory=path / "unsafe.traj",
                )
            r = calm.relax_interface(
                built,
                potential=POTENTIAL,
                retention="trajectory",
                trajectory=tmp_path / "owned.traj",
                steps=1,
            )
            p.save(r, name="managed")
        (event,) = p.history("managed", direction="upstream")
        ref = r.retained.trajectory
        assert ref.owner == event["attempt_id"]
        with pytest.raises(ValueError, match="owner"):
            replace(ref, owner="0" * 32).open()
        with pytest.raises(ValueError, match="frame count"):
            replace(ref, frames=99).open()
    with calm.open_project(path) as p:
        assert p.load("managed").retained.trajectory == ref


def test_failed_bulk_reconstruction_does_not_publish(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("simulated failure")

    monkeypatch.setattr(calm.Material, "_from_ase", fail)
    with pytest.raises(ValueError, match="simulated failure"):
        calm.optimize_bulk(
            calm.tutorial_structure("cu"),
            potential=POTENTIAL,
            relax_cell=False,
            retention="trajectory",
            trajectory=tmp_path / "bulk.traj",
        )
    assert not list(tmp_path.iterdir())


def test_changed_charge_and_evicting_calculator(built):
    from calm.operations.retention import final_values

    atoms = built.to_ase()
    calc = CountingEMT()
    atoms.calc = calc
    atoms.get_forces()
    before = calc.calls.copy()
    atoms.set_initial_charges(np.ones(len(atoms)))
    assert final_values(atoms, None).forces_eV_per_A is None
    assert calc.calls == before

    class Evicting(Partial):
        def calculate(
            self, atoms=None, properties=("energy",), system_changes=all_changes
        ):
            super().calculate(atoms, properties, system_changes)
            if "energy" in properties:
                self.results["stress"] = np.arange(6, dtype=float)

    r = calm.relax_interface(built, calculator=Evicting(), retention="history")
    assert r.retained.stress_eV_per_A3 == tuple(range(6))
    assert r.retained.history[-1].energy_eV == 1.0


def test_inconsistent_vectors_rejected_before_publication(built, tmp_path):
    pytest.importorskip("sqlalchemy")
    r = calm.relax_interface(built, potential=POTENTIAL, retention="history", steps=1)
    data = r.retained
    with calm.open_project(tmp_path, potential=POTENTIAL) as p:
        for bad in (
            replace(data, stress_eV_per_A3=(None, 0, 0, 0, 0, 0)),
            replace(data, forces_eV_per_A=((None, 0, 0),) * built.n_atoms),
            replace(
                data,
                history=(
                    *data.history[:-1],
                    replace(data.history[-1], max_force_eV_per_A=98.0),
                ),
            ),
        ):
            with pytest.raises(ValueError, match="retained"):
                p.save(replace(r, retained=bad), name="invalid")
        assert p.names() == ()


def test_counting_bulk_and_single_point(built, tmp_path):
    pytest.importorskip("sqlalchemy")
    source = calm.tutorial_structure("cu")
    reference = source.copy()
    reference.calc = CountingEMT()
    optimizer = BFGS(reference, logfile=None)
    optimizer.run(fmax=0.01, steps=3)
    reference.get_potential_energy()
    reference.get_forces()
    with calm.open_project(tmp_path / "study", potential=POTENTIAL) as project:
        for level in ("final", "history", "trajectory"):
            calc = CountingEMT()
            result = calm.optimize_bulk(
                source,
                calculator=calc,
                relax_cell=False,
                retention=level,
                trajectory=tmp_path / "cell.traj" if level == "trajectory" else None,
                fmax=0.01,
                steps=3,
            )
            project.save(result, name=level)
            assert calc.calls == reference.calc.calls
            stored = project.load(level)
            assert stored.retained == result.retained
            assert stored.terminal_stress_eV_per_A3 is None
            assert stored.retained.stress_eV_per_A3 is not None
        single = CountingEMT()
        measurement = calm.evaluate_energy(built, calculator=single)
        project.save(measurement, name="single")
        assert project.load("single").retained == measurement.retained
        assert single.calls == [("energy", True)]
