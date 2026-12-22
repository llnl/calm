"""Independent FCC(210) and skew carbonate controls for two-contact energies."""

from dataclasses import replace
from math import sqrt
from pathlib import Path

import numpy as np
import pytest
from ase.calculators.calculator import Calculator, all_changes

import calm
from calm.calculators import registry
from calm.interface.building._contacts import compare_thickness
from calm.slab._shear import prepare_shear_series


BULK = calm.EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
SEPARATE = calm.EnergyConvention("work_of_separation_unrelaxed_surfaces", n_interfaces=2)
ADHERE = calm.EnergyConvention("work_of_adhesion_relaxed_surfaces", n_interfaces=2)
FIXED = calm.RelaxSettings(fmax=1e-8, steps=100)
ALPHA = 0.37


class _RankSprings(Calculator):
    """Toy springs on ordered heights with a known minimum at a specified area."""

    implemented_properties = ["energy", "forces", "stress"]

    def __init__(self, area, frames):
        super().__init__()
        self.area = area
        self.frames = frames

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        a = self.atoms
        self.frames.append(a.copy())
        order = np.argsort(a.positions[:, 2], kind="stable")
        lengths = np.where(np.diff(a.numbers[order]) == 0, 0.76 + 0.004 * len(a), 2.1)
        offsets = a.positions[:, 2].copy()
        offsets[order] -= np.r_[0, lengths.cumsum()]
        offsets -= offsets.mean()
        forces = np.zeros_like(a.positions)
        forces[:, 2] = -2 * offsets
        cross = np.cross(a.cell[0], a.cell[1])
        area = np.linalg.norm(cross)
        normal = cross / area
        height = np.linalg.norm(a.cell[2])
        energy = (offsets @ offsets + 0.5 * (area - self.area)**2
                  + 0.04 * height - 0.1 * sum(a.numbers))
        virial = -forces.T @ a.positions
        virial += (area - self.area) * area * (np.eye(3) - np.outer(normal, normal))
        virial += 0.04 * np.outer(a.cell[2], a.cell[2]) / height
        self.results.update(energy=energy, forces=forces,
                            stress=(virial + virial.T) / (2 * a.get_volume()))


class _SpringsProvider(registry.CalculatorProvider):
    family = "rank_springs"

    def __init__(self):
        self.frames = []

    def create(self, spec):
        return _RankSprings(float(Path(spec.model).read_text()), self.frames)


@pytest.fixture
def model(tmp_path, monkeypatch):
    provider = _SpringsProvider()
    providers = registry.CalculatorRegistry()
    providers.register(provider)
    monkeypatch.setattr(registry, "_DEFAULT_REGISTRY", providers)
    path = tmp_path / "equilibrium_area"
    path.write_text("15")
    return calm.Potential(provider.family, str(path)), provider.frames


def _expected_energy(numbers, positions, cell):
    # Translation-independent spring energy from all pair increments,
    # using sum_{i<j}(x_i-x_j)^2 / N = sum_i (x_i-mean(x))^2.
    order = sorted(range(len(numbers)), key=lambda i: positions[i, 2])
    levels = [0.0]
    for i, j in zip(order, order[1:]):
        step = 0.76 + 0.004 * len(numbers) if numbers[i] == numbers[j] else 2.1
        levels.append(levels[-1] + step)
    strain = sum(
        (positions[i, 2] - positions[j, 2] - levels[k] + levels[prior])**2
        for k, i in enumerate(order) for prior, j in enumerate(order[:k])
    ) / len(numbers)
    area = sqrt(np.linalg.det(cell[:2] @ cell[:2].T))
    return strain + (area - 15)**2 / 2 + 0.04 * sqrt(cell[2] @ cell[2]) - sum(numbers) / 10


def _series(key, steps):
    # Deliberately large shears for a numerical control only. The undeformed
    # normal repeat needs ten steps and cannot fit this nine-step budget.
    return prepare_shear_series(
        calm.tutorial_structure(key), miller=(2, 1, 0), termination_shift=0,
        layers=steps, max_n_layers=9, max_shear=0.4,
    )


