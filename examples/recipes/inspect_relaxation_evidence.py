"""Inspect a deliberately short fixed-cell ASE EMT relaxation attempt."""

from pathlib import Path
import sys

import calm

if __package__:
    from ._support import parse_args, prepare_directory
else:
    from _support import parse_args, prepare_directory


def run(work_dir: Path, *, reset: bool = False) -> None:
    root = prepare_directory(work_dir, reset=reset)
    output = root / "outputs"
    project_path = root / "attempt.calm"
    potential = calm.Potential(family="ase", model="EMT")
    surfaces = [
        calm.generate_surfaces(calm.tutorial_structure(name), miller=(1, 0, 0), layers=2).one()
        for name in ("cu", "ni")
    ]
    search = calm.search_interfaces(*surfaces, max_supercell_index=1)
    interface = search.require_best().build(alpha=0.4, gap=2.4, translation=(0.2, 0.35))
    # One step and a tight target intentionally demonstrate an unfinished run.
    result = calm.relax_interface(
        interface,
        potential=potential,
        settings=calm.RelaxSettings(fmax=1e-8, steps=1, relax_cell=False),
        retention="trajectory",
        trajectory=output / "attempt.traj",
    )
    with calm.open_project(project_path, potential=potential) as project:
        project.save(result, name="one-step")

    with calm.open_project(project_path, read_only=True) as reader:
        saved = reader.load("one-step")
        reference = saved.retained.trajectory
    verified = reference.verify()
    if verified != "match":
        raise RuntimeError(f"Recorded trajectory did not verify: {verified}")
    with reference.open() as frames:
        if sys.stdout.isatty():
            print(f"Verified {len(frames)} frames · last has {len(frames[-1])} atoms")
        else:
            print(f"Verified {len(frames)} frames · {len(frames[-1])} atoms in the last frame")

    if sys.stdout.isatty():
        print(f"\n{saved.status}   {saved.n_steps}/{saved.settings.steps} steps")
        print(f"  {saved.termination_reason}")
        print(f"Optimizer residual   {saved.optimizer_residual_eV_per_A:.6g} eV/Å")
        print(f"Target               {saved.settings.fmax:g} eV/Å")
    else:
        print(f"\n{saved.status}: {saved.termination_reason} "
              f"({saved.n_steps}/{saved.settings.steps} steps)")
        print(f"Terminal optimizer residual: {saved.optimizer_residual_eV_per_A:.6g} eV/Å "
              f"(target {saved.settings.fmax:g} eV/Å)")
    print(f"Converged interface available: {saved.interface is not None}")
    print(f"Terminal geometry: {saved.terminal_interface.n_atoms} atoms")


if __name__ == "__main__":
    args = parse_args("inspect-relaxation-evidence", __doc__)
    run(args.work_dir, reset=args.reset)
