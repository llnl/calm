"""Run every downloadable example in an empty directory."""

from hashlib import sha256
import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from textwrap import dedent
from ase.io import read


def check_comparison_restart(manual: Path, work: Path) -> None:
    """Reopen the saved comparison in a new interpreter using the tutorial block."""
    page = (manual / "source/compare.rst").read_text(encoding="utf-8")
    section = page.split(".. _sec-compare-reopen-a-saved-comparison:", 1)[1]
    block = re.search(r"^\.\. code-block:: python\n\n((?: +[^\n]*\n|\n)+)", section, re.M)
    if block is None:
        raise ValueError("Missing comparison restart example")
    code = dedent(block[1]).replace(
        "examples/work/compare-candidates/compare-candidates.calm",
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
        output = subprocess.check_output(
            [sys.executable, str(script)], cwd=work, text=True
        )
        expected = script.with_suffix(".txt")
        if expected.exists():
            assert output == expected.read_text(), script
        if script.stem == "interface":
            structure = read(Path(work) / "POSCAR")
            assert len(structure) == 88 and structure.cell.volume > 0
        if script.stem == "adhesion":
            # Same rounded EMT result checked by the canonical Cu/Ni tutorial.
            result = float(output.strip().splitlines()[-1])
            assert math.isclose(result, 2.0207, abs_tol=5e-5), result
        if script.stem == "compare":
            check_comparison_restart(root, Path(work))
        print(script.name, "passed")