def _build(a, b, translation=(0.23, 0.67)):
    search = calm.search_interfaces(
        a, b, max_supercell_index=1, max_principal_strain=0.05,
        max_atoms=100, surface_symmetry_mode="identity_only",
    )
    # Keep Ni reversed in plane so its construction shear must change frame.
    chosen = next(c for c in search.candidates if np.allclose(c.rotation_b, -np.eye(2)))
    return chosen.build(alpha=ALPHA, gap=2.4, periodic_gap=1.7, translation=translation)


@pytest.fixture(scope="module")
def pair():
    return _series("cu", 3), _series("ni", 7).build()


@pytest.fixture(scope="module")
def built(pair):
    cu, ni = pair
    return _build(cu.build(repeats=3), ni)


def _raw(target, potential):
    return calm.evaluate_energy(target, potential=potential)


def _check_value(raw, references, area, numerator):
    value = calm.derive_interfacial_energy(raw, references, convention=references.convention)
    assert value.n_interfaces == 2
    assert value.denominator_A2 == pytest.approx(2 * area, abs=2e-8)
    assert value.numerator_eV == pytest.approx(numerator, abs=2e-8)
    density = numerator / (2 * area)
    assert value.value_eV_per_A2 == pytest.approx(density, abs=2e-9)
    assert value.value_J_per_m2 == pytest.approx(density * 16.02176634, abs=4e-8)
    return value.value_eV_per_A2


def _fcc_maps(symbol, scale):
    # In conventional cubic axes the normal is [210], x is [00-1].
    # Each FCC step advances by a/(2 sqrt(5)). From the [011]/2 step,
    # subtracting the nearest lateral lattice vector leaves +d along y
    # in three steps and -d in seven. Rotate Ni by pi before matching.
    root = sqrt(5)
    rotation = np.array([[0, 0, -1], [-1/root, 2/root, 0], [2/root, 1/root, 0]])
    gauge = np.diag([-1, -1, 1]) if symbol == "ni" else np.eye(3)
    shear = np.eye(3)
    shear[1, 2] = -1/3 if symbol == "cu" else 1/7
    a = 3.61 if symbol == "cu" else 3.52
    length = 3.61**(1 - ALPHA) * 3.52**ALPHA
    matching = np.diag([length/a, length/a, 1])
    relaxation = np.diag([scale, scale, 1])
    frame = gauge @ rotation
    construction = gauge @ shear @ gauge.T
    total = relaxation @ matching @ construction
    assert not np.allclose(total, construction @ matching @ relaxation)
    return frame, construction, matching, total


