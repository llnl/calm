"""Small deterministic standalone registry-search qualification (M05A2)."""

from __future__ import annotations

import json
import hashlib
import csv
import warnings

import numpy as np
import pytest
from ase.calculators.calculator import Calculator, all_changes

from calm.bulk.material import Material
from calm.bulk.optimization import optimize_bulk
from calm.interface.search import search_interfaces
from calm.interface.settings import BuildSettings, RegistrySettings, SearchSettings
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


class _RegistryTestCalculator(Calculator):
    implemented_properties = ["energy", "forces"]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.calm_spec = {
            "schema_version": 1,
            "family": "test",
            "model": "registry-periodic",
            "version": "1",
            "source": "M05A2",
            "device": None,
            "dtype": None,
            "options": {},
        }

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        positions = self.atoms.positions
        center = positions[:, :2].mean(axis=0)
        # Smooth deterministic energy whose first fractional-coordinate component
        # has a periodic minimum at 0.5 in the small cubic test cell.
        cell_a = self.atoms.cell.array[0, 0]
        fractional = center[0] / cell_a
        self.results["energy"] = 1.0 + float(np.cos(2.0 * np.pi * fractional)) ** 2
        self.results["forces"] = np.zeros((len(self.atoms), 3))


class _PostCacheFailure(_RegistryTestCalculator):
    """Cache an objective then fail once; later same geometry must be recalculated."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.failed = False
        self.calls = 0

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.calls += 1
        if not self.failed:
            self.failed = True
            raise RuntimeError("fail after populating calculator cache")


class _SecondCallPostCacheFailure(_RegistryTestCalculator):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.calls = 0

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.calls += 1
        if self.calls == 2:
            raise RuntimeError("proposal fails after cache population")


@pytest.fixture(scope="module")
def candidate():
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="Set OLD_ERROR_HANDLING to false and catch the errors directly\\.",
            category=DeprecationWarning,
        )
        materials = []
        for key in ("cu", "ni"):
            source = Material.from_ase(tutorial_structure(key))
            optimized = optimize_bulk(
                source,
                calculator=_RegistryTestCalculator(),
                relax_cell=False,
                steps=4,
            )
            assert optimized.converged and optimized.material is not None
            materials.append(optimized.material)
        surfaces = [
            generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
            for material in materials
        ]
        result = search_interfaces(
            *surfaces,
            settings=SearchSettings(
                max_principal_strain=0.05,
                max_atoms=100,
                max_supercell_index=2,
                max_candidates=1,
                surface_symmetry_mode="identity_only",
            ),
        )
    assert result.best is not None
    return result.best


def _input(candidate):
    return candidate.build(
        settings=BuildSettings(
            alpha=0.4,
            gap=2.6,
            periodic_gap=11.0,
            translation=(0.2, 0.3),
        )
    )


@pytest.mark.parametrize("seed", [None, 41])
def test_registry_sampling_ignores_surface_vacuum_but_preserves_provenance(candidate, seed):
    import calm

    def refine(source):
        return calm.search_registry(
            source, calculator=_RegistryTestCalculator(), steps=10, seed=seed
        )

    original = _input(candidate)
    baseline = refine(original)
    assert baseline.status == "completed"
    for padding in ((0.0, 0.0), (8.0, 15.0), (11.0, 3.5)):
        surfaces = [
            generate_surfaces(s.material, miller=s.miller, layers=s.layers, vacuum=v).one()
            for s, v in zip((original.surface_a, original.surface_b), padding, strict=True)
        ]
        match = search_interfaces(
            *surfaces, max_principal_strain=0.05, max_atoms=100, max_supercell_index=2,
            max_candidates=1, surface_symmetry_mode="identity_only",
        ).best
        alternate = refine(_input(match))
        assert alternate.source_interface.scientific_id != original.scientific_id
        assert alternate.operation_id != baseline.operation_id
        assert alternate.seed_base_policy == "calm.registry.scientific_operation.v2"
        assert alternate.declaration_id == baseline.declaration_id
        assert alternate.effective_seed == baseline.effective_seed
        assert alternate.best_translation == baseline.best_translation
        assert [(p.raw_proposed_translation, p.evaluated_translation, p.accepted) for p in alternate.trace] == [
            (p.raw_proposed_translation, p.evaluated_translation, p.accepted) for p in baseline.trace
        ]
        np.testing.assert_allclose(
            [s.objective_value for s in alternate.samples],
            [s.objective_value for s in baseline.samples], atol=1e-12, rtol=0,
        )
        np.testing.assert_allclose(
            alternate.best_interface.to_ase().positions,
            baseline.best_interface.to_ase().positions, atol=1e-12, rtol=0,
        )


@pytest.mark.parametrize("padding", [0.0, 1e-6])
def test_cu_ni_111_matching_and_registry_ignore_slab_padding(candidate, padding):
    import calm

    def run(padding):
        surfaces = [
            generate_surfaces(s.material, miller=(1, 1, 1), layers=2, vacuum=padding).one()
            for s in (candidate.surface_a, candidate.surface_b)
        ]
        search = search_interfaces(
            *surfaces, max_principal_strain=0.07, max_atoms=200,
            max_supercell_index=3, max_candidates=6,
        )
        selected = search.candidates[1].build(alpha=0.4, gap=2.4, translation=(0.2, 0.35))
        return search, calm.search_registry(selected, calculator=_RegistryTestCalculator(), steps=5)

    bare, first = run(padding)
    padded, second = run(10.0)
    for a, b in zip(bare.candidates, padded.candidates, strict=True):
        np.testing.assert_array_equal(a.supercell_a, b.supercell_a)
        np.testing.assert_array_equal(a.supercell_b, b.supercell_b)
    assert first.status == second.status == "completed"
    assert first.effective_seed == second.effective_seed
    assert first.best_translation == second.best_translation
    assert [(p.evaluated_translation, p.accepted) for p in first.trace] == [
        (p.evaluated_translation, p.accepted) for p in second.trace
    ]
    source = first.source_interface.to_ase()
    reference = second.source_interface.to_ase()
    np.testing.assert_allclose(source.cell.array, reference.cell.array, atol=1e-11, rtol=0)
    np.testing.assert_array_equal(source.numbers, reference.numbers)
    np.testing.assert_allclose(source.positions[:, 2], reference.positions[:, 2], atol=1e-11, rtol=0)
    np.testing.assert_allclose(
        [s.objective_value for s in first.samples],
        [s.objective_value for s in second.samples], atol=1e-12, rtol=0,
    )


def test_registry_sampling_keeps_physical_build_controls(candidate):
    from calm.interface.refinement.registry_search import _registry_seed_base

    controls = dict(alpha=0.4, gap=2.6, periodic_gap=2.6, translation=(0.2, 0.3))
    def declaration(**changes):
        built = candidate.build(**{**controls, **changes})
        return _registry_seed_base(built, RegistrySettings(steps=3), "calc:test")

    assert len({
        declaration(), declaration(alpha=0.6), declaration(gap=2.9),
        declaration(periodic_gap=2.9), declaration(translation=(0.2, 0.4)),
    }) == 5


def test_standalone_registry_seeded_trace_geometry_and_objective(candidate):
    from calm.interface.refinement.registry_search import search_registry

    interface = _input(candidate)
    source_id = interface.scientific_id
    source_atoms = interface.to_ase()
    source_positions = source_atoms.positions.copy()
    source_cell = source_atoms.cell.array.copy()
    settings = RegistrySettings(steps=10, translation_step=0.04, seed=41)
    first = search_registry(interface, calculator=_RegistryTestCalculator(), settings=settings)
    second = search_registry(interface, calculator=_RegistryTestCalculator(), settings=settings)

    assert first.status == "completed"
    assert first.requested_seed == 41
    assert first.effective_seed == second.effective_seed
    assert [
        (item.evaluated_translation, item.evaluated_score, item.evaluation_status)
        for item in first.trace
    ] == [
        (item.evaluated_translation, item.evaluated_score, item.evaluation_status)
        for item in second.trace
    ]
    assert [
        (item.raw_proposed_translation, item.accepted, item.proposed_score)
        for item in first.proposal_trace
    ] == [
        (item.raw_proposed_translation, item.accepted, item.proposed_score)
        for item in second.proposal_trace
    ]
    assert first.trace == first.proposal_trace
    assert first.best_translation == second.best_translation
    assert first.best_point is not None
    assert [sample.translation for sample in first.samples] == [
        sample.translation for sample in second.samples
    ]
    np.testing.assert_allclose(
        [sample.objective_value for sample in first.samples],
        [sample.objective_value for sample in second.samples],
        atol=0.0,
        rtol=0.0,
    )
    assert len(first.samples) == 11
    assert first.objective == "unrelaxed_total_energy_density_eV_per_A2"
    assert first.objective_units == "eV/angstrom^2"
    assert first.best_point.objective_value == min(
        sample.objective_value for sample in first.samples
    )
    assert first.samples[0].translation == interface.translation
    for sample, proposal in zip(first.samples[1:], first.proposal_trace, strict=True):
        assert sample.translation == proposal.evaluated_translation
        assert sample.objective_value == proposal.evaluated_score
        assert proposal.proposal.proposed_translation == proposal.raw_proposed_translation
        assert proposal.sample is sample
        assert proposal.evaluation_status == sample.status
    chain = interface.translation
    for proposal in first.proposal_trace:
        assert proposal.current_translation == proposal.state_translation
        if proposal.accepted:
            chain = proposal.evaluated_translation
        else:
            assert proposal.current_translation == chain
    assert first.best_translation == first.best_point.translation
    assert first.best_translation == first.best_point.translation
    assert first.operation_id.startswith("science:operation:v1:")
    assert len(first.operation_id.rsplit(":", 1)[1]) == 64
    for sample in first.samples:
        assert sample.status == "completed"
        assert sample.objective_value == pytest.approx(sample.total_energy_eV / sample.area_A2)
        assert sample.interface.settings.alpha == interface.alpha
        assert sample.interface.settings.gap == interface.gap
        assert sample.interface.settings.periodic_gap == interface.periodic_gap
        assert sample.interface.periodic_gap == interface.periodic_gap
        assert sample.interface.settings.translation == sample.translation
        atoms = sample.interface.to_ase()
        normal = np.cross(atoms.cell.array[0], atoms.cell.array[1])
        normal /= np.linalg.norm(normal)
        za = atoms.positions[sample.interface.side_a_indices] @ normal
        zb = atoms.positions[sample.interface.side_b_indices] @ normal
        measured_periodic_gap = abs(float(atoms.cell.array[2] @ normal)) - (
            float(zb.max()) - float(za.min())
        )
        assert measured_periodic_gap == pytest.approx(interface.periodic_gap, abs=1e-10)
        np.testing.assert_array_equal(atoms.numbers, source_atoms.numbers)
        np.testing.assert_allclose(atoms.cell.array[:2], source_cell[:2], atol=1e-12, rtol=0)
        assert sample.interface.side_a_indices.tolist() == interface.side_a_indices.tolist()
        assert sample.interface.side_b_indices.tolist() == interface.side_b_indices.tolist()
    np.testing.assert_allclose(
        first.best_point.interface.to_ase().positions,
        next(
            sample.interface.to_ase().positions
            for sample in first.samples
            if sample.objective_value == min(
                item.objective_value for item in first.samples
            )
        ),
        atol=0.0,
        rtol=0.0,
    )
    np.testing.assert_array_equal(interface.to_ase().positions, source_positions)
    np.testing.assert_array_equal(interface.to_ase().cell.array, source_cell)
    assert interface.scientific_id == source_id
    assert first.source_interface is interface


def test_registry_torus_equivalence_and_seed_derivation(candidate):
    from calm.interface.refinement.registry_search import (
        _registry_seed_base,
        search_registry,
    )
    from calm.interface.refinement.contract import stable_registry_seed

    source = candidate.build(
        alpha=0.4, gap=2.6, periodic_gap=2.6, translation=(0.2, 0.3)
    )
    first = search_registry(
        source,
        calculator=_RegistryTestCalculator(),
        steps=2,
        seed=7,
    )
    shifted = search_registry(
        candidate.build(
            alpha=0.4, gap=2.6, periodic_gap=2.6, translation=(1.2, -0.7)
        ),
        calculator=_RegistryTestCalculator(),
        steps=2,
        seed=7,
    )
    # Candidate builds canonicalize periodic translations; all fixed scientific
    # inputs therefore produce the same storage-independent operation seed.
    assert first.source_interface.translation == shifted.source_interface.translation
    assert first.effective_seed == shifted.effective_seed
    assert [item.evaluated_translation for item in first.trace] == [
        item.evaluated_translation for item in shifted.trace
    ]
    no_seed = RegistrySettings(steps=2, translation_step=0.08, seed=None)
    seeded = RegistrySettings(steps=2, translation_step=0.08, seed=7)
    declaration_no_seed = _registry_seed_base(
        first.source_interface, no_seed, "calc:test"
    )
    declaration_seeded = _registry_seed_base(
        first.source_interface, seeded, "calc:test"
    )
    assert declaration_no_seed == declaration_seeded
    assert first.declaration_id == _registry_seed_base(
        source, RegistrySettings(steps=2, translation_step=0.08, seed=7),
        first.calculator["calculator_uid"],
    ).removesuffix(":registry")
    assert first.effective_seed == stable_registry_seed(
        _registry_seed_base(source, seeded, first.calculator["calculator_uid"]), 7
    )
    assert first.operation_id.startswith("science:operation:v1:")


def test_q04_common_effective_seed_matches_managed_kernel(candidate):
    """Compare old/target kernel sampling when both receive the same seed."""
    from calm.interface.refinement.registry import monte_carlo_registry_search
    from calm.interface.refinement.registry_search import search_registry

    interface = _input(candidate)
    standalone = search_registry(
        interface,
        calculator=_RegistryTestCalculator(),
        steps=5,
        seed=17,
    )
    legacy = monte_carlo_registry_search(
        lambda translation: _independent_raw_registry_energy_density(
            standalone.source_interface,
            translation,
        ),
        n_steps=5,
        step_scale=standalone.settings.operational_translation_step,
        temperature=0.03,
        seed=standalone.effective_seed,
        x0=interface.translation,
        keep_trace=True,
        score_units="eV_per_A2",
    )
    # The same finite kernel and common effective seed reproduce PCG draws and
    # accept/reject structure. Rounded realized scores can change a decision only
    # at a score tie/rounding boundary; fixture values avoid such a boundary.
    assert [
        item.raw_proposed_translation for item in standalone.proposal_trace
    ] == [item.proposed_translation for item in legacy.proposal_trace]
    assert [item.accepted for item in standalone.proposal_trace] == [
        item.accepted for item in legacy.proposal_trace
    ]
    np.testing.assert_allclose(
        [item.evaluated_score for item in standalone.proposal_trace],
        [item.proposed_score for item in legacy.proposal_trace],
        atol=3e-9,
        rtol=0,
    )

    # Independent reproduction of the old helper vector from roadmap Q04.
    base = "science:operation:v1:" + "0" * 64 + ":registry"
    expected = (529180788, 948357633, 676897195)
    actual = []
    for requested in (None, 0, 7):
        prefix = "derived" if requested is None else f"user:{requested}"
        digest = hashlib.sha256(f"{prefix}:{base}".encode("utf-8")).digest()
        actual.append(int.from_bytes(digest[:8], "big") % (2**31))
    assert tuple(actual) == expected


def _independent_raw_registry_energy_density(source_interface, translation):
    from calm.interface.building._kernel import (
        _embed_2x2_in_3x3,
        build_interface_atoms,
    )

    atoms = build_interface_atoms(
        source_interface.candidate._matching_slab_a_atoms,
        source_interface.candidate._matching_slab_b_atoms,
        N_A3=_embed_2x2_in_3x3(source_interface.candidate._map_a, dtype="int"),
        N_B3=_embed_2x2_in_3x3(source_interface.candidate._map_b, dtype="int"),
        R_A3=_embed_2x2_in_3x3(source_interface.candidate._rotation_a, dtype="float"),
        R_B3=_embed_2x2_in_3x3(source_interface.candidate._rotation_b, dtype="float"),
        F_A=np.asarray(source_interface.strain_state["F_A"], dtype=float),
        F_B=np.asarray(source_interface.strain_state["F_B"], dtype=float),
        translation_frac=tuple(float(x) for x in np.mod(translation, 1.0)),
        z_padding=source_interface.gap,
        periodic_gap=source_interface.periodic_gap,
    )
    atoms = atoms.atoms
    atoms.calc = _RegistryTestCalculator()
    area = np.linalg.norm(np.cross(atoms.cell.array[0], atoms.cell.array[1]))
    return float(atoms.get_potential_energy()) / area


def test_registry_retains_failed_proposals_and_initial_failure(candidate):
    from calm.interface.refinement.registry_search import search_registry

    partial = search_registry(
        _input(candidate),
        calculator=_SecondCallPostCacheFailure(),
        steps=4,
        seed=2,
    )
    assert partial.status == "partial"
    assert any(sample.status == "failed" for sample in partial.samples)
    assert partial.best_interface is not None
    assert any(sample.status == "failed" and sample.interface is not None for sample in partial.samples)
    assert any(
        not record.accepted and record.proposed_score == float("inf")
        for record in partial.proposal_trace
    )
    json.dumps(
        [record.to_dict() for record in partial.proposal_trace],
        allow_nan=False,
    )
    rows = partial.to_rows()
    assert rows[0]["step"] == 0

    class _InitialFailure(_RegistryTestCalculator):
        def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
            raise RuntimeError("initial failure")

    failed = search_registry(
        _input(candidate),
        calculator=_InitialFailure(),
        steps=3,
        seed=2,
    )
    assert failed.status == "failed"
    assert failed.best_interface is None
    assert failed.best_point is None
    assert failed.samples[0].failure is not None
    assert failed.samples[0].interface is not None


def test_failed_evaluation_resets_calculator_before_repeat(candidate):
    from calm.interface.refinement.registry_search import search_registry

    calculator = _PostCacheFailure()
    result = search_registry(
        _input(candidate),
        calculator=calculator,
        steps=3,
        translation_step=0.001,
        seed=0,
    )
    assert any(sample.status == "failed" for sample in result.samples)
    assert calculator.calls >= len(result.samples)


def test_failed_proposal_resets_calculator_cache(candidate):
    from calm.interface.refinement.registry_search import search_registry

    calculator = _SecondCallPostCacheFailure()
    result = search_registry(
        _input(candidate),
        calculator=calculator,
        steps=3,
        translation_step=1e-12,
        seed=4,
    )
    assert result.samples[0].status == "completed"
    assert result.samples[1].status == "failed"
    assert result.samples[2].status == "completed"
    assert calculator.calls >= 3


def test_registry_trace_csv_export_is_explicit(tmp_path, candidate):
    from calm.interface.refinement.registry_search import search_registry

    result = search_registry(
        _input(candidate),
        calculator=_RegistryTestCalculator(),
        steps=2,
        seed=13,
    )
    destination = tmp_path / "registry.csv"
    assert result.write_table(destination) == destination
    with destination.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len(result.to_rows())
    with pytest.raises(FileExistsError):
        result.write_table(destination)
    with pytest.raises(ValueError, match=".csv extension"):
        result.write_table(tmp_path / "registry.json")


def test_registry_requires_matching_calculator_ownership(candidate):
    from calm.interface.refinement.registry_search import search_registry

    class _OtherCalculator(_RegistryTestCalculator):
        def __init__(self):
            super().__init__()
            self.calm_spec = {**self.calm_spec, "model": "other"}

    with pytest.raises(ValueError, match="must match the identified calculator"):
        search_registry(
            _input(candidate), calculator=_OtherCalculator(), steps=1, seed=0
        )


def test_registry_rejects_matching_identity_snapshot_without_reset(candidate):
    from ase.calculators.singlepoint import SinglePointCalculator

    import calm
    from calm.calculators.exceptions import CalculatorExecutionError

    target = _input(candidate)
    atoms = target.to_ase()
    calculator = SinglePointCalculator(atoms, energy=917.)
    calculator.calm_spec = _RegistryTestCalculator().calm_spec
    with pytest.raises(CalculatorExecutionError, match="SinglePointCalculator"):
        calm.search_registry(target, calculator=calculator, steps=2, seed=0)
    assert calculator.get_potential_energy(atoms) == 917.


@pytest.mark.parametrize("seed", [None, 41])
def test_registry_v4_uses_geometry_and_preserves_exact_source(candidate, seed):
    import calm

    def refine(source):
        return calm.search_registry(
            source, calculator=_RegistryTestCalculator(), steps=3, seed=seed, seed_policy="v4"
        )

    source = _input(candidate)
    baseline = refine(source)
    surfaces = [
        generate_surfaces(s.material, miller=s.miller, layers=s.layers, vacuum=13.0).one()
        for s in (source.surface_a, source.surface_b)
    ]
    alternate = search_interfaces(
        *surfaces, max_principal_strain=0.05, max_atoms=100, max_supercell_index=2,
        max_candidates=1, surface_symmetry_mode="identity_only",
    ).best
    padded = refine(_input(alternate))
    assert padded.operation_id != baseline.operation_id
    assert padded.declaration_id == baseline.declaration_id
    assert padded.effective_seed == baseline.effective_seed
    assert [p.raw_proposed_translation for p in padded.trace] == [
        p.raw_proposed_translation for p in baseline.trace
    ]
    changed = refine(candidate.build(alpha=0.4, gap=2.6, periodic_gap=10.0, translation=(0.2, 0.3)))
    assert changed.declaration_id != baseline.declaration_id
    with pytest.raises(ValueError, match="seed_policy"):
        calm.search_registry(source, calculator=_RegistryTestCalculator(), seed_policy="v5")


def test_registry_v4_is_independent_of_spglib_version(monkeypatch):
    import calm
    import spglib

    def refine():
        source = _input(candidate.__wrapped__())
        return calm.search_registry(
            source, calculator=_RegistryTestCalculator(), steps=3, seed=41, seed_policy="v4"
        )

    first = refine()
    monkeypatch.setattr(spglib, "__version__", "test-alternate-version")
    second = refine()
    assert first.source_interface.scientific_id != second.source_interface.scientific_id
    assert first.operation_id != second.operation_id
    assert first.declaration_id == second.declaration_id
    assert first.effective_seed == second.effective_seed
    assert first.best_translation == second.best_translation
