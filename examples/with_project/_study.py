"""File guards and consistency checks shared by the Cu/Ni study."""

import argparse
from pathlib import Path
from shlex import quote

import calm


CU100, CU110, NI110, NI111 = (1, 0, 0), (1, 1, 0), (1, 1, 0), (1, 1, 1)
PAIRS = {
    (CU100, NI110): "100-110", (CU100, NI111): "100-111",
    (CU110, NI110): "110-110", (CU110, NI111): "110-111",
}
BOUNDS = calm.SearchSettings(max_supercell_index=6, max_principal_strain=0.05,
                             max_atoms=48, max_candidates=None)
DEFAULT = Path(__file__).resolve().parents[1] / "work/cu-ni-study"
START = "01_start_study.py"
SELECT = "02_reopen_and_select.py"
EXTEND = "03_add_orientations.py"


def work_directory(*outputs: str) -> Path:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", type=Path, default=DEFAULT)
    root = parser.parse_args().work_dir
    for name in outputs:
        if (root / name).exists():
            parser.error(f"Preserving {root / name}. To start a separate study, run\n"
                         f"python {START} --work-dir ../work/second-study")
    return root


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
    option = "" if root == DEFAULT else f" --work-dir {quote(str(root))}"
    fresh = f"Preserve this study. Start separately with\npython {START} --work-dir ../work/second-study"
    if not path.exists():
        raise SystemExit(f"Missing {path}. Start with\npython {START}{option}")
    try:
        with calm.open_project(path, read_only=True) as reader:
            saved = set(reader.names())
    except (FileNotFoundError, calm.ProjectPersistenceError) as error:
        raise SystemExit(f"{error}\n{fresh}") from None
    for script in scripts:
        expected = PREREQUISITES[script]
        missing = [name for name in expected if name not in saved]
        if missing:
            recovery = f"Run\npython {script}{option}"
            if script == START or (script != EXTEND and len(missing) != len(expected)):
                recovery = fresh
            raise SystemExit(f"Missing {', '.join(missing)}. {recovery}")


def check_sweep(sweep: calm.OrientationSweep) -> None:
    """An empty completed pair is evidence. An unresolved or capped pair is not."""
    print("Pair       Status      Admitted   Kept")
    for row in sweep.to_rows():
        print(f"{PAIRS[row['pair']]:10} {row['status']:11} {str(row['n_admitted']):>8} {str(row['n_retained']):>6}")
    sweep.require_complete()


def checked_searches(project, pairs):
    """Check saved cuts, bulk identity and bounds before extending or pooling."""
    searches = {}
    seed = project.load("100-110")
    if not isinstance(seed, calm.InterfaceSearchResult):
        raise SystemExit("Expected a Cu(100)/Ni(110) search under 100-110.")
    cu, ni = seed.surface_a.material, seed.surface_b.material
    if (cu.formula, ni.formula) != ("Cu", "Ni"):
        raise SystemExit("Expected Cu on side A and Ni on side B.")
    for pair in pairs:
        name = PAIRS[pair]
        search = seed if name == "100-110" else project.load(name)
        if not isinstance(search, calm.InterfaceSearchResult):
            raise SystemExit(f"{name} is not an interface search.")
        try:
            search.require_complete()
        except calm.UnsupportedOperationError as error:
            raise SystemExit(f"Saved search {name} is incomplete or truncated. {error}") from None
        if search.requested_settings != BOUNDS or search.settings != seed.settings:
            raise SystemExit(f"Incompatible search bounds for {name}. Check the study directory.")
        for bulk, hkl, surface in zip((cu, ni), pair, (search.surface_a, search.surface_b)):
            expected = calm.generate_surfaces(bulk, miller=hkl, layers=4).one(termination_shift=0)
            if surface.scientific_id != expected.scientific_id:
                raise SystemExit(f"Incompatible surface for {name}. Check the ordered Miller pair and shift.")
        searches[pair] = search
    return searches


def check_registry(project, refined, relaxation=None) -> None:
    """A registry shift changes the geometry while preserving the candidate occurrence."""
    row, = project.load("pick").page()
    occurrence = project.load(row).occurrence_id
    registry = project.load("registry")
    stages = [(registry.source_interface, project.load("built")), (registry.best_interface, refined)]
    if relaxation is not None:
        stages.extend([(refined, relaxation.input_interface), (relaxation.interface, project.load("relaxed"))])
    for expected, saved in stages:
        if (expected is None or expected.scientific_id != saved.scientific_id
                or expected.candidate.occurrence_id != occurrence or saved.candidate.occurrence_id != occurrence):
            raise SystemExit("Saved geometry or occurrence differs from the selected registry path. Check the study.")