@pytest.mark.parametrize("relax_cell", [None, True])
def test_maps_sites_and_analytical_strained_bulk_excess(built, model, relax_cell):
    potential, _ = model
    target = built
    length = 3.61**(1 - ALPHA) * 3.52**ALPHA
    area = length**2 * sqrt(5) / 2
    scale = 1.0
    if relax_cell:
        target = calm.relax_interface(
            built, potential=potential, settings=replace(FIXED, relax_cell=True)
        )
        assert target.converged and target.n_steps > 0
        scale, area = sqrt(15 / area), 15.0
    interface = target.interface if relax_cell else built
    atoms = interface.to_ase()
    raw = _raw(interface, potential)
    refs = calm.evaluate_reference_energies(target, convention=BULK, potential=potential)
    expected_raw = _expected_energy(atoms.numbers, atoms.positions, atoms.cell.array)
    assert raw.total_energy_eV == pytest.approx(expected_raw, abs=2e-12)
    assert interface.area_A2 == pytest.approx(area, abs=2e-8)
    np.testing.assert_allclose(atoms.positions[:, :2], built.to_ase().positions[:, :2] * scale,
                               rtol=0, atol=2e-8)
    numerator = expected_raw
    for symbol, count, side, ref in zip(
        ("cu", "ni"), (9, 7), (built.side_a_indices, built.side_b_indices),
        refs.references, strict=True,
    ):
        number, a = (29, 3.61) if symbol == "cu" else (28, 3.52)
        assert len(side) == count and np.all(atoms.numbers[side] == number)
        assert ref.n_formula_units == count and ref.reference_formula_units == 4
        assert ref.reduced_composition == {number: 1}
        frame, construction, matching, total = _fcc_maps(symbol, scale)
        evidence = ref.deformation_evidence
        for key, matrix in (("F_construction_slab", construction),
                            ("F_interface_slab", matching), ("F_total_slab", total)):
            np.testing.assert_allclose(evidence[key], matrix, atol=2e-9, rtol=0)
        # Ionic relaxation changes z. Check the actual initial *and* terminal
        # lateral site advances modulo the common cell, in stacking order.
        order = side[np.argsort(atoms.positions[side, 2])]
        step = total @ frame @ (a * np.array([0, 0.5, 0.5]))
        advances = np.diff(atoms.positions[order], axis=0) - step
        frac = advances @ np.linalg.inv(atoms.cell.array)
        np.testing.assert_allclose(frac[:, :2], np.rint(frac[:, :2]), atol=2e-8, rtol=0)
        dz = 0.824 if relax_cell else a / (2 * sqrt(5))
        np.testing.assert_allclose(np.diff(atoms.positions[order, 2]), dz, atol=2e-8, rtol=0)
        gradient = frame.T @ total @ frame
        cell = a * gradient.T
        fractional = np.array([[0, 0, 0], [0, 1, 1], [1, 0, 1], [1, 1, 0]]) / 2
        positions = fractional @ cell
        np.testing.assert_allclose(ref.deformation_gradient_conventional, gradient,
                                   atol=2e-9, rtol=0)
        np.testing.assert_allclose(ref.atoms.cell.array, cell, atol=2e-8, rtol=0)
        np.testing.assert_allclose(ref.atoms.positions, positions, atol=2e-8, rtol=0)
        expected = _expected_energy([number] * 4, positions, cell)
        assert ref.total_energy_eV == pytest.approx(expected, abs=2e-8)
        numerator -= count * expected / 4
    _check_value(raw, refs, area, numerator)


def test_skew_carbonate_reference_uses_formula_units_and_two_shear_components(model):
    from tests.slab.crystal_inputs import carbonate

    source = carbonate()
    source.cell[2, :2] = [-1.489375, -0.3875]
    series = prepare_shear_series(
        source, miller=(0, 0, 1), termination_shift=1,
        layers=6, max_n_layers=15, max_shear=0.055,
    )
    chosen = calm.search_interfaces(
        series.build(repeats=2), series.build(), max_supercell_index=1,
        max_principal_strain=0.01, max_atoms=200, surface_symmetry_mode="identity_only",
    ).best
    target = chosen.build(gap=2.4, periodic_gap=3.1, translation=(0.23, 0.67))
    potential, _ = model
    refs = calm.evaluate_reference_energies(target, convention=BULK, potential=potential)
    # The nearest six-step repeat is 6c + 2a. Both copies on side A
    # have the same deformation, independent of the longer block height.
    shear = np.eye(3)
    shear[:2, 2] = [-1.06375 / 48, 2.325 / 48]
    cell = source.cell.array @ shear.T
    positions = source.get_scaled_positions() @ cell
    bulk = _expected_energy(source.numbers, positions, cell)
    for ref, count in zip(refs.references, (12, 6), strict=True):
        assert ref.reduced_composition == {3: 2, 6: 1, 8: 3}
        assert ref.n_formula_units == count and ref.reference_formula_units == 1
        np.testing.assert_allclose(ref.deformation_gradient_conventional, shear, atol=1e-11, rtol=0)
        np.testing.assert_allclose(ref.atoms.cell.array, cell, atol=1e-10, rtol=0)
        np.testing.assert_allclose(ref.atoms.positions, positions, atol=1e-10, rtol=0)
        assert ref.total_energy_eV == pytest.approx(bulk, abs=2e-9)
    atoms = target.to_ase()
    total = _expected_energy(atoms.numbers, atoms.positions, atoms.cell.array)
    _check_value(_raw(target, potential), refs, 5 * 6.2, total - 18 * bulk)


def _adhesion(target, potential):
    return calm.evaluate_reference_energies(
        target, convention=ADHERE, potential=potential,
        reference_vacuum=8, surface_relaxation=FIXED,
    )


