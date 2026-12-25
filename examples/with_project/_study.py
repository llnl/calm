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
JOINED_FMAX = 0.05  # eV/Å
# Run 05 to inspect the grid. Set USE_SCAN to True to use its minimum in 06–09.
USE_SCAN = False
SCAN = calm.StrainPartitionSettings(
    target_metric="total_energy_eV", alphas=(0.0, 0.25, 0.5, 0.75, 1.0),
)
REGISTRY = calm.RegistrySettings(steps=16, translation_step=0.08, seed=20260801)
BOUNDS = calm.SearchSettings(max_supercell_index=6, max_principal_strain=0.05,
                             max_atoms=48, max_candidates=None)
OUTPUT = Path(__file__).resolve().parent / "outputs"
START = "01_start_study.py"
SELECT = "02_reopen_and_select.py"
EXTEND = "03_add_orientations.py"
FRESH = f"Set OUTPUT in _study.py to a fresh directory and run\npython {START}"


def work_directory(title: str, *outputs: str) -> Path:
    """All nine scripts use the same directory. Keep completed outputs intact."""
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


def stage(name: str) -> str:
    """Keep the original names for the fixed route and separate the scanned results."""
    return f"scanned-{name}" if USE_SCAN else name


def refinement_directory(title: str, artifact: str | None) -> tuple[Path, Path]:
    folder = Path("scanned") if USE_SCAN else Path(".")
    root = work_directory(title) if artifact is None else work_directory(title, str(folder / artifact))
    print("Partition   " + ("scan minimum" if USE_SCAN else "fixed at the original build"))
    print(f"Output      {relpath(root / folder)}\n")
    return root, root / folder


