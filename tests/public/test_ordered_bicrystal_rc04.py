"""Independent ordered bicrystal, periodic energy and saved-occurrence oracles."""

from contextlib import closing
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
from shutil import copytree
import sqlite3
import subprocess
import sys

from ase import Atoms
import numpy as np
import pytest

import calm


SPECIES = ("Cu", "Ni", "Ag", "Pd", "Pt")
FRACTIONAL = (
    np.array([[.14, .17, .13], [.32, .45, .29], [.61, .29, .51]]),
    np.array([[.26, .74, .18], [.62, .19, .57]]),
)
LATERAL, HEIGHT = (4., 5.), (8., 5.)
GAP, SEAM, SHIFT = 1.9, 2.4, (.23, .37)
A_MAP, B_MAP = [[1, 0], [0, 1]], [[0, 1], [-1, 0]]
EPSILON, SIGMA, CUTOFF = .03, 1.8, 4.2
POTENTIAL = calm.Potential("ase", "LJ", options={"epsilon": EPSILON, "sigma": SIGMA, "rc": CUTOFF})
TOL = 1e-10
IMAGES = np.array(list(product((-1, 0, 1), repeat=3)))


@pytest.fixture(scope="module")
def search():
    slabs = []
    for atoms, f, s, height in zip((SPECIES[:3], SPECIES[3:]), FRACTIONAL, LATERAL, HEIGHT, strict=True):
        seed = Atoms(atoms, scaled_positions=f, cell=[s, s, height], pbc=True)
        slabs.append(calm.generate_surfaces(seed, miller=(0, 0, 1), layers=1, cut_phase=.8).one())
    result = calm.search_interfaces(
        *slabs, max_supercell_index=1, max_principal_strain=.24, max_candidates=50,
        surface_symmetry_mode="identity_only",
    ).require_complete()
    assert result.n_admitted == result.n_retained == len(result.pareto) == 4
    return result


def _chosen(search):
    return search.candidates.one(supercell_a=A_MAP, supercell_b=B_MAP)


def _build(candidate, alpha=.5, shift=SHIFT):
    return candidate.build(alpha=alpha, gap=GAP, periodic_gap=SEAM, translation=shift)


def _coordinates(alpha=.5, shift=SHIFT):
    """Place explicit source sites using the signed +90° rotation of B."""
    side = LATERAL[0] ** (1 - alpha) * LATERAL[1] ** alpha
    fa, fb = FRACTIONAL
    za = (fa[:, 2] - fa[0, 2]) * HEIGHT[0]
    zb = (fb[:, 2] - fb[0, 2]) * HEIGHT[1] + za[-1] + GAP
    a = np.column_stack((fa[:, :2] * side, za))
    xy_b = np.column_stack((-fb[:, 1], fb[:, 0])) + shift
    b = np.column_stack(((xy_b % 1) * side, zb))
    return np.vstack((a, b)), np.array([side, side, zb[-1] + SEAM])


def _image_distances(positions, cell, i, j):
    return np.linalg.norm(positions[j] - positions[i] + IMAGES * cell, axis=1)


def _ordered_geometry(model, alpha=.5, shift=SHIFT):
    atoms = model.to_ase()
    positions, cell = _coordinates(alpha, shift)
    assert tuple(atoms.symbols) == SPECIES
    np.testing.assert_array_equal(model.side_a_indices, [0, 1, 2])
    np.testing.assert_array_equal(model.side_b_indices, [3, 4])
    np.testing.assert_array_equal(atoms.pbc, [True, True, True])
    np.testing.assert_allclose(atoms.cell, np.diag(cell), atol=TOL, rtol=0)
    np.testing.assert_allclose(atoms.positions, positions, atol=TOL, rtol=0)
    assert model.area_A2 == pytest.approx(cell[0] * cell[1], abs=TOL, rel=0)
    for key, lattice in zip(("F_A", "F_B"), LATERAL, strict=True):
        scale = cell[0] / lattice
        np.testing.assert_allclose(model.strain_state[key], np.diag([scale, scale, 1]), rtol=0, atol=TOL)
    z = atoms.positions[:, 2]
    np.testing.assert_allclose([z[3] - z[2], atoms.cell[2, 2] + z[0] - z[4]], [GAP, SEAM],
                               rtol=0, atol=TOL)
    observed = atoms.get_all_distances(mic=True)
    for i, j in combinations(range(len(SPECIES)), 2):
        # All fractional coordinates are in [0, 1). One image in either
        # direction per axis covers the nearest image in this orthogonal cell.
        expected = min(_image_distances(positions, cell, i, j))
        assert observed[i, j] == pytest.approx(expected, abs=TOL, rel=0)


