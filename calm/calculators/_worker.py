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
        if dist.name.lower() in {"ase", "numpy", "scipy"}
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


def build(spec: dict, path: str | None):
    if spec["family"] == "ase" and spec["model"] == "EMT":
        from ase.calculators.emt import EMT

        return EMT()
    raise ValueError("Unsupported worker calculator")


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