PREREQUISITES = {
    START: ("100-110", "100-111"),
    SELECT: ("pick", "built"),
    EXTEND: ("110-110", "110-111"),
    "06_refine_registry.py": (stage("registry"), stage("refined")),
    "07_relax_interface.py": (stage("relaxation"), stage("relaxed")),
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
            output = root / "scanned" if USE_SCAN else root
            recover_registry = missing == [stage("refined")] and not (output / "registry/POSCAR").exists()
            can_resume = recover_registry or missing in ([stage("relaxed")], ["built"])
            if script not in (START, EXTEND) and len(missing) != len(expected) and not can_resume:
                recovery = FRESH
            raise SystemExit(f"Missing {', '.join(missing)}. {recovery}")


def preparation_names(project, saved):
    """Recognize only the tutorial inputs and controls, including stopped attempts."""
    settings = calm.BulkOptimizationSettings(relax_cell=False, steps=100)
    uid = project.potential.identity()["calculator_uid"]
    attempts = set()
    for event in project.history():
        name = event.get("requested_name")
        if (name not in ("cu-prep", "ni-prep") or event["operation"] != "optimize_bulk"
                or event["requested"].get("settings") != settings.to_dict()
                or event.get("calculator_evidence", event.get("calculator", {})).get("calculator_uid") != uid):
            raise SystemExit(f"Preserving unrelated study history. {FRESH}")
        source = calm.Material.from_ase(calm.tutorial_structure(name[:2]))
        try:
            expected = project.lineage(source).root_content_id
        except KeyError:
            raise SystemExit(f"Preserving unrelated bulk preparation. {FRESH}") from None
        if event["inputs"] != ({"role": "material", "ordinal": 0, "content_id": expected},):
            raise SystemExit(f"Preserving unrelated bulk preparation. {FRESH}")
        if event.get("saved_name") and event["saved_name"] != name:
            attempts.add(event["saved_name"])
    return saved - attempts


def partial_start(path: Path, potential: calm.Potential):
    """Recover the prepared tutorial bulks or restart a study with no completed pair."""
    try:
        with calm.open_project(path, potential=potential, read_only=True) as project:
            saved = set(project.names())
            saved = preparation_names(project, saved)
            if not saved:
                return None
            pairs = [pair for pair in PAIRS if pair[0] == CU100 and PAIRS[pair] in saved]
            preparation = {"cu-prep", "ni-prep"}
            if saved & preparation:
                # A managed run may stop between preparations or between searches.
                if saved in ({"cu-prep"}, preparation) or (
                    len(pairs) == 1 and saved == preparation | {PAIRS[pairs[0]]}
                ):
                    return None
                raise SystemExit(f"Preserving {path}. {FRESH}")
            # A pair-only study has no named preparation to verify or repeat.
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


def selected_build(project):
    built = project.load("built")
    if project.load("pick").one().occurrence_id != built.candidate.occurrence_id:
        raise SystemExit("The saved selection and initial geometry disagree.")
    return built


def check_alias(project, saved, expected):
    """Check the exact stored evidence as well as scientific geometry."""
    if project.lineage(expected).root_content_id != project.lineage(saved).root_content_id:
        raise SystemExit("Saved geometry or occurrence differs from the selected registry path. Check the study.")


def checked_scan(project, built):
    """Reopen the grid for the exact study build, settings and potential."""
    if "strain-scan" not in project.names():
        raise SystemExit("Missing complete strain-scan. Run python 05_scan_strain_partition.py")
    scan = project.load("strain-scan")
    if not isinstance(scan, calm.StrainPartitionScan):
        raise SystemExit("Expected a strain scan under strain-scan. Check the study.")
    if scan.objective != SCAN.target_metric:
        raise SystemExit(f"Preserving the saved {scan.objective} scan. {FRESH}")
    try:
        scan.require_source(
            built, settings=SCAN, calculator_uid=project.potential.identity()["calculator_uid"],
        )
        check_alias(project, "built", scan.source_interface)
        return scan
    except calm.UnsupportedOperationError as error:
        raise SystemExit(str(error)) from None


def registry_optimum(project):
    built = selected_build(project)
    try:
        source = checked_scan(project, built).require_best_interface() if USE_SCAN else built
        registry = project.load(stage("registry"))
        if not isinstance(registry, calm.RegistrySearchResult):
            raise SystemExit("Expected a registry search. Check the study.")
        registry.require_source(
            source, settings=REGISTRY, calculator_uid=project.potential.identity()["calculator_uid"],
        )
        check_alias(project, source, registry.source_interface)
        refined = registry.require_best_interface()
    except calm.UnsupportedOperationError as error:
        raise SystemExit(str(error)) from None
    check_alias(project, stage("refined"), refined)
    return refined


def joined_energy(project, *, fmax):
    """Use the converged lesson 07 state and one verified single-point energy."""
    refined = registry_optimum(project)
    relaxation = project.load(stage("relaxation"))
    if not isinstance(relaxation, calm.RelaxationResult):
        raise SystemExit("Expected a relaxation result. Check the study.")
    # A retry may use a larger step budget, with the same fixed-cell force target.
    fixed = calm.RelaxSettings(fmax=fmax, steps=relaxation.settings.steps, relax_cell=False)
    uid = project.potential.identity()["calculator_uid"]
    try:
        relaxation.require_source(refined, settings=fixed, calculator_uid=uid)
        check_alias(project, stage("refined"), relaxation.input_interface)
        relaxed = relaxation.require_converged()
    except calm.UnsupportedOperationError as error:
        raise SystemExit(str(error)) from None
    check_alias(project, stage("relaxed"), relaxed)
    if stage("raw") in project.names():
        check = project.check_reuse(relaxed, operation="evaluate_energy", name=stage("raw"))
        if check["decision"] != "verified":
            raise SystemExit(f"Cannot reuse raw ({check['decision']}): {check['reason']}. Check the study.")
        raw = project.load(stage("raw"))
    else:
        raw = project.calculate(relaxed, operation="evaluate_energy", name=stage("raw"), reuse=True)
    raw.require_source(relaxed, calculator_uid=uid)
    check_alias(project, stage("relaxed"), raw.interface)
    return relaxation, raw
