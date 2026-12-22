"""P03 causal evidence independent of scientific snapshots and user names."""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from ase.calculators.emt import EMT

pytest.importorskip("sqlalchemy")

import calm
from calm.exceptions import ProjectPersistenceError
from tests.unit.project import test_snapshot_codecs_m06b3c

cu_ni_interface = test_snapshot_codecs_m06b3c.cu_ni_interface


@pytest.fixture
def material():
    return calm.Material.from_ase(calm.tutorial_structure("cu"))


def surfaces(source, layers=2):
    return calm.generate_surfaces(source, miller=(1, 0, 0), layers=layers)


def test_standalone_explicit_and_automatic_agree(tmp_path, cu_ni_interface):
    standalone = calm.evaluate_energy(cu_ni_interface, calculator=EMT())
    assert not list(tmp_path.iterdir())
    with calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as project:
        manual = calm.evaluate_energy(cu_ni_interface, calculator=EMT())
        project.save(manual, name="manual")
        assert project.history() == ()
        with project.record():
            automatic = calm.evaluate_energy(cu_ni_interface, calculator=EMT())
            project.save(automatic, name="named")
            project.save(automatic, name="named")
            project.load("named")
            assert project.names() == ("manual", "named")
        # Exiting the explicit scope restores passive operation.
        calm.evaluate_energy(cu_ni_interface, calculator=EMT())
        assert len(project.history()) == 1
    with calm.open_project(tmp_path, read_only=True) as reader:
        [attempt] = reader.history("named", direction="upstream")
        assert attempt["operation"] == "evaluate_energy"
        assert attempt["status"] == "completed"
        assert attempt["calculator_evidence"]["calculator_uid"]
        assert attempt["software"]["ase"]
        assert attempt["settings"] == automatic.settings.to_dict()
        assert attempt["started_at"] <= attempt["ended_at"]
        assert reader.history(cu_ni_interface, direction="downstream") == (attempt,)
        assert reader.history("manual", direction="downstream") == ()
        for result in [manual, automatic, reader.load("named"), reader.load("manual")]:
            assert result.total_energy_eV == pytest.approx(
                standalone.total_energy_eV, abs=1e-12, rel=0
            )
            np.testing.assert_array_equal(
                result.interface.to_ase().positions,
                standalone.interface.to_ase().positions,
            )


@pytest.mark.parametrize(
    "policy,expected",
    [
        ("explicit", []),
        ("completed", ["completed"]),
        ("default", ["completed", "failed"]),
        ("comprehensive", ["completed", "failed"]),
    ],
)
def test_policy_and_exception_exit(tmp_path, material, policy, expected):
    with calm.open_project(tmp_path) as project:
        with pytest.raises(ValueError, match="layers"):
            with project._record(policy=policy):
                result = surfaces(material)
                project.save(result, name="surface")
                surfaces(material, layers=-1)
        surfaces(material)
        assert [a["status"] for a in project.history()] == expected
        assert project.load("surface").one().scientific_id == result.one().scientific_id
        with pytest.raises(ValueError, match="policy"):
            with project._record(policy="unknown"):
                pytest.fail("Invalid policy entered")
    with calm.open_project(tmp_path, read_only=True) as reader:
        with pytest.raises(ProjectPersistenceError, match="read-only"):
            with reader._record():
                pytest.fail("Read-only recording entered")


def test_contexts_do_not_leak(tmp_path, material):
    async def worker(other):
        surfaces(material)
        with other._record():
            surfaces(material)

    async def exercise(project, other):
        with project._record():
            with pytest.raises(RuntimeError, match="Nested"):
                with other._record():
                    pytest.fail("Nested context entered")
            await asyncio.create_task(worker(other))
            await asyncio.to_thread(surfaces, material)
            with ThreadPoolExecutor(max_workers=1) as pool:
                pool.submit(surfaces, material).result(timeout=10)
            surfaces(material)

    with (
        calm.open_project(tmp_path / "a") as project,
        calm.open_project(tmp_path / "b") as other,
    ):
        asyncio.run(exercise(project, other))
        assert len(project.history()) == len(other.history()) == 1


