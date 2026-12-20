#!/usr/bin/env python3
"""Run canonical tutorials in isolated processes."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_EXAMPLES = REPO_ROOT / "examples" / "with_project"
TUTORIALS = ("first_interface", "compare_candidates", "refine_relax_evaluate")


def _run(script: Path, *, cwd: Path, timeout: int, args: tuple[str, ...] = ()) -> None:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(REPO_ROOT), environment.get("PYTHONPATH", "")) if part
    )
    environment.setdefault("MPLBACKEND", "Agg")
    completed = subprocess.run(
        [sys.executable, str(script), *args],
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
        for step, name in enumerate(TUTORIALS, start=1):
            _run(SOURCE_EXAMPLES / f"{step:02}_{name}.py", cwd=root, timeout=args.timeout,
                 args=("--work-dir", str(root / name)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