@pytest.mark.parametrize("alpha", [0., .5, 1.])
def test_ordered_bicrystal_geometry_and_registry(search, alpha):
    candidate = _chosen(search)
    model = _build(candidate, alpha)
    _ordered_geometry(model, alpha)
    original = _build(candidate, alpha, shift=(0., 0.))
    ref, actual = original.to_ase(), model.to_ase()
    delta = (actual.positions - ref.positions) @ np.linalg.inv(actual.cell.array)
    delta[3:, :2] -= SHIFT
    np.testing.assert_allclose(delta, np.rint(delta), rtol=0, atol=TOL)
    np.testing.assert_allclose(actual.positions[:3], ref.positions[:3], rtol=0, atol=TOL)
    swapped = calm.search_interfaces(
        search.surface_b, search.surface_a, settings=search.requested_settings,
    ).candidates.one(supercell_a=A_MAP, supercell_b=B_MAP)
    with pytest.raises(AssertionError):
        _ordered_geometry(_build(swapped, alpha), alpha)


def _lj_pair(distance):
    sixth = (SIGMA / distance) ** 6
    at_cutoff = (SIGMA / CUTOFF) ** 6
    return 4 * EPSILON * (sixth**2 - sixth - (at_cutoff**2 - at_cutoff))


def _pair_energies(positions, cell):
    # Every cell length exceeds the cutoff. Both positions are represented
    # within one box, so self-images and images outside [-1,1]^3 contribute 0.
    assert min(cell) > CUTOFF
    for i, j in combinations(range(len(positions)), 2):
        for lift, distance in zip(IMAGES, _image_distances(positions, cell, i, j), strict=True):
            if distance < CUTOFF:
                yield i, j, lift, _lj_pair(distance)


def _energy(positions, cell):
    return sum(value for _, _, _, value in _pair_energies(positions, cell))


@pytest.mark.parametrize("formula, quantity", [
    ("work_of_separation_unrelaxed_surfaces", "work_of_separation"),
    ("work_of_adhesion_relaxed_surfaces", "work_of_adhesion"),
    ("interface_excess_strained_bulk", "interface_excess_energy"),
])
def test_independent_two_contact_energies(search, formula, quantity):
    model = _build(_chosen(search))
    positions, cell = _coordinates()
    joined = _energy(positions, cell)
    convention = calm.EnergyConvention(formula, n_interfaces=2)
    uid = POTENTIAL.identity()["calculator_uid"]
    is_bulk = quantity == "interface_excess_energy"
    controls = {} if is_bulk else {"reference_vacuum": 5.}
    target = model
    if quantity == "work_of_adhesion":
        fixed = calm.RelaxSettings(fmax=.5, steps=1, relax_cell=False)
        controls["surface_relaxation"] = fixed
        with pytest.raises(calm.UnsupportedOperationError, match="converged fixed-cell"):
            calm.evaluate_reference_energies(model, potential=POTENTIAL, convention=convention, **controls)
        target = calm.relax_interface(model, potential=POTENTIAL, settings=fixed)
        assert target.converged and target.n_steps == 0
        model = target.require_converged()
        _ordered_geometry(model)
    raw = calm.evaluate_energy(model, potential=POTENTIAL)
    refs = calm.evaluate_reference_energies(target, potential=POTENTIAL, convention=convention, **controls)
    if quantity == "work_of_adhesion":
        assert refs.require_source(target, convention=convention, calculator_uid=uid, **controls) is refs
        with pytest.raises(ValueError, match="vacuum"):
            refs.require_source(target, convention=convention, calculator_uid=uid,
                                **{**controls, "reference_vacuum": 6.})
    assert raw.total_energy_eV == pytest.approx(joined, abs=TOL, rel=0)
    assert raw.calculator_evidence["calculator_uid"] == uid
    assert refs.target_interface_id == model.scientific_id
    assert refs.origin == ("calculated_strained_bulk" if is_bulk else "calculated_isolated_surfaces")
    assert [r.side for r in refs.references] == ["a", "b"]
    isolated_energies = []
    for i, (block, ref, height, frac) in enumerate(zip(
        (positions[:3], positions[3:]), refs.references, HEIGHT, FRACTIONAL, strict=True,
    )):
        isolated_cell = np.array([cell[0], cell[1], np.ptp(block[:, 2]) + 10])
        isolated = block.copy()
        isolated[:, 2] += 5. - min(isolated[:, 2])
        isolated_energies.append(_energy(isolated, isolated_cell))
        if is_bulk:
            reference_box = np.array([cell[0], cell[1], height])
            expected_sites = frac * reference_box
            expected = _energy(expected_sites, reference_box)
            assert ref.reference_formula_units == ref.n_formula_units == 1
            np.testing.assert_allclose(ref.deformation_gradient_conventional,
                                       np.diag([cell[0] / LATERAL[i]] * 2 + [1.]), rtol=0, atol=TOL)
        else:
            reference_box = isolated_cell
            expected_sites = isolated
            expected = isolated_energies[-1]
            if quantity == "work_of_adhesion":
                evidence = ref.convergence_evidence
                assert evidence["converged"] is True and evidence["cell_fixed"] is True
                assert evidence["n_steps"] == 0 and evidence["max_force_eV_per_A"] <= fixed.fmax
                assert ref.relaxation_settings == fixed.to_dict()
            else:
                assert ref.convergence_evidence is None and ref.relaxation_settings is None
        ref_atoms = ref.atoms
        assert tuple(ref_atoms.symbols) == (SPECIES[:3] if i == 0 else SPECIES[3:])
        np.testing.assert_allclose(ref_atoms.cell, np.diag(reference_box), rtol=0, atol=TOL)
        images = (ref_atoms.positions - expected_sites) / reference_box
        np.testing.assert_allclose(images, np.rint(images), rtol=0, atol=TOL)
        assert ref.total_energy_eV == pytest.approx(expected, rel=0, abs=TOL)
        assert ref.calculator_evidence["calculator_uid"] == uid
    cross = [sum(value for i, j, lift, value in _pair_energies(positions, cell)
                 if i < 3 <= j and lift[2] == step) for step in (0, -1)]
    assert all(value < 0 for value in cross) and abs(cross[0] - cross[1]) > 1e-4
    assert joined == pytest.approx(sum(isolated_energies) + sum(cross), abs=TOL, rel=0)
    if is_bulk:
        bulk_energies = [_energy(f * [cell[0], cell[1], h], [cell[0], cell[1], h])
                         for f, h in zip(FRACTIONAL, HEIGHT, strict=True)]
        expected_numerator = joined - sum(bulk_energies)
        assert expected_numerator < 0 and abs(expected_numerator - sum(cross)) > 1e-4
    else:
        expected_numerator = -sum(cross)
    result = calm.derive_interfacial_energy(raw, refs, convention=convention)
    assert result.quantity == quantity and result.n_interfaces == 2
    assert result.numerator_eV == pytest.approx(expected_numerator, abs=TOL, rel=0)
    assert result.normalization_area_A2 == pytest.approx(20., abs=TOL, rel=0)
    assert result.denominator_A2 == pytest.approx(40., abs=TOL, rel=0)
    expected_density = expected_numerator / 40
    assert result.value_eV_per_A2 == pytest.approx(expected_density, abs=TOL, rel=0)
    assert result.value_J_per_m2 == pytest.approx(expected_density * 1.602176634e-19 / 1e-20, abs=TOL, rel=0)
    wrong = calm.evaluate_energy(_build(search[0]), potential=POTENTIAL)
    with pytest.raises(calm.IncompatibleReferenceError, match="target|state"):
        calm.derive_interfacial_energy(wrong, refs, convention=convention)


