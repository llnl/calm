"""Add only the missing Cu(110) searches, including a completed empty result."""

import calm
from _study import BOUNDS, CU110, NI110, NI111, EXTEND, LAYERS, SELECT, START, report, require, work_directory


def main() -> None:
    root = work_directory("03  Add missing Cu(110) searches")
    require(root, START, SELECT)
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        study = project.orientations("", layers=LAYERS, settings=BOUNDS)
        try:
            sweep = study.extend(millers_a=[CU110], millers_b=[NI110, NI111],
                                 shifts_a={CU110: 0}, shifts_b={NI110: 0, NI111: 0})
        except (ValueError, calm.UnsupportedOperationError) as error:
            raise SystemExit(f"{error} Check the original study settings.") from None
        report(sweep, EXTEND)
    added = len(sweep.searches) - len(sweep.reused_pairs)
    noun = "search" if added == 1 else "searches"
    print(f"Added {added} {noun}")
    print(sweep.summary())
    print("Next   python 04_compare_saved_searches.py\n")


if __name__ == "__main__":
    main()
