"""Add only the missing Cu(110) searches, including a completed empty result."""

import calm
from _study import (
    CU100, CU110, NI110, NI111, LAYERS, PAIRS, SELECT, START,
    check_sweep, checked_searches, require, work_directory,
)


def main() -> None:
    root = work_directory("03  Add missing Cu(110) searches")
    require(root, START, SELECT)
    with calm.open_project(root / "cu-ni.calm") as project:
        saved = set(project.names())
        existing = checked_searches(project, [pair for pair, name in PAIRS.items() if name in saved])
        missing = [hkl for hkl in (NI110, NI111) if (CU110, hkl) not in existing]
        if missing:
            # Reuse the prepared materials and the original bounds, without refitting.
            seed = existing[CU100, NI110]
            sweep = calm.search_orientations(
                seed.surface_a.material, seed.surface_b.material,
                millers_a=[CU110], millers_b=missing, layers=LAYERS, settings=seed.requested_settings,
            )
            check_sweep(sweep)
            for pair, search in sweep.searches.items():
                project.save(search, name=PAIRS[pair])
    noun = "search" if len(missing) == 1 else "searches"
    print(f"Added {len(missing)} {noun}")
    print(f"Reused {len(existing)} saved searches")
    print("Next   python 04_compare_saved_searches.py\n")


if __name__ == "__main__":
    main()