def _read_poscar(path):
    """Read just the explicit, unrestrained coordinates written in this test."""
    lines = path.read_text().splitlines()
    assert float(lines[1]) == 1.
    cell = np.array([[float(x) for x in line.split()] for line in lines[2:5]])
    labels = lines[5].split()
    counts = list(map(int, lines[6].split()))
    species = [label for label, n in zip(labels, counts, strict=True) for _ in range(n)]
    assert lines[7].lower() in ("cartesian", "direct")
    positions = np.array([[float(x) for x in row.split()] for row in lines[8:8 + sum(counts)]])
    return cell, positions @ cell if lines[7].lower() == "direct" else positions, species


def _export_check(path, model):
    r, = json.loads(Path(f"{path}.json").read_text())["members"]
    assert r["occurrence_id"] == model.candidate.occurrence_id
    assert r["scientific_id"] == model.scientific_id
    assert r["supercell_a"] == A_MAP and r["supercell_b"] == B_MAP
    assert r["sha256"] == sha256(path.read_bytes()).hexdigest()
    wanted_order = sorted(range(len(SPECIES)), key=SPECIES.__getitem__)
    assert r["output_to_source"] == wanted_order and r["pbc"] == [True, True, True]
    cell, positions, species = _read_poscar(path)
    expected, dimensions = _coordinates()
    assert species == r["species"] == [SPECIES[i] for i in wanted_order]
    np.testing.assert_allclose(cell, np.diag(dimensions), rtol=0, atol=TOL)
    np.testing.assert_allclose(positions, expected[wanted_order], rtol=0, atol=TOL)
    assert calm.verify_export(path, source=model)


def _project_bytes(directory):
    return {p.relative_to(directory): p.read_bytes() for p in directory.rglob("*") if p.is_file()}


