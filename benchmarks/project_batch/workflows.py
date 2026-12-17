"""Automated local controls for the three P11 workflows. No scheduler required."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import numpy as np

import calm
from calm.project.batch import worker


def _search(*, weight=0.5, optimized=False):
    surfaces = []
    for element in ("cu", "ni"):
        material = calm.Material.from_ase(calm.tutorial_structure(element))
        if optimized:
            result = calm.optimize_bulk(
                material,
                potential=calm.Potential("ase", "EMT"),
                relax_cell=False,
                steps=50,
            )
            assert result.converged
            material = result.material
        surfaces.append(
            calm.generate_surfaces(
                material, miller=(1, 0, 0), layers=2, vacuum=8.0
            ).one()
        )
    return calm.search_interfaces(
        *surfaces,
        max_principal_strain=0.35,
        max_supercell_index=4,
        max_candidates=100,
        mismatch_weight=weight,
    )


def _contacts(interface, expected):
    atoms = interface.to_ase()
    a, b, c = atoms.cell.array
    normal = np.cross(a, b)
    normal /= np.linalg.norm(normal)
    height = c @ normal
    za = atoms.positions[interface.side_a_indices] @ normal
    zb = atoms.positions[interface.side_b_indices] @ normal
    assert atoms.pbc.all() and height > 0
    assert set(atoms.numbers[interface.side_a_indices]) == {29}
    assert set(atoms.numbers[interface.side_b_indices]) == {28}
    np.testing.assert_allclose(
        [zb.min() - za.max(), height + za.min() - zb.max()],
        expected,
        atol=1e-12,
        rtol=0,
    )
    np.testing.assert_allclose(
        height, np.ptp(za) + np.ptp(zb) + sum(expected), atol=1e-12, rtol=0
    )
    return float(height)


def notebook(root):
    from ase.io import read
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with patch.object(
        sqlite3, "connect", side_effect=AssertionError("Unexpected database access")
    ):
        search = _search()
        choice = next(
            i for i, c in enumerate(search) if c.buildable and not c.is_pareto
        )
        view = search.plot("pareto")
        try:
            view.select_point(*view.points[choice])
            selected = view.selected[view.selected_indices.index(choice)]
            assert selected.occurrence_id == search[choice].occurrence_id
            built = selected.build(gap=1.8)
            assert built.candidate.occurrence_id == selected.occurrence_id
            heights = [
                _contacts(built, (1.8, 1.8)),
                _contacts(selected.build(gap=1.8, periodic_gap=2.3), (1.8, 2.3)),
            ]
            path, metadata = calm.export(
                built, root / "chosen" / "POSCAR", metadata="json"
            )
            written = read(path, format="vasp")
            atoms = built.to_ase()
            np.testing.assert_allclose(
                written.cell.array, atoms.cell.array, atol=1e-12, rtol=0
            )
            (entry,) = json.loads(metadata.read_bytes())["members"]
            order = entry["output_to_source"]
            assert sorted(order) == list(range(len(atoms)))
            np.testing.assert_array_equal(written.numbers, atoms.numbers[order])
            np.testing.assert_allclose(
                written.positions, atoms.positions[order], atol=1e-12, rtol=0
            )
            assert entry["occurrence_id"] == selected.occurrence_id
        finally:
            plt.close(view.figure)
    return dict(
        candidates=len(search),
        position=choice,
        occurrence=selected.occurrence_id,
        heights_A=heights,
        output_bytes=path.stat().st_size + metadata.stat().st_size,
    )


def study(root):
    potential = calm.Potential("ase", "EMT")
    path = root / "project"
    searches = [_search(weight=w, optimized=True) for w in (0.1, 0.8)]
    with calm.open_project(path, potential=potential) as project:
        for name, result in zip(("first", "second"), searches, strict=True):
            project.save(result, name=name)
        first = project.candidates(search="first").page()[0]
        chosen = project.load(first)
        interface = chosen.build()
        settings = calm.RelaxSettings(fmax=0.03, steps=500)
        relaxed = project.calculate(
            interface, operation="relax_interface", settings=settings
        )
        assert relaxed.converged
        project.save(relaxed, name="relaxed")
        raw = project.calculate(relaxed.interface)
        convention = calm.EnergyConvention(
            "work_of_adhesion_relaxed_surfaces", n_interfaces=2
        )
        refs = calm.evaluate_reference_energies(
            relaxed,
            potential=potential,
            convention=convention,
            surface_relaxation=settings,
        )
        adhesion = calm.derive_interfacial_energy(raw, refs, convention=convention)
        project.save(adhesion, name="adhesion")
    with calm.open_project(path, read_only=True) as reader:
        summary = reader.summary()
        grouped = (
            reader.candidates()
            .where("miller_a", "==", (1, 0, 0))
            .where("strain", "<=", 0.05)
        )
        row = next(r for r in grouped.page() if r.scientific_id == chosen.scientific_id)
        exact = grouped.expand(row).page()
        assert {r.details["occurrence_id"] for r in exact} == {
            c.occurrence_id
            for search in searches
            for c in search
            if c.scientific_id == chosen.scientific_id
        }
        assert len(exact) == 2
        saved = reader.load("adhesion")
        lineage = reader.lineage("adhesion", direction="upstream")
        kinds = sorted({node["kind"] for node in lineage.nodes})
        events = reader.history("relaxed", direction="upstream")
        assert events and all(event["status"] == "completed" for event in events)
        assert {
            "material",
            "surface",
            "interface_candidate",
            "interface",
            "energy_result",
        } <= set(kinds)
        assert any("reference" in kind for kind in kinds)
        for target in (saved.energy.interface, saved.references.interface):
            assert target.scientific_id == relaxed.interface.scientific_id
            assert target.candidate.occurrence_id == chosen.occurrence_id
            assert target.candidate.rank == chosen.rank
            assert target.candidate.is_pareto == chosen.is_pareto
            assert target.candidate.origin == chosen.origin
        assert saved.energy.total_energy_eV == raw.total_energy_eV
        assert saved.convention == convention
        assert saved.n_interfaces == 2
        for side, recorded, expected in zip(
            ("a", "b"), saved.references.references, refs.references, strict=True
        ):
            assert recorded.side == side
            assert recorded.structure_fingerprint == expected.structure_fingerprint
            assert recorded.total_energy_eV == expected.total_energy_eV
            assert recorded.calculator_evidence == expected.calculator_evidence
            assert recorded.relaxation_settings == expected.relaxation_settings
            assert recorded.convergence_evidence == expected.convergence_evidence
            assert recorded.convergence_evidence["converged"]
        reference_energy = sum(r.total_energy_eV for r in refs.references)
        value = (reference_energy - raw.total_energy_eV) / (
            2 * relaxed.interface.area_A2
        )
        np.testing.assert_allclose(saved.value_eV_per_A2, value, atol=2e-14, rtol=0)
        reader.preview_cleanup()
    return dict(
        summary=summary,
        expanded=len(exact),
        kinds=kinds,
        adhesion_eV_A2=value,
        database_bytes=(path / "calm.sqlite").stat().st_size,
    )


def portable(root):
    search = _search()
    potential = calm.Potential("ase", "EMT")
    home = root / "project"
    remote = root / "worker"
    with calm.open_project(home, potential=potential) as project:
        for i, gap in enumerate((1.6, 1.7, 1.8)):
            project.save(search[0].build(gap=gap), name=f"built-{i}")
        rows = project.structures().order_by("gap_A").page()
        fixed = project.create_selection("ordered", [rows[2], rows[0], rows[1]])
        items = [project.load(r) for r in fixed.page()]
        plan = calm.prepare_batch(
            root / "plans",
            items,
            operation="relax_interface",
            settings=calm.RelaxSettings(fmax=0.05, steps=100),
            retention="trajectory",
            jobs=3,
            potential=potential,
        )
    shutil.copytree(plan.parent, remote)
    input_bytes = sum(p.stat().st_size for p in remote.iterdir())
    with patch.object(
        sqlite3,
        "connect",
        side_effect=AssertionError("Unexpected worker database access"),
    ):
        first = calm.run_job(remote, 0)
        with patch.object(
            worker, "run_one", side_effect=ValueError("Injected worker failure")
        ):
            failed = calm.run_job(remote, 1)
    outputs = root / "returned"
    outputs.mkdir()
    for report in (first, failed):
        shutil.copy2(report["path"], outputs)
    with calm.open_project(home) as project:
        report = project.collect_batch(plan, output_directory=outputs)
        assert report["counts"] == {"completed": 1, "failed": 1, "missing": 1}, report
        repeated = project.collect_batch(plan, output_directory=outputs)
        assert repeated["duplicates"] == 2
        original = project.load(project.results().page()[0])
        with original.retained.trajectory.open() as frames:
            terminal = frames[-1]
        retry = calm.restart_batch(plan, output_directory=outputs)
        assert [
            i["index"]
            for i in calm.batch_status(retry, output_directory=outputs)["items"]
        ] == [2]
        assert project.summary()["attempts"] == {"completed": 1, "failed": 1}
    # Move only the closed database. No trajectory path can be resolved here.
    remote.rename(root / "offline")
    laptop = root / "laptop"
    laptop.mkdir()
    db = laptop / "calm.sqlite"
    shutil.copy2(home / "calm.sqlite", db)
    with calm.open_project(laptop, read_only=True) as project:
        result = project.load(project.results().page()[0])
        assert result.converged and result.retained.trajectory.verify() == "missing"
        assert (
            result.terminal_interface.candidate.occurrence_id
            == items[0].candidate.occurrence_id
        )
        assert result.terminal_interface.settings.gap == items[0].settings.gap
        assert np.isfinite(result.retained.energy_eV)
        assert result.retained.energy_eV == terminal.get_potential_energy()
        atoms = result.terminal_interface.to_ase()
        np.testing.assert_array_equal(atoms.numbers, terminal.numbers)
        np.testing.assert_array_equal(atoms.pbc, terminal.pbc)
        np.testing.assert_array_equal(atoms.cell.array, terminal.cell.array)
        np.testing.assert_allclose(
            atoms.positions, terminal.positions, atol=1e-12, rtol=0
        )
        project.preview_cleanup()
    return dict(
        counts=report["counts"],
        inputs_bytes=input_bytes,
        worker_files=len(list(outputs.iterdir())),
        returned_bytes=sum(p.stat().st_size for p in outputs.iterdir()),
        database_bytes=db.stat().st_size,
    )


def main():
    if not __debug__:
        raise RuntimeError("Workflow checks require assertions enabled.")
    for workflow in (notebook, study, portable):
        with TemporaryDirectory(prefix="calm-p11-") as tmp:
            start = perf_counter()
            report = workflow(Path(tmp))
            print(
                json.dumps(
                    dict(
                        workflow=workflow.__name__,
                        seconds=perf_counter() - start,
                        **report,
                    )
                ),
                flush=True,
            )


if __name__ == "__main__":
    main()
