"""Reporting must preserve exact selections, calculator work and outcomes."""

from __future__ import annotations

import logging

from ase.calculators.emt import EMT
import pytest

import calm
from calm.operations import reporting


@pytest.fixture(scope="module")
def surfaces():
    a, b = (calm.generate_surfaces(calm.tutorial_structure(name), miller=(1, 0, 0), layers=4)
            for name in ("lif", "li2o"))
    return a.one(), b.one(termination_bottom="O", termination_shift=1)


def _search(surfaces, cap=500):
    return calm.search_interfaces(
        *surfaces, max_supercell_index=12, max_principal_strain=0.15, max_atoms=1000,
        max_candidates=cap, mismatch_weight=0.5,
    )


@pytest.mark.parametrize("cap, retained, front", [(500, 60, 2), (1, 1, 1), (0, 0, 0)])
def test_search_population_scope(surfaces, cap, retained, front, capsys, caplog):
    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")
    with calm.verbosity("summary"):
        result = _search(surfaces, cap)
    out, err = capsys.readouterr()
    assert not out and len(err.splitlines()) == 1
    assert "LiF (100) top LiF shift 0 / Li2O (100) bottom O shift 1" in err
    assert "index_limit=12 area_rejected=104 scheduled=40" in caplog.text
    assert result.complete and result.n_accepted_correspondences == 1392
    assert result.n_admitted == 60 and len(result) == retained and len(result.pareto) == front
    if retained:
        assert f"{retained} of 60 matches retained" in err
        assert f"{front} retained on front" in err
        assert ("retention capped by max_candidates=1" in err) is (cap == 1)
        assert "Incomplete search" not in err
    else:
        assert "Complete · 60 admitted, 0 retained (max_candidates=0)" in err
        assert "Increase max_candidates" in err
        assert "No matches" not in err


def test_no_matches_domain_failure_and_broken_label(surfaces, capsys, monkeypatch):
    with calm.verbosity("progress"):
        result = calm.search_interfaces(*surfaces, max_supercell_index=1, max_principal_strain=.08)
        assert result.complete and result.n_admitted == 0
        empty = capsys.readouterr().err
        assert "Complete · No matches" in empty
        assert "max_supercell_index=1, max_principal_strain=0.08, max_atoms=1000" in empty
        assert "Area bounds excluded every index pair" in empty
        with pytest.raises(calm.IncompleteSearchError) as caught:
            calm.search_interfaces(*surfaces, max_supercell_index=1, max_principal_strain=1000.0)
        assert caught.value.diagnostic and caught.value.__cause__ is not None
        err = capsys.readouterr().err
        assert err.count("Incomplete search") == 1 and "Complete" not in err and "Traceback" not in err
        assert "requested domain not fully enumerated" in err
        assert "max_supercell_index=1, max_principal_strain=1000, max_atoms=1000" in err

        def broken(*args):
            raise RuntimeError("broken formatting")

        monkeypatch.setattr(reporting.text, "pair", broken)
        same = calm.search_interfaces(*surfaces, max_supercell_index=1, max_principal_strain=.08)
        assert same.scientific_id == result.scientific_id



def test_incomplete_search_reports_known_integer_bound_but_not_exception_text(surfaces, capsys, monkeypatch):
    import importlib

    from calm.interface.matching._correspondence import CorrespondenceEnumerationLimitError

    def exhausted(*args, **kwargs):
        raise CorrespondenceEnumerationLimitError(required_entry_bound=81, entry_limit=80)

    monkeypatch.setattr(importlib.import_module("calm.interface.search"), "find_prototypes", exhausted)
    with calm.verbosity("summary"), pytest.raises(calm.IncompleteSearchError) as caught:
        calm.search_interfaces(*surfaces, max_supercell_index=4, max_principal_strain=0.12)
    err = capsys.readouterr().err
    assert "Incomplete search" in err and "No matches" not in err
    assert "integer enumeration requires bound 81, limit 80" in err
    assert "max_supercell_index=4, max_principal_strain=0.12" in err
    assert len(err.splitlines()) == 1
    assert caught.value.diagnostic["required_entry_bound"] == 81


def test_progress_counts_only_completed_pairs(surfaces, capsys, monkeypatch):
    from calm.interface.matching import _orchestrator as matching

    clock = [0.]
    monkeypatch.setattr(reporting, "monotonic", lambda: clock[0])
    traverse = matching._traverse_scheduled_index_pair

    def slow(*args, **kwargs):
        traverse(*args, **kwargs)
        clock[0] += 15

    monkeypatch.setattr(matching, "_traverse_scheduled_index_pair", slow)
    with calm.verbosity("progress"):
        result = _search(surfaces)
    lines = capsys.readouterr().err.splitlines()
    updates = [line for line in lines if "index pairs finished" in line]
    assert len(updates) == 20 and "Matching 2/40 " in updates[0] and "40/40" in updates[-1]
    assert result.n_admitted == 60 and "Complete" in lines[-1]


