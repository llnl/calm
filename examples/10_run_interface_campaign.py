"""Run and reopen a snapshot dataset campaign on explicitly selected results."""

import argparse
from pathlib import Path

from calm import CampaignCase, CampaignSettings, DatasetSettings, open_project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="Snapshot project written by refine_relax_evaluate.py")
    parser.add_argument("output", type=Path, help="New output directory")
    args = parser.parse_args()
    if not args.project.is_dir():
        parser.error("run the Cu/Ni energetics tutorial first")
    args.output.mkdir()
    with open_project(args.project) as project:
        target = project.load("adhesion").energy.interface
        case = CampaignCase("cu-ni", target.surface_a, target.surface_b, initial_dataset_results=("adhesion",))
        campaign = project.create_campaign(name="adhesion-study", cases=(case,), settings=CampaignSettings(
            ("dataset",), dataset_source="explicit", dataset_settings=DatasetSettings("calm.thermodynamic.v1"),
            on_error="raise",
        ))
        result = campaign.run()
    with open_project(args.project) as project:
        reopened = project.load("adhesion-study").reports()[-1]
    if reopened.status != "completed" or reopened.to_rows() != result.to_rows():
        raise RuntimeError("campaign report did not round-trip")
    results_output = args.output / "campaign.csv"
    result.write_table(results_output)
    result.comparison().rank_by("dataset_n_items", ascending=False).write_table(args.output / "comparison.csv")
    reopened.cases[0].dataset.export(args.output / "dataset")


if __name__ == "__main__":
    main()
