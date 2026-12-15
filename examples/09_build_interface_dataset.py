"""Export an explicit learning dataset after the Cu/Ni energetics tutorial."""

import argparse
from pathlib import Path

from calm import DatasetFeature, DatasetSettings, DatasetSplitSettings, DatasetTarget, open_project
from calm.types import LearningSample


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="Snapshot project written by refine_relax_evaluate.py")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if not args.project.is_dir():
        parser.error("run the Cu/Ni energetics tutorial first")
    with open_project(args.project) as project:
        energy = project.load("adhesion")
        sample = LearningSample(project.load("relaxation"), energy.energy, energy)
        dataset = project.create_dataset("learning", [sample], settings=DatasetSettings(
            schema_version="calm.interface_learning.v1",
            features=(DatasetFeature("area", "thermodynamic.normalization_area_A2", units="angstrom^2"),),
            targets=(DatasetTarget("adhesion", "thermodynamic.value_J_per_m2", units="J/m^2"),),
            group_by=("lineage.prototype",),
            # One demonstration group cannot qualify a held-out partition.
            split=DatasetSplitSettings(train_fraction=1, validation_fraction=0, test_fraction=0),
        ))
    dataset.validate().raise_for_errors()
    dataset.validate_ml().raise_for_errors()
    dataset.export(args.output, include_structures=True)


if __name__ == "__main__":
    main()