def test_only_progress_wraps_the_matching_schedule(surfaces, caplog, monkeypatch):
    schedule = reporting.matching_pairs
    wrapped = []

    def record(pairs, limit):
        result = schedule(pairs, limit)
        wrapped.append(result is not pairs)
        return result

    monkeypatch.setattr(reporting, "matching_pairs", record)
    for mode in ("quiet", "summary", "progress", "debug"):
        if mode == "debug":
            caplog.set_level(logging.DEBUG, logger="calm.diagnostics")
        with calm.verbosity("quiet" if mode == "debug" else mode):
            calm.search_interfaces(*surfaces, max_supercell_index=3, max_principal_strain=.15)
    assert wrapped == [False, False, True, False]


@pytest.mark.parametrize("all_failed", [True, False])
def test_strain_failure_stage_and_valid_count(potential_candidate, monkeypatch, capsys, caplog, all_failed):
    candidate, potential = potential_candidate
    built = candidate.build(gap=2.4)
    real = EMT.get_potential_energy

    def trial(self, atoms, *args, **kwargs):
        alpha = atoms.info["calm:interface_construction"]["settings"]["alpha"]
        if all_failed or alpha == .5:
            raise RuntimeError("private model detail")
        return real(self, atoms, *args, **kwargs)

    monkeypatch.setattr(EMT, "get_potential_energy", trial)
    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")
    with calm.verbosity("progress"):
        scan = calm.scan_strain_partition(
            built, potential=potential, target_metric="potential_energy_density_eV_per_A2",
            alphas=(0., .5, 1.),
        )
    err = capsys.readouterr().err
    assert scan.status == "partial" and "private model detail" in scan.points[1].failure
    assert "private model detail" not in err + caplog.text
    assert len(err.splitlines()) == 3 and "Build" not in err
    assert caplog.text.count("stage=energy") == 1 and ".trial:" in caplog.text
    with pytest.raises(calm.UnsupportedOperationError, match=f"{0 if all_failed else 2} of 3"):
        scan.require_best_interface()
    if all_failed:
        assert scan.best_point is None and "0/3 valid" in err and "no best point" in err
        assert "3 energy failures" in err
    else:
        assert "2/3 valid" in err and "points[1] alpha=0.5" in err and "best sampled alpha" in err


def test_scan_distinguishes_reference_failure_from_raw_energy(potential_candidate, monkeypatch, capsys, caplog):
    from calm.interface.energy import standalone

    candidate, potential = potential_candidate
    built = candidate.build(gap=2.4)
    convention = calm.EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    raw = calm.evaluate_energy(built, potential=potential)
    evaluate = standalone.evaluate_reference_energies

    def references(interface, **kwargs):
        if interface.settings.alpha == .5:
            raise calm.CalculationError("midpoint reference failure")
        return evaluate(interface, **kwargs)

    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")
    with monkeypatch.context() as patch, calm.verbosity("progress"):
        patch.setattr(standalone, "evaluate_reference_energies", references)
        scan = calm.scan_strain_partition(
            built, potential=potential, convention=convention, target_metric="gamma_eV_per_A2",
            alphas=(0., .5, 1.),
        )
    midpoint = scan.points[1]
    assert scan.status == "partial" and midpoint.total_energy_eV == raw.total_energy_eV
    assert midpoint.references is midpoint.interfacial_energy is None
    assert "midpoint reference failure" in midpoint.failure
    assert all(scan.points[i].interfacial_energy is not None for i in (0, 2))
    err = capsys.readouterr().err
    assert len(err.splitlines()) == 3 and "2/3 valid" in err
    assert "1 reference failure" in err and "points[1] alpha=0.5" in err
    assert caplog.text.count("stage=references") == caplog.text.count("stage=returned") == 1

    with calm.verbosity("summary"):
        refs = calm.evaluate_reference_energies(built, potential=potential, convention=convention)
        result = calm.derive_interfacial_energy(raw, refs, convention=convention)
    lines = capsys.readouterr().err.splitlines()
    assert len(lines) == 2 and "2 references" in lines[0]
    assert f"{result.value_J_per_m2:.6g} J/m² · 2 contacts" in lines[1]


