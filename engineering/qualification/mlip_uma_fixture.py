"""Create a tiny random FAIRChem checkpoint for offline integration testing only.

Run with the UMA worker interpreter. The output has no trained parameters
and must never be used for materials predictions or performance comparisons.
"""

from __future__ import annotations

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New local test checkpoint path")
    args = parser.parse_args()

    import hydra
    import torch
    from fairchem.core.units.mlip_unit.api.inference import MLIPInferenceCheckpoint

    torch.manual_seed(1234)
    module = "fairchem.core.models.uma.escn_md."
    config = {
        "_target_": "fairchem.core.models.base.HydraModel",
        "backbone": {
            "model": module + "eSCNMDBackbone",
            "num_layers": 1,
            "sphere_channels": 16,
            "hidden_channels": 16,
            "edge_channels": 16,
            "num_distance_basis": 32,
            "dataset_mapping": {"omat": "omat"},
            "direct_forces": False,
            "regress_forces": True,
            "regress_stress": True,
            "otf_graph": True,
        },
        "pass_through_head_outputs": True,
        "heads": {"efs": {"module": module + "MLP_EFS_Head"}},
    }
    unit = "fairchem.core.units.mlip_unit.mlip_unit."
    tasks = [
        {
            "_target_": unit + "Task",
            "name": name,
            "property": name,
            "level": "atom" if name == "forces" else "system",
            "datasets": ["omat"],
            "out_spec": {
                "_target_": unit + "OutputSpec",
                "dim": dim,
                "dtype": "float32",
            },
            "normalizer": {
                "_target_": "fairchem.core.modules.normalization.normalizer.Normalizer",
                "rmsd": 1.0,
            },
        }
        for name, dim in [("energy", [1]), ("forces", [3]), ("stress", [1, 9])]
    ]
    model = hydra.utils.instantiate(config)
    ema = torch.optim.swa_utils.AveragedModel(model)
    checkpoint = MLIPInferenceCheckpoint(
        config, model.state_dict(), ema.state_dict(), tasks
    )
    with args.output.open("xb") as stream:
        torch.save(checkpoint, stream)
    print(f"Created untrained FAIRChem test fixture at {args.output}")


if __name__ == "__main__":
    main()
