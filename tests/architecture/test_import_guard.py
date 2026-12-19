"""Import guard tests.

Stage A contract: core imports must not import matplotlib.

This test passes whether or not matplotlib is installed; it only asserts that
calm core import does not eagerly load it.
"""

from __future__ import annotations

import subprocess
import sys


def test_import_calm_does_not_import_matplotlib() -> None:
    # A fresh interpreter checks the import without corrupting Matplotlib's
    # parent/submodule bindings in the shared pytest process.
    result = subprocess.run(
        [sys.executable, "-c", """
import sys
import calm
from calm.viz.pareto import plot_pareto_2d

loaded = sorted(n for n in sys.modules if n == 'matplotlib' or n.startswith('matplotlib.'))
assert not loaded, loaded
"""],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