def test_fresh_process_exact_occurrence_and_export(search, tmp_path):
    project_path = tmp_path / "study"
    candidate = _chosen(search)
    model = _build(candidate)
    sibling = _build(search[0])
    with calm.open_project(project_path, potential=POTENTIAL) as project:
        project.save(search, name="ties")
        entries = {entry.details["occurrence_id"]: entry
                   for entry in project.candidates(search="ties", occurrences=True).page()}
        selected = entries[candidate.occurrence_id]
        other = entries[sibling.candidate.occurrence_id]
        assert selected.ordinal != other.ordinal
        project.create_selection("picked", [selected, other, selected])
        project.save(model, name="model")
        sources = project.lineage("model")
        root = sources.root_content_id
        assert any(edge["owner_id"] == root and edge["role"] == "candidate"
                   and edge["dependency_id"] == project.lineage(candidate).root_content_id
                   for edge in sources.edges)
        search_id = project.lineage("ties").root_content_id
    pristine = _project_bytes(project_path)
    path = tmp_path / "POSCAR"
    script = r"""
import json
import sys
from pathlib import Path

import calm
import calm.interface.search as search
import numpy as np

def forbidden(*args, **kwargs):
    raise AssertionError("Reopening or replaying the selection reran matching")

calm.search_interfaces = search.search_interfaces = forbidden
search.find_prototypes = forbidden
with calm.open_project(sys.argv[1], read_only=True) as project:
    selection = project.load("picked")
    chosen, _, repeated = selection.load_all()
    original = project.load("model")
    assert repeated.occurrence_id == chosen.occurrence_id == original.candidate.occurrence_id
    assert project.lineage(chosen).root_content_id == project.lineage(original.candidate).root_content_id
    assert project.load("ties").by_occurrence_id(chosen.occurrence_id).rank == chosen.rank
    recovered = {
        "search": project.lineage("ties").root_content_id,
        "model": project.lineage("model").root_content_id,
        "occurrences": [c.occurrence_id for c in selection.load_all()],
        "ordinals": [entry.ordinal for entry in selection.page()],
        "names": [entry.search for entry in selection.page()],
    }
replayed = chosen.build(settings=original.settings)
assert replayed.scientific_id == original.scientific_id
a, b = original.to_ase(), replayed.to_ase()
for field in ("numbers", "cell", "positions", "pbc"):
    np.testing.assert_array_equal(getattr(a, field), getattr(b, field))
poscar = Path(sys.argv[2])
calm.export(replayed, poscar, metadata="json")
assert calm.verify_export(poscar, source=original)
print(json.dumps(recovered))
"""
    output = subprocess.run(
        [sys.executable, "-c", script, str(project_path), str(path)],
        check=True, capture_output=True, text=True, timeout=60,
    )
    assert json.loads(output.stdout) == {
        "search": search_id,
        "model": root,
        "occurrences": [candidate.occurrence_id, sibling.candidate.occurrence_id, candidate.occurrence_id],
        "ordinals": [selected.ordinal, other.ordinal, selected.ordinal],
        "names": ["ties"] * 3,
    }
    _export_check(path, model)
    with pytest.raises(ValueError, match="different geometry or search occurrence"):
        calm.verify_export(path, source=sibling)
    other_search = calm.search_interfaces(
        search.surface_a, search.surface_b, max_principal_strain=.25, max_supercell_index=1,
        max_candidates=50, surface_symmetry_mode="identity_only",
    )
    same_geometry = _build(_chosen(other_search))
    assert same_geometry.scientific_id == model.scientific_id
    assert same_geometry.candidate.occurrence_id != candidate.occurrence_id
    np.testing.assert_array_equal(same_geometry.to_ase().positions, model.to_ase().positions)
    with pytest.raises(ValueError, match="different geometry or search occurrence"):
        calm.verify_export(path, source=same_geometry)
    with pytest.raises(calm.ProjectPersistenceError, match="potential"):
        calm.open_project(project_path, potential=calm.Potential("ase", "EMT"), create=False)
    assert _project_bytes(project_path) == pristine

    damaged = tmp_path / "damaged"
    copytree(project_path, damaged)
    corrupted = damaged / "calm.sqlite"
    with closing(sqlite3.connect(corrupted)) as db, db:
        changed = db.execute("UPDATE snapshot_blocks SET data=x'00' WHERE kind='recipe'").rowcount
        assert changed > 0
    corrupted_bytes = _project_bytes(damaged)
    with calm.open_project(damaged, read_only=True) as project:
        with pytest.raises(calm.ProjectPersistenceError, match="snapshot|recipe|block"):
            project.load("picked").load_all()
    assert _project_bytes(damaged) == corrupted_bytes
    assert _project_bytes(project_path) == pristine
