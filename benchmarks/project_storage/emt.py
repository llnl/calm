"""Real Cu/Ni controls for the P01 storage experiments."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3
from time import perf_counter
from unittest.mock import patch

from ase.calculators.emt import EMT
from ase.optimize import BFGS
import numpy as np

import calm

from .layouts import Reader, connect_readonly, flat_reference, one
from .measure import replay
from .structures import INSERT, capture, initialize_states, pack, read_state

SEARCH = "orientation-cu-ni"
CASES = {"single": 0, "limited": 1, "relaxed": 80}


def build_control():
    surfaces = [
        calm.generate_surfaces(
            calm.Material.from_ase(calm.tutorial_structure(symbol)),
            miller=(1, 0, 0),
            layers=10,
            vacuum=8.0,
        ).one()
        for symbol in ("cu", "ni")
    ]
    search = calm.search_interfaces(
        *surfaces,
        settings=calm.SearchSettings(
            max_principal_strain=0.05,
            max_atoms=100,
            max_supercell_index=2,
            max_candidates=1,
            surface_symmetry_mode="identity_only",
        ),
    )
    interface = search.best.build(
        settings=calm.BuildSettings(
            gap=2.4,
            periodic_gap=2.4,
            translation=(0.5, 0.5),
        )
    )
    atoms = interface.to_ase()
    normal = np.cross(*atoms.cell.array[:2])
    normal /= np.linalg.norm(normal)
    z = atoms.positions @ normal
    a, b = z[interface.side_a_indices], z[interface.side_b_indices]
    gaps = (b.min() - a.max(), atoms.cell.array[2] @ normal - b.max() + a.min())
    np.testing.assert_allclose(gaps, (2.4, 2.4), rtol=0, atol=1e-10)
    np.testing.assert_array_equal(atoms.pbc, [True] * 3)
    np.testing.assert_array_equal(atoms.numbers[interface.side_a_indices], [29] * 10)
    np.testing.assert_array_equal(atoms.numbers[interface.side_b_indices], [28] * 10)
    return search, interface


def side_mask(interface):
    mask = np.zeros(len(interface.to_ase()), dtype="u1")
    mask[interface.side_b_indices] = 1
    return mask


def calculate(interface, steps):
    """Check CALM against an independent fixed-cell ASE trajectory."""
    calc = EMT()
    start = perf_counter()
    if steps:
        result = calm.relax_interface(
            interface, calculator=calc, relax_cell=False, fmax=0.02, steps=steps
        )
        final = result.terminal_interface
    else:
        result = calm.evaluate_energy(interface, calculator=calc)
        final = result.interface
    elapsed = perf_counter() - start
    atoms = final.to_ase()
    if calc.check_state(atoms):
        raise ValueError("Calculator cache does not describe the terminal state")
    independent = interface.to_ase()
    independent.calc = EMT()
    if steps:
        opt = BFGS(independent, logfile=None)
        success = bool(opt.run(fmax=0.02, steps=steps))
        if (
            success != (steps > 1)
            or result.converged != success
            or result.n_steps != opt.nsteps
        ):
            raise ValueError("Changed optimizer outcome")
    energy = independent.get_potential_energy()
    np.testing.assert_array_equal(independent.numbers, atoms.numbers)
    np.testing.assert_array_equal(independent.cell.array, atoms.cell.array)
    np.testing.assert_allclose(
        independent.positions, atoms.positions, rtol=0, atol=2e-10
    )
    np.testing.assert_allclose(calc.results["energy"], energy, rtol=0, atol=2e-12)
    for key in ("forces", "stress"):
        np.testing.assert_allclose(
            calc.results[key], independent.calc.results[key], rtol=0, atol=2e-12
        )
    if not steps:
        np.testing.assert_allclose(result.total_energy_eV, energy, rtol=0, atol=2e-12)
    return result, final, calc.results, elapsed


def repeated_control(interface, single):
    """Test the storage workload's atom count with an actual in-plane EMT repeat."""
    atoms = interface.to_ase().repeat((5, 5, 1))
    atoms.calc = EMT()
    start = perf_counter()
    energy = atoms.get_potential_energy()
    elapsed = perf_counter() - start
    np.testing.assert_allclose(energy / 25, single.energy_eV, rtol=0, atol=2e-12)
    forces = np.frombuffer(single.forces, "<f8").reshape(-1, 3)
    np.testing.assert_allclose(
        atoms.calc.results["forces"], np.tile(forces, (25, 1)), rtol=0, atol=2e-12
    )
    np.testing.assert_allclose(
        atoms.calc.results["stress"],
        np.frombuffer(single.stress, "<f8"),
        rtol=0,
        atol=2e-12,
    )
    state = capture(
        len(CASES),
        "ase-repeat-5x5x1:" + single.structure_id,
        atoms,
        np.tile(side_mask(interface), 25),
        status="completed",
        calculator_uid=single.calculator_uid,
        results=atoms.calc.results,
    )
    return state, elapsed


