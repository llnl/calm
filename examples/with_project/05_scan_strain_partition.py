"""Optionally compare five coherent strain partitions of the frozen Cu/Ni match."""

import calm
from _study import SCAN, SELECT, START, checked_scan, require, selected_build, work_directory


def main() -> None:
    root = work_directory("05  Scan the strain partition with EMT", "partition")
    require(root, START, SELECT)
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        built = selected_build(project)
        # Keep the occurrence, translation and both gaps. At α=0 Cu is
        # unstretched in plane and at α=1 Ni is unstretched in plane.
        # SCAN in _study.py ranks five fixed-composition samples by total energy.
        if "strain-scan" in project.names():
            checked_scan(project, built)
        scan = project.calculate(built, operation="scan_strain_partition", settings=SCAN,
                                 name="strain-scan", reuse=True)
        scan.require_source(built, settings=SCAN)
        if scan.status != "completed":
            attempt = next(event["saved_name"] for event in reversed(project.history(scan))
                           if event.get("requested_name") == "strain-scan")
            failed = [row for row in scan.to_rows() if row["status"] != "completed"]
            print(f"Saved {attempt} · {len(scan.points) - len(failed)}/{len(scan.points)} usable")
            for row in failed:
                print(f"α = {row['alpha']:g}   {row['failure']}")
            print("Retry with python 05_scan_strain_partition.py")
        best = scan.require_best_interface()
        rows = scan.to_rows()
        calm.export(rows, root / "partition/samples.csv")
        calm.export(best, root / "partition/POSCAR", metadata="json", track_in=project)

    print("α      Area (Å²)   Total energy (eV)")
    for point in scan.points:
        print(f"{point.alpha:.2f}   {point.area_A2:9.5f}   {point.total_energy_eV:17.6f}")
    print(f"Lowest sampled total energy at α = {best.alpha:g}. The original build stays at α = {built.alpha:g}.")
    print("This finite grid compares unrelaxed models. It does not predict equilibrium.")
    print("Set USE_SCAN = True in _study.py to use this minimum in 06–09.")
    print("Results   partition/samples.csv and partition/POSCAR\n")


if __name__ == "__main__":
    try:
        main()
    except (calm.ProjectPersistenceError, calm.UnsupportedOperationError) as error:
        raise SystemExit(f"{error} Check the scan and its settings before retrying 05.") from None
