"""Compare a trusted direct ASE runtime with CALM and time uncached evaluations."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter

import numpy as np
from ase.build import bulk


def fixture():
    """Break symmetry to expose force order and stress sign errors."""
    atoms = bulk("Cu", "fcc", a=3.62, cubic=True)
    atoms[1].symbol = "Ni"
    cell = atoms.cell.array
    cell[0, 1] = 0.14
    cell[2, 0] = -0.07
    atoms.set_cell(cell, scale_atoms=True)
    atoms.positions[0] += [0.08, -0.05, 0.02]
    return atoms


def direct(args):
    if args.family == "ase":
        from ase.calculators.emt import EMT

        return EMT()
    if args.family == "grace":
        import tensorflow as tf

        tf.config.set_visible_devices([], "GPU")
        from tensorpotential.calculator import TPCalculator

        return TPCalculator(
            model=str(args.checkpoint), enable_uq_if_available=False, mode="diverse"
        )
    if args.family == "uma":
        from fairchem.core import FAIRChemCalculator

        return FAIRChemCalculator.from_model_checkpoint(
            str(args.checkpoint.expanduser().resolve(strict=True)),
            task_name="omat",
            device="cpu",
            inference_settings="single_point",
        )
    if args.family == "nequip":
        from nequip.integrations.ase import NequIPCalculator

        return NequIPCalculator.from_compiled_model(
            str(args.checkpoint), device=args.device
        )
    if args.family == "sevennet":
        from sevenn.calculator import SevenNetCalculator

        return SevenNetCalculator(
            model=str(args.checkpoint), device=args.device, modal=args.head
        )
    if args.family == "chgnet":
        from chgnet.model import CHGNet
        from chgnet.model.dynamics import CHGNetCalculator

        model = CHGNet.load(model_name="0.3.0", use_device=args.device)
        return CHGNetCalculator(model=model, use_device=args.device)
    if args.family == "mace":
        import torch
        from mace.calculators import MACECalculator

        model = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
        if args.dtype == "float32":
            model.float()
        return MACECalculator(
            models=model,
            default_dtype=args.dtype,
            device=args.device,
            head=args.head or "Default",
        )
    if args.family == "mattersim":
        from mattersim.forcefield import MatterSimCalculator
        from mattersim.forcefield.potential import Potential as MatterSimPotential

        potential = MatterSimPotential.from_checkpoint(
            load_path=str(args.checkpoint),
            device=args.device,
            load_training_state=False,
        )
        return MatterSimCalculator(
            potential=potential, device=args.device, dtype=args.dtype
        )
    if args.family == "orb":
        from orb_models.forcefield import pretrained
        from orb_models.forcefield.inference.calculator import ORBCalculator

        factory = getattr(pretrained, args.head or "", None)
        if factory is None:
            raise ValueError(f"Unknown Orb architecture {args.head!r}")
        import torch

        model, adapter = factory(
            weights_path=str(args.checkpoint),
            device=args.device,
            compile=False,
            # Match the worker: the default reduced-precision matmul mode is
            # inert on CPU but moves accelerator energies by ~3e-03 eV.
            precision="float32-highest",
        )
        edges = {}
        if args.device.startswith("cuda") and torch.version.hip is not None:
            # Orb's default graph builder indexes warp's CUDA device list, which
            # is empty under ROCm even though torch reports device type "cuda".
            edges["edge_method"] = "knn_brute_force"
        return ORBCalculator(model, adapter, device=args.device, **edges)
    if args.family == "matgl":
        import matgl
        from matgl.ext.ase import PESCalculator

        # load_model returns a CPU model and PESCalculator takes no device
        # argument, so without this move the oracle silently stays on CPU and
        # a GPU run compares an accelerator worker against a CPU reference.
        return PESCalculator(
            matgl.load_model(args.checkpoint).to(args.device), stress_unit="eV/A3"
        )
    if args.family == "nequix":
        import jax

        jax.config.update("jax_platforms", "cpu")
        from nequix.calculator import NequixCalculator

        return NequixCalculator(
            model_path=str(args.checkpoint), backend="jax", use_kernel=False
        )
    if args.family == "pet":
        from upet.ase import UPETCalculator

        return UPETCalculator(
            checkpoint_path=str(args.checkpoint), device=args.device, dtype=args.dtype
        )
    raise ValueError(args.family)


def evaluate(calc, atoms):
    atoms.calc = calc
    return dict(
        energy=float(atoms.get_potential_energy()), forces=atoms.get_forces().tolist()
    )


def stress_derivative(calc, atoms, dtype):
    """Compare all six ASE Voigt components with centered energy derivatives."""
    atoms.calc = calc
    observed = atoms.get_stress()
    delta = 1e-3 if dtype == "float32" else 1e-5
    expected = []
    for i, j in [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]:
        energies = []
        for h in (-delta, delta):
            # Symmetric strain: a one-sided shear also rotates the crystal, and a
            # model that is only approximately rotation invariant responds to that.
            strain = np.eye(3)
            strain[i, j] += h / 2
            strain[j, i] += h / 2
            trial = atoms.copy()
            trial.set_cell(atoms.cell @ strain, scale_atoms=True)
            trial.calc = calc
            energies.append(trial.get_potential_energy())
        expected.append((energies[1] - energies[0]) / (2 * delta * atoms.get_volume()))
    tolerance = 3e-4 if dtype == "float32" else 1e-6
    if max(abs(observed)) <= tolerance:
        raise ValueError("Fixture did not produce significant nonzero stress")
    np.testing.assert_allclose(observed, expected, atol=tolerance, rtol=0)
    return float(max(abs(observed - expected)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family")
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--dtype", default="float64")
    parser.add_argument("--head")
    parser.add_argument("--stress", action="store_true")
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="Seconds allowed for each worker exchange. Raise it when the "
        "worker prefix imports slowly, for example from a shared parallel "
        "filesystem: a slow import is not a failed one.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--adhesion", action="store_true")
    mode.add_argument(
        "--untrained",
        action="store_true",
        help="Check an untrained fixture without reporting predictions or timings",
    )
    parser.add_argument("--direct", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    atoms = fixture()
    if args.direct:
        result = evaluate(direct(args), atoms)
        if args.stress:
            result["stress"] = atoms.get_stress().tolist()
        print("DIRECT=" + json.dumps(result))
        return

    import calm

    start = perf_counter()
    potential = calm.Potential.isolated(
        args.family,
        prefix=args.prefix,
        checkpoint=args.checkpoint,
        device=args.device,
        dtype=args.dtype,
        head=args.head,
        timeout=args.timeout,
    )
    print(json.dumps(potential.to_spec(), sort_keys=True), flush=True)
    calc = potential.calculator()
    try:
        initial = evaluate(calc, atoms)
        cold = perf_counter() - start
        samples = []
        for _ in range(5):
            calc.reset()
            start = perf_counter()
            result = evaluate(calc, atoms)
            samples.append(perf_counter() - start)
            for key in result:
                np.testing.assert_allclose(result[key], initial[key], atol=2e-5, rtol=0)
        if args.stress:
            initial["stress"] = atoms.get_stress()
            print(
                "max stress error (eV/A^3)", stress_derivative(calc, atoms, args.dtype)
            )
    finally:
        calc.close()
    env = {**os.environ, "PYTORCH_ENABLE_MPS_FALLBACK": "0"}
    if args.family == "grace":
        env["TF_USE_LEGACY_KERAS"] = "1"
    elif args.family == "uma":
        env.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1")
    elif args.family in ("mattersim", "orb", "matgl", "pet"):
        env.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1")
    oracle = subprocess.run(
        [
            str(args.prefix / "bin/python"),
            "-I",
            "-B",
            __file__,
            *sys.argv[1:],
            "--direct",
        ],
        check=True,
        # The oracle re-runs this script inside the worker prefix, so it pays
        # the same import cost the worker channel just paid. One flag has to
        # cover both deadlines or raising the channel timeout changes nothing.
        timeout=args.timeout,
        text=True,
        stdout=subprocess.PIPE,
        env=env,
    )
    direct_result = json.loads(oracle.stdout.split("DIRECT=")[-1].splitlines()[0])
    single = calm.Material.from_ase(atoms).single_point(
        potential=potential, properties=tuple(initial)
    )["properties"]
    for key, expected in direct_result.items():
        for actual in (initial[key], single[key]):
            np.testing.assert_allclose(
                actual, expected, atol=2e-5 if args.dtype == "float32" else 1e-9, rtol=0
            )
    if args.untrained:
        print("Untrained fixture passed direct ASE and CALM integration checks.")
        return
    print(
        json.dumps(
            dict(
                energy_eV=initial["energy"],
                max_force_component_eV_A=float(np.abs(initial["forces"]).max()),
                cold_s=cold,
                warm_median_s=median(samples),
                warm_s=samples,
            )
        ),
        flush=True,
    )
    if args.adhesion:
        from engineering.qualification.mlip_adhesion import adhesion

        print("adhesion (eV/A^2)", adhesion(potential).value_eV_per_A2)


if __name__ == "__main__":
    main()