def prepare_control(root: Path):
    start = perf_counter()
    search, interface = build_control()
    build_s = perf_counter() - start
    states, report = {}, {}
    path = root / "production.calm"
    path.mkdir(exist_ok=False)
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        project.save(search, name=SEARCH)
        for i, (name, steps) in enumerate(CASES.items()):
            result, final, cache, elapsed = calculate(interface, steps)
            uid = result.calculator_evidence["calculator_uid"]
            state = capture(
                i,
                final.scientific_id,
                final.to_ase(),
                side_mask(final),
                status=result.status,
                termination=getattr(result, "termination_reason", None),
                calculator_uid=uid,
                results=cache,
            )
            start = perf_counter()
            project.save(result, name=name)
            report[name] = dict(
                save_s=perf_counter() - start,
                calculation_s=elapsed,
                energy_eV=state.energy_eV,
                steps=getattr(result, "n_steps", 0),
                status=state.status,
                termination=state.termination,
                calculator_uid=uid,
                structure_id=state.structure_id,
                natoms=state.natoms,
            )
            states[name] = state
        flat_reference(project, root)
    repeat, repeat_s = repeated_control(interface, states["single"])
    write = replay(root, "blocks")
    with closing(sqlite3.connect(root / "blocks.sqlite")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            initialize_states(db, "zlib")
            for name, state in states.items():
                (parent,) = one(db, "SELECT content_id FROM names WHERE name=?", name)
                states[name] = state._replace(parent=parent)
                db.execute(INSERT, pack(states[name], "zlib"))
            db.execute(INSERT, pack(repeat, "zlib"))
    states["repeat"] = repeat
    return dict(
        build_s=build_s,
        results=report,
        repeat=dict(
            energy_eV=repeat.energy_eV, natoms=repeat.natoms, calculation_s=repeat_s
        ),
        states=states,
        production_bytes=(path / "calm.sqlite").stat().st_size,
        replay_s=write["through_close_s"],
        replay_bytes=write["file_bytes"],
        with_cached_arrays_bytes=(root / "blocks.sqlite").stat().st_size,
    )


def verify_control(root: Path, states: dict):
    """Reopen the production graph and compressed graph with calculations disabled."""
    with (
        patch.object(EMT, "calculate", side_effect=AssertionError("Recomputed EMT")),
        patch(
            "calm.interface.search.find_prototypes",
            side_effect=AssertionError("Repeated search"),
        ),
        calm.open_project(root / "production.calm") as project,
        closing(connect_readonly(root / "blocks.sqlite")) as db,
    ):
        reader = Reader(db, "blocks")
        search = project.load(SEARCH)
        restored = reader.member(SEARCH, 0)
        if restored.occurrence_id != search.best.occurrence_id:
            raise ValueError("Changed Cu/Ni occurrence")
        for name, state in states.items():
            if read_state(db, state.ordinal) != state:
                raise ValueError("Changed cached final results")
            if name == "repeat":
                continue
            for result in (project.load(name), reader.decode(state.parent)):
                final = result.terminal_interface if CASES[name] else result.interface
                if CASES[name]:
                    if (
                        result.termination_reason != state.termination
                        or result.converged != (name == "relaxed")
                    ):
                        raise ValueError("Changed termination evidence")
                    if (result.interface is None) != (name == "limited"):
                        raise ValueError("Unconverged output exposed as a success")
                elif result.total_energy_eV != state.energy_eV:
                    raise ValueError("Changed single-point energy")
                if (
                    result.calculator_evidence["calculator_uid"] != state.calculator_uid
                    or result.status != state.status
                    or final.candidate.occurrence_id != restored.occurrence_id
                ):
                    raise ValueError("Changed calculator, status or origin")
                geometry = capture(
                    state.ordinal,
                    final.scientific_id,
                    final.to_ase(),
                    side_mask(final),
                    parent=state.parent,
                )
                if geometry != state.as_built():
                    raise ValueError("Changed final geometry")
        if db.execute("PRAGMA foreign_key_check").fetchone() or one(
            db, "PRAGMA integrity_check"
        ) != ("ok",):
            raise ValueError("Invalid Cu/Ni graph")
        return dict(
            verified=list(states),
            retained=search.n_retained,
            admitted=search.n_admitted,
            occurrence_id=restored.occurrence_id,
        )