def test_repeated_calls_failure_and_immutable_names_preserve_sources(
    tmp_path, material
):
    with calm.open_project(tmp_path) as project:
        project.save(material, name="bulk")
        project.save(material, name="bulk")
        project.save(material, name="alias")
        original = project.load("bulk")
        with project._record():
            with pytest.raises(ValueError, match="layers"):
                surfaces(original, layers=-1)
            first = surfaces(original)
            project.save(first, name="out")
        next_material = calm.Material.from_ase(calm.tutorial_structure("ni"))
        with pytest.raises(ProjectPersistenceError, match="bound"):
            project.save(next_material, name="bulk")
        project.save(next_material, name="nickel")
        with project._record():
            surfaces(original)
        assert project.load("bulk").formula == "Cu"
        assert not hasattr(project, "revisions")

    with calm.open_project(tmp_path, read_only=True) as reader:
        assert reader.load("nickel").formula == "Ni"
        assert reader.load("out").one().material.formula == "Cu"
        a = dict(
            name="bulk",
            label="Material · bulk",
            content_id=reader.lineage("bulk").root_content_id,
        )
        attempts = reader.history("bulk", direction="downstream")
        failed, first, second = attempts
        assert len({row["attempt_id"] for row in attempts}) == 3
        assert failed["outputs"] == () and failed["failure"]["type"] == "ValueError"
        assert failed["requested"]["layers"] == -1
        assert first["outputs"] == second["outputs"]
        assert reader.history("out", direction="upstream") == (first, second)
        assert reader.history("nickel") == ()
        for row in attempts:
            assert row["sources"]["material"] == a
            assert row["inputs"] == (
                dict(role="material", ordinal=0, content_id=a["content_id"]),
            )


def test_observed_occurrence_and_independently_named_searches(tmp_path, material):
    a, b = surfaces(material).one(), surfaces(calm.tutorial_structure("ni")).one()
    with calm.open_project(tmp_path) as project:
        with project._record():
            for number, (left, right) in enumerate(((a, b), (b, a)), 1):
                search = calm.search_interfaces(
                    left,
                    right,
                    max_principal_strain=0.06,
                    max_atoms=100,
                    max_supercell_index=2,
                    max_candidates=1,
                    surface_symmetry_mode="identity_only",
                )
                project.save(search, name=f"search-{number}")
            selected = project._load_candidate("search-1", ordinal=0)
            interface = selected.build()
            project.save(interface, name="built")
            project.load("search-1")[0].build()
        assert len(project.history()) == 4
    with calm.open_project(tmp_path, read_only=True) as reader:
        build, full = reader.history("built", direction="upstream")
        assert build["sources"] == full["sources"]
        assert build["sources"]["candidate"]["name"] == "search-1"
        assert build["sources"]["candidate"]["ordinal"] == 0
        assert (
            build["inputs"][0]["content_id"] == reader.lineage(selected).root_content_id
        )
        for number in (1, 2):
            candidate = reader._load_candidate(f"search-{number}", ordinal=0)
            assert (
                candidate.occurrence_id
                == reader.load(f"search-{number}")[0].occurrence_id
            )
            [event] = reader.history(f"search-{number}", direction="upstream")
            assert reader.history(f"search-{number}", direction="downstream") == (
                (build, full) if number == 1 else ()
            )
            assert [row["role"] for row in event["inputs"]] == [
                "surface_a",
                "surface_b",
            ]
        assert reader.load("built").candidate.occurrence_id == selected.occurrence_id


def test_comprehensive_includes_nested_builds(tmp_path, cu_ni_interface):
    with calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as project:
        for policy in ("default", "comprehensive"):
            with project._record(policy=policy):
                calm.scan_strain_partition(
                    cu_ni_interface,
                    calculator=EMT(),
                    target_metric="potential_energy_density_eV_per_A2",
                    alphas=(0.0, 1.0),
                )
        first, *nested, last = project.history()
        assert first["operation"] == last["operation"] == "scan_strain_partition"
        assert [item["operation"] for item in nested] == [
            "InterfaceCandidate.build"
        ] * 2
        assert all(item["parent_attempt_id"] == last["attempt_id"] for item in nested)
        assert first["outputs"] == last["outputs"]


def test_failed_publication_rolls_back_and_preserves_scientific_error(
    tmp_path, material, monkeypatch
):
    with calm.open_project(tmp_path) as project:
        real_write = project._store._write_snapshot_row

        def fail_attempt(conn, tables, cid, node, payload):
            if node.kind == "operation_attempt":
                raise RuntimeError("injected publication failure")
            real_write(conn, tables, cid, node, payload)

        monkeypatch.setattr(project._store, "_write_snapshot_row", fail_attempt)
        with project._record():
            with pytest.raises(ProjectPersistenceError, match="injected"):
                surfaces(material)
            with pytest.raises(ValueError, match="layers") as caught:
                surfaces(material, -1)
            assert isinstance(caught.value.__cause__, ProjectPersistenceError)
    with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM snapshots").fetchone() == (0,)


