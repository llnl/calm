"""File guards and consistency checks shared by the Cu/Ni study."""

from os.path import relpath
from pathlib import Path
import sys

import calm


CU100, CU110, NI110, NI111 = (1, 0, 0), (1, 1, 0), (1, 1, 0), (1, 1, 1)
PAIRS = {
    (CU100, NI110): "100-110", (CU100, NI111): "100-111",
    (CU110, NI110): "110-110", (CU110, NI111): "110-111",
}
LAYERS = 4
BOUNDS = calm.SearchSettings(max_supercell_index=6, max_principal_strain=0.05,
                             max_atoms=48, max_candidates=None)
OUTPUT = Path(__file__).resolve().parent / "outputs"
START = "01_start_study.py"
SELECT = "02_reopen_and_select.py"
EXTEND = "03_add_orientations.py"
FRESH = f"Set OUTPUT in _study.py to a fresh directory and run\npython {START}"


def work_directory(title: str, *outputs: str) -> Path:
    """All seven scripts use the same directory. Keep completed outputs intact."""
    if sys.argv[1:]:
        raise SystemExit("Set OUTPUT in _study.py and run each lesson without arguments.")
    if OUTPUT.exists() and not OUTPUT.is_dir():
        raise SystemExit(f"Expected a directory at {OUTPUT}. Set OUTPUT in _study.py.")
    for name in outputs:
        if (OUTPUT / name).exists():
            raise SystemExit(f"Preserving {OUTPUT / name}. {FRESH}")
    print(title)
    print(f"    Study   {relpath(OUTPUT / 'cu-ni.calm')}\n", flush=True)
    return OUTPUT


PREREQUISITES = {
    START: ("100-110", "100-111"),
    SELECT: ("pick", "built"),
    EXTEND: ("110-110", "110-111"),
    "05_refine_registry.py": ("registry", "refined"),
    "06_relax_interface.py": ("relaxation", "relaxed"),
}


def require(root: Path, *scripts: str) -> None:
    """Check prerequisites without creating a project or guessing which search to use."""
    path = root / "cu-ni.calm"
    if not path.exists():
        raise SystemExit(f"Missing {path}. Start with\npython {START}")
    try:
        with calm.open_project(path, read_only=True) as reader:
            saved = set(reader.names())
    except (FileNotFoundError, calm.ProjectPersistenceError) as error:
        raise SystemExit(f"{error}\n{FRESH}") from None
    for script in scripts:
        expected = PREREQUISITES[script]
        missing = [name for name in expected if name not in saved]
        if missing:
            recovery = f"Run\npython {script}"
            if script not in (START, EXTEND) and len(missing) != len(expected):
                recovery = FRESH
            raise SystemExit(f"Missing {', '.join(missing)}. {recovery}")


def partial_start(path: Path, potential: calm.Potential):
    """Recover the prepared tutorial bulks or restart a study with no completed pair."""
    try:
        with calm.open_project(path, potential=potential, read_only=True) as project:
            saved = set(project.names())
            if not saved and not project.history():
                return None
            pairs = [pair for pair in PAIRS if pair[0] == CU100 and PAIRS[pair] in saved]
            if len(saved) != 1 or len(pairs) != 1:
                raise SystemExit(f"Preserving {path}. {FRESH}")
            seed = project.load(PAIRS[pairs[0]])
            if not isinstance(seed, calm.InterfaceSearchResult):
                raise SystemExit(f"Preserving {path}. {FRESH}")
    except (FileNotFoundError, calm.ProjectPersistenceError) as error:
        raise SystemExit(f"Preserving {path}. {error}\n{FRESH}") from None
    for side, surface in (("cu", seed.surface_a), ("ni", seed.surface_b)):
        bulk = surface.material
        source = calm.Material.from_ase(calm.tutorial_structure(side))
        if (bulk.input_material is None or bulk.input_material.scientific_id != source.scientific_id
                or not bulk.optimization or bulk.optimization["settings"]["relax_cell"]):
            raise SystemExit(f"Preserving {path}. Expected the fixed-cell tutorial bulks. {FRESH}")
    return pairs[0], seed


def report(sweep: calm.OrientationSweep, retry: str) -> None:
    """Show which searches were saved and how to recover a partial study."""
    print("Pair       Status      Admitted   Kept")
    rows = sweep.to_rows()
    for row in rows:
        admitted = "?" if row["n_admitted"] is None else row["n_admitted"]
        kept = "?" if row["n_retained"] is None else row["n_retained"]
        print(f"{PAIRS[row['pair']]:10} {row['status']:11} {admitted:>8} {kept:>6}")
        if row["error"]:
            print(f"  {row['error']}")
    try:
        sweep.require_complete()
    except calm.UnsupportedOperationError as error:
        added = sum(row["status"] in ("complete", "empty") for row in rows) - len(sweep.reused_pairs)
        if any(row["status"] == "truncated" for row in rows):
            recovery = f"Choose a sufficient retention cap for the whole study. {FRESH}"
        else:
            recovery = f"Correct the unresolved inputs and retry with unchanged bounds.\npython {retry}"
        raise SystemExit(f"{error}\nComplete searches saved in this run: {added}.\n{recovery}") from None


def check_registry(project, refined, relaxation=None) -> None:
    """A registry shift changes the geometry while preserving the candidate occurrence."""
    built = project.load("built")
    occurrence = project.load("pick").one().occurrence_id
    registry = project.load("registry")
    try:
        registry.require_source(built)
        if relaxation is not None:
            relaxation.require_source(refined)
    except calm.UnsupportedOperationError as error:
        raise SystemExit(str(error)) from None
    stages = [(registry.require_best_interface(), "refined")]
    if relaxation is not None:
        stages.append((relaxation.require_converged(), "relaxed"))
    for expected, name in stages:
        if (expected.candidate.occurrence_id != occurrence or
                project.lineage(expected).root_content_id != project.lineage(name).root_content_id):
            raise SystemExit("Saved geometry or occurrence differs from the selected registry path. Check the study.")
