#!/usr/bin/env python3
"""Run canonical tutorials in isolated processes."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_EXAMPLES = REPO_ROOT / "examples"
TRACKS = {
    "in_memory": ("01_choose_surfaces", "02_choose_a_match", "03_build_and_export", "04_compare_orientations"),
    "with_project": ("01_start_study", "02_reopen_and_select", "03_add_orientations", "04_compare_saved_searches",
                     "05_scan_strain_partition", "06_refine_registry", "07_relax_interface",
                     "08_work_of_adhesion", "09_interfacial_energy"),
}


def _run(script: Path, *, cwd: Path, timeout: int) -> None:
    environment = os.environ.copy()
    environment.setdefault("MPLBACKEND", "Agg")
    completed = subprocess.run(
        [sys.executable, script.name],
        cwd=cwd,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    print(f"[{completed.returncode}] {script.name}")
    if completed.stdout:
        print(completed.stdout)
    if completed.returncode != 0:
        if completed.stderr:
            print(completed.stderr, file=sys.stderr)
        raise RuntimeError(f"numbered example failed: {script.name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--passes", type=int, default=2)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args(argv)
    if args.passes < 1:
        parser.error("--passes must be at least 1")

    work = args.work_root.resolve()
    work.mkdir(parents=True, exist_ok=True)
    for pass_number in range(1, args.passes + 1):
        root = work / f"pass-{pass_number}"
        root.mkdir()
        for folder, scripts in TRACKS.items():
            if folder == "with_project":
                study = root / folder
                study.mkdir()
                shutil.copyfile(SOURCE_EXAMPLES / folder / "_study.py", study / "_study.py")
            for name in scripts:
                script = SOURCE_EXAMPLES / folder / f"{name}.py"
                if folder == "in_memory":
                    # A single download must run without sibling files from the checkout.
                    isolated = root / "downloads" / name
                    isolated.mkdir(parents=True)
                    shutil.copyfile(script, isolated / script.name)
                    _run(script, cwd=isolated, timeout=args.timeout)
                else:
                    shutil.copyfile(script, study / script.name)
                    _run(study / script.name, cwd=study, timeout=args.timeout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