def test_missing_attempt_edge_is_corruption(tmp_path, material):
    with calm.open_project(tmp_path) as project, project._record():
        surfaces(material)
    with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db, db:
        db.execute("DELETE FROM snapshot_edges WHERE role='input:material'")
    with calm.open_project(tmp_path, read_only=True) as reader:
        with pytest.raises(ProjectPersistenceError, match="fingerprint"):
            reader.history()
        with pytest.raises(ProjectPersistenceError, match="fingerprint"):
            reader.history(material, direction="downstream")


def test_comprehensive_storage_error_cannot_change_scan(
    tmp_path, cu_ni_interface, monkeypatch
):
    with calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as project:
        write = project._store._write_snapshot_row
        rejected = []

        def fail_once(conn, tables, cid, node, payload):
            if not rejected and node.kind == "operation_attempt":
                rejected.append(node.payload["operation"])
                raise ProjectPersistenceError("nested write failed")
            write(conn, tables, cid, node, payload)

        monkeypatch.setattr(project._store, "_write_snapshot_row", fail_once)
        with project._record(policy="comprehensive"):
            with pytest.raises(ProjectPersistenceError, match="nested write failed"):
                calm.scan_strain_partition(
                    cu_ni_interface,
                    calculator=EMT(),
                    target_metric="potential_energy_density_eV_per_A2",
                    alphas=(0.0, 1.0),
                )
        assert rejected == ["InterfaceCandidate.build"]
        assert project.history() == ()


def test_history_rejects_redirected_search_binding(tmp_path, material):
    surface = surfaces(material).one()
    with calm.open_project(tmp_path) as project:
        search = calm.search_interfaces(
            surface,
            surface,
            max_supercell_index=1,
            max_candidates=1,
            surface_symmetry_mode="identity_only",
        )
        project.save(search, name="search")
        project.save(surface, name="other")
    with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db, db:
        db.execute(
            "UPDATE names SET content_id=(SELECT content_id FROM names WHERE name='other') "
            "WHERE name='search'"
        )
    with calm.open_project(tmp_path, read_only=True) as reader:
        with pytest.raises(ProjectPersistenceError):
            reader.history("search")


def test_effective_seed_and_no_writer_held_during_calculation(
    tmp_path, cu_ni_interface
):
    class CheckedEMT(EMT):
        calm_spec = calm.Potential(
            "ase", "EMT", options={"asap_cutoff": False}
        ).to_spec()

        def calculate(self, *args, **kwargs):
            with closing(sqlite3.connect(tmp_path / "calm.sqlite", timeout=0)) as check:
                check.execute("BEGIN IMMEDIATE")
                check.rollback()
            return super().calculate(*args, **kwargs)

    with (
        calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as project,
        project._record(),
    ):
        calm.evaluate_energy(cu_ni_interface, calculator=CheckedEMT())
        registry = calm.search_registry(
            cu_ni_interface, calculator=EMT(), steps=3, seed=19
        )
        energy, search = project.history()
        assert energy["status"] == "completed"
        assert search["requested"]["seed"] == 19
        assert search["effective_seed"] == registry.effective_seed
        assert search["calculator"]


def test_content_ids_cannot_redirect_scientific_consumers(tmp_path, material):
    with calm.open_project(tmp_path) as project:
        project.save(material, name="original")
        identity = project.lineage("original").root_content_id
        with pytest.raises(KeyError):
            project.load(identity)
        other = calm.Material.from_ase(calm.tutorial_structure("ni"))
        project.save(other, name=identity)
        assert project.load(identity).scientific_id == other.scientific_id
        assert project.lineage(material).root_content_id == identity