def test_adhesion_relaxes_the_actual_target_blocks_independently(built, model):
    potential, frames = model
    target = calm.relax_interface(built, potential=potential, settings=FIXED)
    assert target.converged and target.n_steps > 0
    atoms = target.interface.to_ase()
    area = abs(np.linalg.det(atoms.cell.array[:2, :2]))
    raw = _raw(target.interface, potential)
    frames.clear()
    refs = _adhesion(target, potential)
    inputs = tuple(frames)
    separation = calm.evaluate_reference_energies(
        target, convention=SEPARATE, potential=potential, reference_vacuum=8
    )
    total = _expected_energy(atoms.numbers, atoms.positions, atoms.cell.array)
    initial, terminal = -total, -total
    for indices, ref, unrelaxed in zip(
        (target.interface.side_a_indices, target.interface.side_b_indices),
        refs.references, separation.references, strict=True,
    ):
        count = len(indices)
        xyz = atoms.positions[indices].copy()
        xyz[:, 2] += 8 - xyz[:, 2].min()
        cell = atoms.cell.array.copy()
        cell[2] = [0, 0, 16 + 0.824 * (count - 1)]
        numbers = atoms.numbers[indices]
        first = next(frame for frame in inputs if len(frame) == count)
        for slab in (first, unrelaxed.atoms):
            np.testing.assert_array_equal(slab.numbers, numbers)
            np.testing.assert_allclose(slab.cell.array, cell, atol=2e-8, rtol=0)
            np.testing.assert_allclose(slab.positions, xyz, atol=2e-8, rtol=0)
        initial += _expected_energy(numbers, xyz, cell)
        rank = np.argsort(np.argsort(xyz[:, 2]))
        xyz[:, 2] = xyz[:, 2].mean() + (rank - rank.mean()) * (0.76 + 0.004 * count)
        assert ref.convergence_evidence["n_steps"] > 0
        np.testing.assert_allclose(ref.atoms.cell.array, cell, atol=2e-8, rtol=0)
        np.testing.assert_allclose(ref.atoms.positions, xyz, atol=2e-8, rtol=0)
        terminal += _expected_energy(numbers, xyz, cell)
    assert terminal < initial
    _check_value(raw, separation, area, initial)
    _check_value(raw, refs, area, terminal)


def test_comparable_growth_keeps_both_bulk_references_and_contacts(pair, model):
    cu, ni = pair
    potential, _ = model
    anchor = _build(cu.build(), ni)
    original = calm.evaluate_reference_energies(anchor, convention=BULK, potential=potential)
    for repeats in (2, 3):
        a = cu.build(repeats=repeats)
        check = compare_thickness(anchor, a, ni)
        assert check.preserved
        grown = _build(a, ni, translation=check.translation)
        atoms = grown.to_ase()
        np.testing.assert_allclose(atoms.positions, check.built.atoms.positions, atol=1e-10, rtol=0)
        np.testing.assert_allclose(atoms.cell.array, check.built.atoms.cell.array, atol=1e-10, rtol=0)
        refs = calm.evaluate_reference_energies(grown, convention=BULK, potential=potential)
        expected = _expected_energy(atoms.numbers, atoms.positions, atoms.cell.array)
        for ref, count in zip(original.references, (3 * repeats, 7), strict=True):
            expected -= count * ref.total_energy_eV / 4
        _check_value(_raw(grown, potential), refs, anchor.area_A2, expected)