@pytest.mark.parametrize("failed_call", [1, 2])
def test_registry_initial_and_proposal_failures(potential_candidate, monkeypatch, capsys, failed_call):
    candidate, potential = potential_candidate
    built = candidate.build(gap=2.4)
    real = EMT.get_potential_energy
    calls = 0

    def trial(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == failed_call:
            raise RuntimeError("controlled failure")
        return real(*args, **kwargs)

    monkeypatch.setattr(EMT, "get_potential_energy", trial)
    with calm.verbosity("summary"):
        registry = calm.search_registry(built, potential=potential, steps=4, seed=7)
    err = capsys.readouterr().err
    assert len(err.splitlines()) == 1
    if failed_call == 1:
        assert registry.status == "failed" and calls == 1
        assert "No proposals attempted" in err and "best sampled" not in err
    else:
        assert registry.status == "partial" and calls == 5
        assert "proposal 1" in err and "1 failed" in err and "best sampled fractional shift" in err
        assert f"{3 - registry.n_accepted} rejected" in err


def test_modes_preserve_science_and_calculator_work(potential_candidate, monkeypatch, capsys, caplog):
    candidate, potential = potential_candidate
    calls = []
    original = EMT.calculate

    def counted(self, atoms=None, properties=None, *args, **kwargs):
        calls.append(tuple(properties))
        return original(self, atoms, properties, *args, **kwargs)

    monkeypatch.setattr(EMT, "calculate", counted)
    controls = []
    for mode in ("quiet", "summary", "progress", "debug"):
        if mode == "debug":
            caplog.set_level(logging.DEBUG, logger="calm.diagnostics")
        calls.clear()
        with calm.verbosity("quiet" if mode == "debug" else mode):
            result = calm.search_interfaces(candidate.surface_a, candidate.surface_b,
                                            max_supercell_index=2, max_candidates=5)
            selected = result[-1]
            interface = selected.build(gap=2.4, alpha=.4)
            registry = calm.search_registry(interface, potential=potential, steps=5, seed=123)
            assert registry.require_best_interface() is registry.best_interface
            relaxed = calm.relax_interface(registry.best_interface, potential=potential,
                                           fmax=1e-8, steps=1, relax_cell=False)
        controls.append((
            [item.occurrence_id for item in result], result.audit, result.scientific_id,
            interface.candidate.occurrence_id, interface.scientific_id, registry.effective_seed,
            registry.score_trace, [item.to_dict() for item in registry.proposal_trace],
            relaxed.terminal_interface.scientific_id, relaxed.retained.to_dict(), list(calls),
        ))
        assert calls and interface.candidate.occurrence_id == selected.occurrence_id
        err = capsys.readouterr().err
        if mode in ("summary", "progress"):
            assert f"Rank {selected.rank}" in err
            assert "Not converged · step limit reached (1/1 steps)" in err
            assert "terminal optimizer residual" in err and "target 1e-08 eV/Å" in err
            assert "Inspect terminal_interface" in err
        else:
            assert not err
    assert all(value == controls[0] for value in controls)


def test_progress_preserves_near_boundary_values(potential_candidate, capsys):
    from types import SimpleNamespace

    candidate, potential = potential_candidate
    with calm.verbosity("summary"):
        item = candidate.build(gap=2.0, periodic_gap=2.000001)
        scan = calm.scan_strain_partition(
            item, potential=potential, alphas=(.9999999,),
            target_metric="potential_energy_density_eV_per_A2",
        )
    assert scan.best_point.alpha == .9999999
    err = capsys.readouterr().err
    assert "initial A/B gap 2.0 Å · periodic B/A gap 2.000001 Å" in err and "alpha=0.9999999" in err
    registry = SimpleNamespace(status="completed", proposal_trace=(), n_accepted=0,
                               best_translation=(0.99999999, 0.))
    assert "fractional shift (0.99999999, 0.0)" in reporting.text._registry(registry)

    relaxation = SimpleNamespace(optimizer_residual_eV_per_A=.0500001, n_steps=5,
                                 settings=calm.RelaxSettings(fmax=.05), converged=False,
                                 termination_reason="maximum_steps_reached")
    report = SimpleNamespace(operation="relax_interface")
    assert "0.0500001 eV/Å (target 0.05 eV/Å)" in reporting.text.outcome(report, relaxation)

    bulk = SimpleNamespace(max_optimizer_residual=0.051, n_steps=3,
                           settings=calm.RelaxSettings(fmax=0.05, steps=5), converged=False,
                           termination_reason="optimizer_stopped_without_convergence")
    report = SimpleNamespace(operation="optimize_bulk")
    outcome = reporting.text.outcome(report, bulk)
    assert "optimizer stopped without meeting the target (3/5 steps)" in outcome
    assert "terminal optimizer residual 0.051 eV/Å (target 0.05 eV/Å)" in outcome
    assert "Inspect terminal_atoms" in outcome and "step limit reached" not in outcome


def test_optional_optimizer_hook_cannot_abort_relaxation(potential_candidate, monkeypatch):
    from ase.optimize import BFGS

    candidate, potential = potential_candidate
    item = candidate.build(gap=2.4)
    original = BFGS.attach
    calls = []

    def attach(self, callback, *args, **kwargs):
        if callback.__name__ == "optimizer_step":
            calls.append(True)
            raise RuntimeError("unsupported observer")
        return original(self, callback, *args, **kwargs)

    monkeypatch.setattr(BFGS, "attach", attach)
    settings = calm.RelaxSettings(fmax=0.5, steps=100, relax_cell=False)
    expected = calm.relax_interface(item, potential=potential, settings=settings)
    with calm.verbosity("progress"):
        result = calm.relax_interface(item, potential=potential, settings=settings)
    assert calls == [True]
    assert result.terminal_interface.scientific_id == expected.terminal_interface.scientific_id
    assert result.n_steps == expected.n_steps and result.retained == expected.retained


def test_failed_surface_reduction_cannot_report_a_completed_search(surfaces, monkeypatch, capsys):
    from calm.exceptions import CanonicalGaussReductionInvariantError
    from calm.interface.matching import _surface_orbits

    def fail(*args, **kwargs):
        raise CanonicalGaussReductionInvariantError("failed verification")

    monkeypatch.setattr(_surface_orbits, "canonical_gauss_reduce_2d", fail)
    a, b = surfaces
    settings = calm.SearchSettings(max_supercell_index=1, max_candidates=0)
    with calm.verbosity("summary"), pytest.raises(calm.IncompleteSearchError) as caught:
        calm.search_interfaces(a, a, settings=settings)
    assert caught.value.settings == settings
    assert caught.value.diagnostic["index_pair"] == (1, 1)
    assert caught.value.diagnostic["reduction_failed"] == (1, 1)
    err = capsys.readouterr().err
    assert "Incomplete search" in err and "reduction" in err
    assert "Complete" not in err and "No matches" not in err

    # The omitted members cannot affect an area- or atom-excluded pair.
    for right, limits in [(b, {"max_principal_strain": 0.01}), (a, {"max_atoms": 1})]:
        result = calm.search_interfaces(a, right, max_supercell_index=1, **limits)
        assert result.complete and result.n_admitted == 0


def test_condition_screen_is_a_completed_exclusion(surfaces):
    a, _ = surfaces
    result = calm.search_interfaces(a, a, max_supercell_index=1, cond_max=0.5)
    assert result.complete and result.n_admitted == 0
    assert result.audit["surface_A"][0]["condition_rejected"] == 1


def test_partial_reduction_failure_requires_a_possible_partner(surfaces, monkeypatch):
    from calm.exceptions import CanonicalGaussReductionInvariantError
    from calm.interface.matching import _surface_orbits

    a, b = surfaces
    reduce = _surface_orbits.oriented_gauss_reduce_2d

    def fail_on_a(basis, **kwargs):
        # The two index-one square cells have different edge lengths.
        if basis[0, 0] < 3.0:
            raise CanonicalGaussReductionInvariantError("failed verification")
        return reduce(basis, **kwargs)

    monkeypatch.setattr(_surface_orbits, "oriented_gauss_reduce_2d", fail_on_a)
    bounds = dict(max_supercell_index=1, max_principal_strain=0.15)
    with pytest.raises(calm.IncompleteSearchError) as caught:
        calm.search_interfaces(a, b, **bounds)
    assert caught.value.diagnostic["reduction_failed"] == (1, 0)
    assert caught.value.__cause__ is not None

    excluded = calm.search_interfaces(a, b, cond_max=0.5, **bounds)
    assert excluded.complete and excluded.n_admitted == 0
    assert excluded.audit["surface_B"][0]["condition_rejected"] == 1


@pytest.mark.parametrize("width", [0, 32, 42, 100])
def test_terminal_outcomes_and_diagnostic_records(surfaces, monkeypatch, caplog, capsys, width):
    import io
    import os
    from contextlib import redirect_stderr

    class Terminal(io.StringIO):
        def isatty(self):
            return bool(width)

        def fileno(self):
            return 2

    monkeypatch.setattr(reporting.os, "get_terminal_size", lambda fd: os.terminal_size((width, 30)))
    stream = Terminal()
    caplog.set_level(logging.DEBUG, logger="calm.diagnostics")

    def read():
        output = stream.getvalue()
        stream.seek(0)
        stream.truncate()
        assert "\x1b" not in output and "\r" not in output and "\n\n" not in output
        lines = output.splitlines()
        assert all(line and (not width or len(line) <= width) for line in lines)
        assert all(line.strip() not in {"s", "Å", "Å²", "·"} for line in lines)
        return " ".join(line.strip() for line in lines)

    with redirect_stderr(stream):
        _search(surfaces, cap=1)
        assert not read()
        with calm.verbosity("summary"):
            retained = _search(surfaces, cap=1)
            message = read()
            assert ("1/60 retained" if width else "1 of 60 matches retained") in message
            assert "max_candidates=1" in message
            assert "1 retained on front" in message and "Incomplete" not in message
            retained.best.build(alpha=0.5, gap=1.5, periodic_gap=2.0)
            build = read()
            assert "A/B gap 1.5 Å" in build and "B/A gap 2.0 Å" in build
            with calm.verbosity("progress"):
                calm.search_interfaces(*surfaces, max_supercell_index=1, max_principal_strain=0.08)
                empty = read()
                assert "index ≤ 1" in empty and "No matches" in empty and "Review" in empty
            with pytest.raises(calm.IncompleteSearchError):
                calm.search_interfaces(*surfaces, max_supercell_index=1, max_principal_strain=1000.0)
            incomplete = read()
            assert "Incomplete search" in incomplete and "No matches" not in incomplete
            with pytest.raises(TypeError):
                calm.search_interfaces(None, None)
            assert "Invalid input" in read()

            with pytest.raises(ValueError):
                _search(surfaces, cap=-1)
            assert "Invalid input" in read()

            def broken(*args, **kwargs):
                raise ValueError("private\nmessage")

            monkeypatch.setattr("calm.interface.search.find_prototypes", broken)
            with pytest.raises(ValueError, match="private"):
                _search(surfaces)
            failed = read()
            assert "Failed" in failed and "ValueError" in failed and "private" not in failed
            assert "Invalid input" not in failed
    assert capsys.readouterr() == ("", "")
    records = [rec.getMessage() for rec in caplog.records if rec.name == "calm.diagnostics"]
    assert sum("stage=stopped" in line for line in records) == 4
    assert all("\n" not in line and "\x1b" not in line for line in records)


def test_build_defect_is_never_a_partial_scan(potential_candidate, monkeypatch):
    candidate, potential = potential_candidate
    interface = candidate.build()

    def defect(*args, **kwargs):
        raise AssertionError("construction invariant")

    monkeypatch.setattr(calm.InterfaceCandidate, "build", defect)
    with pytest.raises(AssertionError, match="construction invariant"):
        calm.scan_strain_partition(
            interface, potential=potential, alphas=(0., 1.),
            target_metric="potential_energy_density_eV_per_A2",
        )


@pytest.mark.parametrize("error", [
    MemoryError("resources"), AssertionError("defect"), calm.ProjectPersistenceError("write failed"),
])
def test_fatal_errors_are_never_classified_as_bad_measurements(potential_candidate, monkeypatch, error):
    candidate, potential = potential_candidate
    interface = candidate.build()

    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(EMT, "get_potential_energy", fail)
    for operation, settings in (
        (calm.evaluate_energy, {}),
        (calm.search_registry, dict(steps=1, seed=5)),
        (calm.scan_strain_partition, dict(alphas=(0., 1.), target_metric="potential_energy_density_eV_per_A2")),
    ):
        with pytest.raises(type(error)) as caught:
            operation(interface, potential=potential, **settings)
        assert caught.value is error


def test_unexpected_reference_failure_stops_the_scan(potential_candidate, monkeypatch):
    from calm.interface.energy import standalone

    candidate, potential = potential_candidate

    def invalid_evidence(*args, **kwargs):
        raise RuntimeError("reference invariant")

    monkeypatch.setattr(standalone, "evaluate_reference_energies", invalid_evidence)
    with pytest.raises(RuntimeError, match="reference invariant"):
        calm.scan_strain_partition(
            candidate.build(), potential=potential, alphas=(0., 1.), target_metric="gamma_eV_per_A2",
            convention=calm.EnergyConvention("interface_excess_strained_bulk", n_interfaces=2),
        )
