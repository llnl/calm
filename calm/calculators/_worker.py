"""Standalone local ASE worker. Runs with the selected prefix's Python -I."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import socket
import sys
from pathlib import Path

VERSION = 1
UNITS = {"energy": "eV", "forces": "eV/angstrom", "stress": "eV/angstrom^3"}


def runtime() -> dict:
    packages = {
        dist.name.lower(): dist.version
        for dist in importlib.metadata.distributions()
        if dist.name.lower()
        in {
            "ase",
            "numpy",
            "scipy",
            "mace-torch",
            "e3nn",
            "torch",
            "fairchem-core",
            "torchtnt",
            "chgnet",
            "sevenn",
            "nequip",
            "nequip-allegro",
            "lightning",
            "torch-geometric",
            "torch_geometric",
            "pymatgen",
            "pymatgen-core",
            "pymatgen_core",
            "matscipy",
            "tensorflow",
            "tf-keras",
            "tf_keras",
            "keras",
            "tensorpotential",
            "mattersim",
            "orb-models",
            "orb_models",
            "matgl",
            "upet",
            "metatrain",
            "metatomic-torch",
            "metatomic_torch",
            "metatomic-ase",
            "metatomic_ase",
            "metatensor-torch",
            "metatensor_torch",
            "vesin",
            "nequix",
            "jax",
            "jaxlib",
            "e3nn-jax",
            "e3nn_jax",
            "equinox",
            "jraph",
        }
    }
    if not {"numpy", "ase"} <= packages.keys():
        raise ImportError("The worker prefix requires ASE and NumPy.")
    return dict(
        python=platform.python_version(),
        platform=platform.platform(),
        machine=platform.machine(),
        packages=packages,
        adapter_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        protocol=VERSION,
    )


def digest(path: Path) -> str:
    """Hash exact local bytes, independent of their directory and display name."""
    checksum = hashlib.sha256()
    if path.is_dir():
        for item in sorted(path.rglob("*")):
            if item.is_symlink():
                raise ValueError("SavedModel must be self-contained without symlinks")
            if not item.is_dir():
                if not item.is_file():
                    raise ValueError("Expected regular SavedModel files")
                checksum.update(item.relative_to(path).as_posix().encode() + b"\0")
                checksum.update(bytes.fromhex(digest(item)))
        return checksum.hexdigest()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def torch_calculator(spec: dict, path: str):
    import torch

    device = spec["device"]
    if device == "mps" and not torch.backends.mps.is_available():
        raise RuntimeError("Requested MPS device unavailable")
    settings = spec["options"]["worker"]
    dtype = settings["dtype"]
    if spec["family"] == "nequip":
        from nequip.integrations.ase import NequIPCalculator

        # Frozen TorchScript modules inline the weights. Registration checks
        # the compiled artifact's embedded model_dtype before hashing it.
        calc = NequIPCalculator.from_compiled_model(
            path, device=device, chemical_species_to_atom_type_map=True
        )
        if calc.device.type != device:
            raise ValueError("Unexpected NequIP device")
        return calc
    if spec["family"] == "uma":
        from fairchem.core import FAIRChemCalculator
        from fairchem.core.units.mlip_unit import load_predict_unit

        # The path-only loader never resolves a model name or external references.
        predictor = load_predict_unit(
            path,
            device=device,
            inference_settings=settings["inference_settings"],
            atom_refs=None,
            form_elem_refs=None,
            workers=settings["workers"],
            seed=settings["seed"],
        )
        if (
            torch.device(predictor.device).type != device
            or predictor.inference_settings.base_precision_dtype != torch.float32
        ):
            raise ValueError("Expected CPU float32 FAIRChem prediction")
        if predictor.atom_refs or predictor.form_elem_refs:
            raise ValueError("Unexpected external FAIRChem references")
        calc = FAIRChemCalculator(predictor, task_name=settings["task"])
        model = predictor.model
    elif spec["family"] == "mace":
        from mace.calculators import MACECalculator

        # The published model stores doubles. Cast before transfer because
        # MPS cannot deserialize float64 tensors directly. Inference stays on MPS.
        source = (
            {"models": torch.load(path, map_location="cpu", weights_only=False).float()}
            if device == "mps"
            else {"model_paths": [path]}
        )
        calc = MACECalculator(
            **source,
            device=device,
            default_dtype=dtype,
            head=settings["head"],
        )
        if calc.head != settings["head"]:
            raise ValueError(f"Requested MACE head unavailable, got {calc.head!r}")
        model = calc.models[0]
    elif spec["family"] == "sevennet":
        from sevenn.calculator import SevenNetCalculator

        # The head names the training set a multi-task checkpoint answers for.
        # SevenNet only warns when a single-task file is given one, so
        # registration decides which files take a head.
        calc = SevenNetCalculator(
            model=path,
            file_type="checkpoint",
            device=device,
            modal=settings["head"],
        )
        model = calc.model
    elif spec["family"] == "mattersim":
        from mattersim.forcefield import MatterSimCalculator
        from mattersim.forcefield.potential import Potential as MatterSimPotential

        # Inference only: the optimizer state in a training checkpoint is not
        # loaded, so a resumed-training file cannot alter the evaluated model.
        potential = MatterSimPotential.from_checkpoint(
            load_path=path, device=device, load_training_state=False
        )
        calc = MatterSimCalculator(potential=potential, device=device, dtype=dtype)
        model = potential.model
    elif spec["family"] == "orb":
        from orb_models.forcefield import pretrained
        from orb_models.forcefield.inference.calculator import ORBCalculator

        # Every orb_v3 factory defaults weights_path to a public S3 URL. Pass the
        # verified local checkpoint explicitly so no factory can reach the network,
        # and name the architecture through the registered head.
        factory = getattr(pretrained, settings["head"], None)
        if factory is None:
            raise ValueError(f"Unknown Orb architecture {settings['head']!r}")
        # Orb defaults to precision="float32-high", which is inert on CPU but
        # selects reduced-precision matmul on an accelerator. Measured on one
        # MI300A against this prefix's own CPU run, the default moved the energy
        # of a 32-atom fcc cell by 2.9e-03 eV, inflated the stress trace by 3.8%,
        # and raised the maximum force on a perfect crystal from 1.5e-06 to
        # 1.3e-04 eV/angstrom where symmetry requires zero. Pin the highest mode
        # so one spec means one number on every device.
        model, adapter = factory(
            weights_path=path,
            device=device,
            compile=False,
            precision="float32-highest",
        )
        # Orb's default graph builder routes through nvalchemiops, whose warp
        # backend resolves a torch device by indexing its own CUDA device list.
        # ROCm reports device type "cuda" with that list empty, so the default
        # raises IndexError on AMD. knn_brute_force is pure torch; measured on
        # CPU it reproduces the default builder's energy to every printed digit,
        # so it changes the device the graph is built on, not the graph.
        edges = {}
        if device.startswith("cuda") and torch.version.hip is not None:
            edges["edge_method"] = "knn_brute_force"
        calc = ORBCalculator(model, adapter, device=device, **edges)
    elif spec["family"] == "matgl":
        import matgl
        from matgl.ext.ase import PESCalculator

        # load_model returns a CPU model and PESCalculator takes no device
        # argument, so the move has to happen here or the device is ignored.
        model = matgl.load_model(path).to(device)
        # CALM reports stress in eV/angstrom^3; matgl's calculator defaults to GPa.
        calc = PESCalculator(model, stress_unit="eV/A3")
    elif spec["family"] == "pet":
        from upet.ase import UPETCalculator

        # checkpoint_path never resolves a model name, so nothing is downloaded.
        # Forces and stress stay derivatives of the energy: the direct-prediction
        # heads are faster but do not conserve energy, which relaxation needs.
        calc = UPETCalculator(
            checkpoint_path=path, device=device, dtype=dtype, non_conservative=False
        )
        model = calc.calculator._model
    elif spec["family"] == "chgnet":
        from chgnet.model import CHGNet
        from chgnet.model.dynamics import CHGNetCalculator

        model = CHGNet.from_file(path, mlp_out_bias=False, version="0.3.0")
        calc = CHGNetCalculator(model=model, use_device=device)
    else:
        raise ValueError("Unsupported worker calculator")
    parameter = next(model.parameters())
    if parameter.device.type != device or parameter.dtype != getattr(torch, dtype):
        raise ValueError(
            f"Unexpected device or dtype: {parameter.device}, {parameter.dtype}"
        )
    return calc


def grace_calculator(path: str):
    import tensorflow as tf

    tf.config.set_visible_devices([], "GPU")
    if tf.config.get_visible_devices("GPU"):
        raise RuntimeError("GRACE worker requires CPU execution")
    from tensorpotential.calculator import TPCalculator

    calc = TPCalculator(model=path, enable_uq_if_available=False, mode="diverse")
    signatures = calc.models[0].signatures
    signature = signatures.get("compute") or signatures.get("serving_default")
    if signature is None or calc.dense_reshape:
        raise ValueError("Expected GRACE segment_sum SavedModel")
    types = {
        v.dtype.name
        for v in signature.structured_input_signature[1].values()
        if v.dtype.is_floating
    }
    if types != {"float64"}:
        raise ValueError(f"Expected float64 GRACE inputs, got {types}")
    from tensorpotential import constants

    # TPCalculator can populate ASE results with zeros for absent outputs.
    # Inspect its raw model outputs on every evaluation, before host caching.
    calc._calm_output_keys = {
        "energy": constants.PREDICT_TOTAL_ENERGY,
        "forces": constants.PREDICT_FORCES,
        "stress": constants.PREDICT_VIRIAL,
    }
    return calc


def nequix_calculator(path: str):
    import jax

    # Before any array exists: the published package pulls in a CUDA plugin.
    jax.config.update("jax_platforms", "cpu")
    if jax.default_backend() != "cpu":
        raise RuntimeError("Nequix worker requires CPU execution")
    from nequix.calculator import NequixCalculator

    # The JAX route reads the published .nqx file as it is. The PyTorch route
    # converts it, writes a copy beside it and chooses its own device.
    calc = NequixCalculator(model_path=path, backend="jax", use_kernel=False)
    types = {
        str(leaf.dtype)
        for leaf in jax.tree_util.tree_leaves(calc.model)
        if hasattr(leaf, "dtype") and leaf.dtype.kind == "f"
    }
    if types != {"float32"}:
        raise ValueError(f"Expected float32 Nequix weights, got {types}")
    return calc


def build(spec: dict, path: str | None):
    if spec["family"] == "ase" and spec["model"] == "EMT":
        from ase.calculators.emt import EMT

        return EMT()
    if path is None or digest(Path(path)) != spec["model"]:
        raise ValueError("Local checkpoint changed since registration")
    calculator = (
        grace_calculator(path)
        if spec["family"] == "grace"
        else nequix_calculator(path)
        if spec["family"] == "nequix"
        else torch_calculator(spec, path)
    )
    if digest(Path(path)) != spec["model"]:
        raise ValueError("Local checkpoint changed during construction")
    return calculator


def evaluate(calc, request: dict) -> dict:
    import numpy as np
    from ase import Atoms

    atoms = Atoms(**request["atoms"])
    # Never send constraints here. ASE applies them on the host.
    # Explicitly invalidate even after failures and for tag-only changes.
    calc.results = {}
    calc.atoms = None
    requested = request["properties"]
    if (
        hasattr(calc, "_calm_output_keys")
        and "stress" in requested
        and atoms.cell.rank != 3
    ):
        raise ValueError("stress requires a full-rank cell")
    for name in requested:
        calc.get_property(name, atoms)
    raw_keys = getattr(calc, "_calm_output_keys", None)
    available = set(UNITS)
    if raw_keys is not None:
        outputs = getattr(calc, "outputs", None)
        for name, key in raw_keys.items():
            if not outputs or any(output.get(key) is None for output in outputs):
                if name in requested:
                    raise ValueError(f"Missing raw GRACE {name} output")
                available.discard(name)
    return {
        key: np.asarray(value).tolist()
        for key, value in calc.results.items()
        if key in available and (key != "stress" or key in requested)
    }


def serve(channel: socket.socket) -> None:
    calc = None
    with channel.makefile("rb") as stream:
        for line in stream:
            try:
                request = json.loads(line)
                if request.pop("protocol") != VERSION:
                    raise ValueError("Incompatible worker protocol")
                if calc is None:
                    actual = runtime()
                    spec = request.get("spec")
                    if spec is None:
                        response = actual
                    else:
                        if actual != spec["options"]["worker"]["runtime"]:
                            raise ValueError(
                                "Worker runtime changed since registration"
                            )
                        calc = build(spec, request["checkpoint"])
                        response = {
                            "units": UNITS,
                            "properties": [
                                name
                                for name in UNITS
                                if name in calc.implemented_properties
                            ],
                        }
                else:
                    response = evaluate(calc, request)
                reply = json.dumps(
                    {"protocol": VERSION, "result": response}, allow_nan=False
                )
            except Exception as exc:
                reply = json.dumps(
                    {"protocol": VERSION, "error": f"{type(exc).__name__}: {exc}"}
                )
            channel.sendall(reply.encode() + b"\n")


if __name__ == "__main__":
    with socket.socket(fileno=int(sys.argv[1])) as connection:
        serve(connection)
