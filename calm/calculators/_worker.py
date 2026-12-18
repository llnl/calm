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
        in {"ase", "numpy", "scipy", "mace-torch", "e3nn", "torch", "matscipy"}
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
    if spec["family"] == "mace":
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
    else:
        raise ValueError("Unsupported worker calculator")
    parameter = next(model.parameters())
    if parameter.device.type != device or parameter.dtype != getattr(torch, dtype):
        raise ValueError(
            f"Unexpected device or dtype: {parameter.device}, {parameter.dtype}"
        )
    return calc


def build(spec: dict, path: str | None):
    if spec["family"] == "ase" and spec["model"] == "EMT":
        from ase.calculators.emt import EMT

        return EMT()
    if path is None or digest(Path(path)) != spec["model"]:
        raise ValueError("Local checkpoint changed since registration")
    calculator = torch_calculator(spec, path)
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
    for name in request["properties"]:
        calc.get_property(name, atoms)
    return {
        key: np.asarray(value).tolist()
        for key, value in calc.results.items()
        if key in UNITS and (key != "stress" or key in request["properties"])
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