def test_growth_comparison_and_references_exclude_a_refitted_shear(pair, built, model):
    cu, ni = pair
    anchor = _build(cu.build(), ni)
    refit = _build(_series("cu", 9).build(), ni)
    with pytest.raises(ValueError, match="construction deformation"):
        compare_thickness(anchor, refit.surface_a, ni)
    potential, _ = model
    raw = _raw(built, potential)
    refs, other = (calm.evaluate_reference_energies(t, convention=BULK, potential=potential)
                   for t in (built, refit))
    # A stale conventional cell and gradient agree with each other and carry
    # the same formula counts, but correspond to a different derivative.
    old = other.reference_a
    assert abs(old.total_energy_eV - refs.reference_a.total_energy_eV) > 1
    stale = replace(old, deformation_evidence=dict(
        old.deformation_evidence, source_surface_scientific_id=built.surface_a.scientific_id,
    ))
    wrong = dict(refs.compatibility["deformation"], a=dict(
        other.compatibility["deformation"]["a"], evidence=stale.deformation_evidence,
    ))
    invalid = replace(refs, references=(stale, refs.reference_b),
                      compatibility=dict(refs.compatibility, deformation=wrong))
    with pytest.raises(calm.IncompatibleReferenceError, match="deformation differs from the target"):
        calm.derive_interfacial_energy(raw, invalid, convention=BULK)

    # Even with the right cell and gradient, the wrong construction record
    # must not pass just because both copies of the provenance agree.
    current = refs.reference_a
    mislabeled = replace(current, deformation_evidence=dict(
        current.deformation_evidence, F_construction_slab=old.deformation_evidence["F_construction_slab"],
    ))
    wrong = dict(refs.compatibility["deformation"], a=dict(
        refs.compatibility["deformation"]["a"], evidence=mislabeled.deformation_evidence,
    ))
    invalid = replace(refs, references=(mislabeled, refs.reference_b),
                      compatibility=dict(refs.compatibility, deformation=wrong))
    with pytest.raises(calm.IncompatibleReferenceError, match="deformation evidence"):
        calm.derive_interfacial_energy(raw, invalid, convention=BULK)


def test_missing_shear_is_invisible_to_the_in_plane_cell(built, model, monkeypatch):
    potential, frames = model
    original = type(built).to_ase

    def without_shear(self):
        atoms = original(self)
        side = atoms.info["calm:slab_deformation_accounting"]["lower"]
        side["F_construction_slab"] = np.eye(3).tolist()
        side["F_total_slab"] = side["F_interface_slab"]
        atoms.info["calm:interface_construction"]["deformation_accounting"]["lower"] = dict(side)
        return atoms

    monkeypatch.setattr(type(built), "to_ase", without_shear)
    with pytest.raises(calm.IncompatibleReferenceError, match="F_construction_slab"):
        calm.evaluate_reference_energies(built, convention=BULK, potential=potential)
    assert not frames


@pytest.mark.parametrize("convention", [BULK, ADHERE])
def test_stale_terminal_cannot_authorize_another_geometry(built, model, convention):
    potential, _ = model
    relaxed = calm.relax_interface(built, potential=potential, settings=FIXED)
    shifted = built.candidate.build(alpha=ALPHA, gap=2.4, periodic_gap=1.7, translation=(0, 0))
    other = calm.relax_interface(shifted, potential=potential, settings=FIXED)
    assert other.converged and other.interface.scientific_id != relaxed.interface.scientific_id
    for stale, diagnostic in (
        (replace(relaxed, interface=built), "terminal"),
        (replace(relaxed, terminal_interface=other.interface), "terminal"),
        (replace(relaxed, termination_reason="maximum_steps_reached"), "convergence"),
        (replace(relaxed, optimizer_reported_converged=False), "convergence"),
    ):
        with pytest.raises(ValueError, match=diagnostic):
            if convention == BULK:
                calm.evaluate_reference_energies(stale, convention=BULK, potential=potential)
            else:
                _adhesion(stale, potential)


def test_adhesion_requires_the_declared_force_tolerance_on_both_sides(built, model):
    potential, _ = model
    target = calm.relax_interface(built, potential=potential, settings=FIXED)
    with pytest.raises(ValueError, match="both isolated surfaces"):
        calm.evaluate_reference_energies(
            target, convention=ADHERE, potential=potential,
            reference_vacuum=8, surface_relaxation=replace(FIXED, steps=1),
        )
    refs = _adhesion(target, potential)
    bad = replace(refs.reference_b, convergence_evidence=dict(
        refs.reference_b.convergence_evidence, max_force_eV_per_A=99.0
    ))
    with pytest.raises(ValueError, match="force tolerance"):
        calm.derive_interfacial_energy(
            _raw(target.interface, potential), replace(refs, references=(refs.reference_a, bad)),
            convention=ADHERE,
        )
