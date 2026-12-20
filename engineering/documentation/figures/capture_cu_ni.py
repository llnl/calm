"""Extract the tutorial walk and compute three references on its relaxed target.

Run explicitly on a disposable lesson 03 project. Routine rendering reads
the small numerical record instead of opening a project or running EMT.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import ase
from ase import Atoms
import calm


def _geometry(atoms: Atoms) -> dict:
    """Keep the relaxed sites and periodic cell in Å, without calculator metadata."""
    return {
        "symbols": atoms.get_chemical_symbols(),
        "cell": atoms.cell.array.round(10).tolist(),
        "positions": atoms.positions.round(10).tolist(),
    }


def capture(project_path: Path) -> dict:
    with calm.open_project(project_path, read_only=True) as project:
        registry = project.load("registry")
        target = project.load("relaxation")
        adhesion = project.load("adhesion")

    if not target.converged or target.settings.relax_cell or len(registry.trace) != 16:
        raise ValueError("Expected the completed fixed-cell lesson 03 calculation.")
    start = registry.to_rows()[0]
    walk = [dict(q=start["translation"], density=start["objective_value"])]
    for step in registry.trace:
        if step.evaluation_status != "completed":
            raise ValueError("Incomplete registry evaluation.")
        draw = step.proposal.acceptance_uniform
        walk.append(
            dict(
                q=step.evaluated_translation,
                density=step.evaluated_score,
                accepted=step.accepted,
                draw=draw,
                current=step.current_translation,
                best=step.best_translation,
            )
        )

    potential = calm.Potential(family="ase", model="EMT")
    raw = calm.evaluate_energy(target.interface, potential=potential)
    references = {}
    reference_structures = {}
    for formula, controls in (
        ("interface_excess_strained_bulk", {}),
        ("work_of_separation_unrelaxed_surfaces", dict(reference_vacuum=8.0)),
        (
            "work_of_adhesion_relaxed_surfaces",
            dict(reference_vacuum=8.0, surface_relaxation=target.settings),
        ),
    ):
        convention = calm.EnergyConvention(formula=formula, n_interfaces=2)
        refs = calm.evaluate_reference_energies(
            target, convention=convention, potential=potential, **controls
        )
        if formula != adhesion.convention.formula:
            reference_structures[formula] = {
                ref.side: _geometry(ref.atoms) for ref in refs.references
            }
        result = calm.derive_interfacial_energy(raw, refs, convention=convention)
        if (
            formula == adhesion.convention.formula
            and abs(result.value_J_per_m2 - adhesion.value_J_per_m2) > 1e-8
        ):
            raise ValueError("Recomputed adhesion differs from the saved lesson.")
        references[formula] = dict(
            components_eV=dict(result.components), value_J_per_m2=result.value_J_per_m2
        )

    return dict(
        source="examples/with_project/03_refine_relax_evaluate.py",
        calculator="ASE EMT",
        ase=ase.__version__,
        seed=registry.settings.seed,
        translation_step=registry.settings.translation_step,
        temperature_eV_per_A2=registry.trace[0].temperature,
        area_A2=target.interface.area_A2,
        n_interfaces=2,
        walk_eV_per_A2=walk,
        references=references,
        reference_structures=reference_structures,
        before_relaxation=_geometry(registry.best_interface.to_ase()),
        relaxed_structures={
            "joined": _geometry(adhesion.energy.interface.to_ase()),
            **{ref.side: _geometry(ref.atoms) for ref in adhesion.references.references},
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = capture(args.project)
    args.output.write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