def test_calculator_workflow_records_actual_outputs_and_roles(
    tmp_path, cu_ni_interface
):
    from tests.unit.interface.test_standalone_manual_references_m05c import (
        _manual_evidence,
    )

    convention = calm.EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    with (
        calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as project,
        project._record(),
    ):
        optimized = calm.optimize_bulk(
            calm.tutorial_structure("cu"),
            calculator=EMT(),
            relax_cell=False,
            fmax=0.2,
            steps=100,
        )
        relax = calm.relax_interface(
            cu_ni_interface, calculator=EMT(), fmax=0.5, steps=100
        )
        raw = calm.evaluate_energy(relax.interface, calculator=EMT())
        calculated = calm.evaluate_reference_energies(
            relax, convention=convention, calculator=EMT()
        )
        derived = calm.derive_interfacial_energy(raw, calculated, convention=convention)
        evidence = _manual_evidence(relax.interface, raw, convention)
        manual = calm.manual_reference_energies(
            raw,
            convention=convention,
            settings=calm.ReferenceEnergySettings(
                bulk_a_eV_per_formula_unit=-0.123,
                bulk_b_eV_per_formula_unit=0.234,
                n_formula_units_a=evidence.interface_formula_units[0],
                n_formula_units_b=evidence.interface_formula_units[1],
                reference_evidence=evidence,
            ),
        )
        project.save(derived, name="excess")
        project.save(manual, name="manual")
        assert project.lineage(derived).nodes
        assert project.load("manual").origin == manual.origin
    with calm.open_project(tmp_path, read_only=True) as project:
        bulk, relaxation, energy, references, excess, manual_event = project.history()
        assert bulk["converged"] == optimized.converged
        assert relaxation["converged"] == relax.converged
        assert references["sources"]["target"]["attempt_id"] == relaxation["attempt_id"]
        assert manual_event["sources"]["energy"]["attempt_id"] == energy["attempt_id"]
        assert excess["sources"]["references"]["attempt_id"] == references["attempt_id"]
        assert project.load("excess").value_J_per_m2 == derived.value_J_per_m2


@pytest.mark.parametrize("cap", [0, 1])
def test_partial_index_failure_records_no_search_result(tmp_path, material, monkeypatch, cap):
    from calm.exceptions import CanonicalGaussReductionInvariantError
    from calm.interface.matching import _surface_orbits

    a = surfaces(material).one()
    b = surfaces(calm.tutorial_structure("ni")).one()
    controls = dict(max_principal_strain=0.06, surface_symmetry_mode="identity_only")
    lower = calm.search_interfaces(a, b, max_supercell_index=1, **controls)
    assert lower.complete and len(lower) > 0

    # Only one of the three index-two HNFs of A fails. Index one remains
    # searchable and can fill the entire requested shortlist by itself.
    original = _surface_orbits.oriented_gauss_reduce_2d
    attempts = []

    def reduce_member(basis, **kwargs):
        if np.isclose(abs(np.linalg.det(basis)), 2 * a.area, rtol=1e-10, atol=0):
            attempts.append(basis.copy())
            if len(attempts) == 1:
                raise CanonicalGaussReductionInvariantError("failed verification")
        return original(basis, **kwargs)

    monkeypatch.setattr(_surface_orbits, "oriented_gauss_reduce_2d", reduce_member)
    with calm.open_project(tmp_path) as project, project._record():
        with pytest.raises(calm.IncompleteSearchError) as caught:
            calm.search_interfaces(a, b, max_supercell_index=2, max_candidates=cap, **controls)
    assert len(attempts) == 3
    assert caught.value.diagnostic["index_pair"] == (2, 2)
    assert caught.value.diagnostic["reduction_failed"] == (1, 0)
    with calm.open_project(tmp_path, read_only=True) as reader:
        [attempt] = reader.history()
        assert attempt["status"] == "failed" and attempt["outputs"] == ()
        assert attempt["failure"]["type"] == "IncompleteSearchError"
        assert reader.searches().count() == 0
        assert reader.candidates().count() == 0


def test_recording_failure_preserves_existing_calculator_cause(tmp_path, cu_ni_interface, monkeypatch):
    provider_error = RuntimeError("provider stopped")
    write_error = RuntimeError("database write failed")

    def calculation(*args, **kwargs):
        raise provider_error

    def write(*args, **kwargs):
        raise write_error

    with calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as project:
        with monkeypatch.context() as patch:
            patch.setattr(EMT, "get_potential_energy", calculation)
            patch.setattr(project._store, "_write_snapshot_row", write)
            with pytest.raises(calm.CalculationError) as caught:
                project.calculate(cu_ni_interface, reuse=False)
        error = caught.value
        assert error.__cause__ is provider_error
        assert isinstance(error.recording_error, calm.ProjectPersistenceError)
        assert error.recording_error.__cause__ is write_error
        assert any("Recording unconfirmed" in note for note in error.__notes__)
        assert project.history() == ()
    with calm.open_project(tmp_path, read_only=True) as reader:
        assert reader.history() == ()
