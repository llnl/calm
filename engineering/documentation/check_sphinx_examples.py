"""Run every downloadable example in an empty directory."""

from hashlib import sha256
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from textwrap import dedent
from ase.io import read
import spglib

import calm


def check_comparison_restart(manual: Path, work: Path) -> None:
    """Reopen the saved comparison in a new interpreter using the tutorial block."""
    page = (manual / "source/compare.rst").read_text(encoding="utf-8")
    section = page.split(".. _sec-compare-reopen-a-saved-comparison:", 1)[1]
    block = re.search(r"^\.\. code-block:: python\n\n((?: +[^\n]*\n|\n)+)", section, re.M)
    if block is None:
        raise ValueError("Missing comparison restart example")
    code = dedent(block[1]).replace(
        "examples/recipes/outputs/compare-candidates/compare-candidates.calm",
        "my-candidate-comparison/compare-candidates.calm",
    )
    output = work / "my-candidate-comparison/outputs"
    poscar = output / "selected.vasp"
    (record,) = json.loads(poscar.with_suffix(".vasp.json").read_text())["members"]
    assert sha256(poscar.read_bytes()).hexdigest() == record["sha256"]
    subprocess.run(
        [
            sys.executable,
            "-c",
            code
            + f"\nassert selected.occurrence_id == {record['occurrence_id']!r}\nassert interface.n_atoms == 88",
        ],
        cwd=work,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    print("Saved comparison restart passed")


root = Path(__file__).resolve().parents[2] / "sphinx-manual"
for script in sorted((root / "examples").glob("*.py")):
    with tempfile.TemporaryDirectory() as work:
        shutil.copyfile(script, Path(work) / script.name)
        output = subprocess.check_output(
            [sys.executable, script.name], cwd=work, text=True
        )
        expected = script.with_suffix(".txt")
        if expected.exists():
            assert output == expected.read_text(), script
        if script.stem == "interface":
            structure = read(Path(work) / "POSCAR")
            assert len(structure) == 88 and structure.cell.volume > 0
        if script.stem == "adhesion":
            result = float(output.strip().splitlines()[-1])
            path = Path(work) / "my-cu-ni-calculation" / "refine-relax-evaluate.calm"
            with calm.open_project(path) as project:
                adhesion = project.load("adhesion")
            refs = adhesion.references.references
            assert sorted(ref.side for ref in refs) == ["a", "b"]
            assert adhesion.n_interfaces == 2
            separated = sum(ref.total_energy_eV for ref in refs)
            area = 3.52**2 / 2  # Unstretched Ni(100) primitive cell.
            work_eV = separated - adhesion.energy.total_energy_eV
            assert result == adhesion.value_J_per_m2
            assert math.isclose(result, work_eV * 16.02176634 / (2 * area),
                                rel_tol=0, abs_tol=1e-13), result
            if spglib.__version__ == "2.8.0":
                assert math.isclose(result, 2.0207, abs_tol=5e-5), result
        if script.stem == "compare":
            check_comparison_restart(root, Path(work))
        print(script.name, "passed")

# The Cu/Ni downloads share a study across processes. Run them in teaching order.
with tempfile.TemporaryDirectory() as work:
    runner = root.parent / "engineering/qualification/run_numbered_examples.py"
    subprocess.run([sys.executable, str(runner), "--passes", "1", "--work-root", work], check=True)
