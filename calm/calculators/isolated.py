"""Process-local registration and bounded JSON transport for trusted ASE workers."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
from zipfile import ZipFile
import socket
import subprocess
import time
import weakref

from . import _worker
from .exceptions import (
    CalculatorBuildError,
    CalculatorExecutionError,
    CalculatorSpecError,
)
from .spec import CalculatorSpec


@dataclass(frozen=True)
class _Binding:
    python: Path
    checkpoint: Path | None
    timeout: float


# A persisted declaration cannot authorize execution of a path. Re-register
# local resources after restarting Python. Never cache calculators here.
_bindings: dict[str, _Binding] = {}


class _Channel:
    def __init__(self, binding: _Binding, *, family: str):
        self.timeout = binding.timeout
        env = {**os.environ, "PYTORCH_ENABLE_MPS_FALLBACK": "0"}
        if family == "grace":
            # TensorPotential requires tf-keras before TensorFlow initializes.
            env["TF_USE_LEGACY_KERAS"] = "1"
        elif family == "uma":
            env.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1")
        elif family in ("mattersim", "orb", "matgl", "pet"):
            # Loading is path-only, so no download should occur. Enforce that.
            # MatGL and MatterSim resolve their caches from HOME alone and
            # honour no cache variable, and MatGL creates its cache directory
            # on import, so HOME must point somewhere writable. The worker
            # guide says so; CALM does not rewrite HOME for the caller.
            env.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1")
        self.socket, child = socket.socketpair()
        with child:
            try:
                self.process = subprocess.Popen(
                    [
                        str(binding.python),
                        "-I",
                        "-B",
                        _worker.__file__,
                        str(child.fileno()),
                    ],
                    pass_fds=(child.fileno(),),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    env=env,
                )
            except OSError as exc:
                self.socket.close()
                raise CalculatorBuildError(f"Cannot launch worker: {exc}") from exc

    def close(self):
        self.socket.close()
        try:
            self.process.wait(timeout=0.3)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def request(self, **payload) -> dict:
        deadline = time.monotonic() + self.timeout
        try:
            message = json.dumps(
                dict(protocol=_worker.VERSION, **payload), allow_nan=False
            )
            self.socket.settimeout(self.timeout)
            self.socket.sendall(message.encode() + b"\n")
            data = bytearray()
            while not data.endswith(b"\n"):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("deadline exceeded")
                self.socket.settimeout(remaining)
                chunk = self.socket.recv(65536)
                if not chunk or len(data) + len(chunk) > 128 * 1024 * 1024:
                    raise ValueError("worker exited or response exceeds 128 MiB")
                data.extend(chunk)
            response = json.loads(data)
            if (
                not isinstance(response, dict)
                or response.get("protocol") != _worker.VERSION
            ):
                raise ValueError("incompatible protocol")
            if "error" in response:
                raise CalculatorExecutionError(response["error"])
            if not isinstance(response.get("result"), dict):
                raise ValueError("invalid response")
            return response["result"]
        except (ValueError, OSError) as exc:
            self.close()
            raise CalculatorExecutionError(
                f"Worker transport {type(exc).__name__}: {exc}"
            ) from exc

        except CalculatorExecutionError:
            # A complete error reply consumed the request.
            raise
        except BaseException:
            # Never let a retry consume an interrupted exchange's reply.
            self.close()
            raise


_OMNI_TASKS = (
    "mpa",
    "omat24",
    "matpes_pbe",
    "matpes_r2scan",
    "mp_r2scan",
    "oc20",
    "oc22",
    "odac23",
    "omol25_low",
    "omol25_high",
    "spice",
    "qcml",
    "pet_mad",
)
# Published SevenNet files by content: the model, and the heads it takes.
_SEVENNET = {
    "7052cb42b7b3be42b40b97fa0d21077a48c54b5548948fc4dcf346629f813c36": (
        "7net-0_11Jul2024",
        (),
    ),
    "a7ff190d41efe5b8317a03d20a468e4036a1a3e64e0b14fdbab64ac3f4bfc09d": (
        "7net-l3i5",
        (),
    ),
    "ca81bd3aac9fc2696c93dd386615f5a0fe41b92ab9ed7f69fa9526baaa9bab64": (
        "7net-omni",
        _OMNI_TASKS,
    ),
    "771543388f360d2762e09f62de685bfb85e9f637a06575f2545f03974d6f0522": (
        "7net-omni-i12",
        _OMNI_TASKS,
    ),
}


def register(prefix, family, checkpoint, device, dtype, head, timeout):
    """Probe one prefix without importing its providers into CALM."""
    from .potential import Potential

    if not math.isfinite(timeout) or timeout <= 0:
        raise CalculatorSpecError("timeout must be finite and positive")
    path = None
    if family == "ase":
        if (checkpoint, device, dtype, head) != (None, "cpu", "float64", None):
            raise CalculatorSpecError(
                "The ASE worker requires EMT on cpu with float64."
            )
        model, serialization, task = "EMT", "builtin", "EMT"
    elif family == "grace":
        if (device, dtype, head) != ("cpu", "float64", None):
            raise CalculatorSpecError("GRACE requires cpu, float64 and no head.")
        if (
            checkpoint is None
            or not (Path(checkpoint).expanduser() / "saved_model.pb").is_file()
        ):
            raise CalculatorSpecError("Supply a local TensorFlow SavedModel directory.")
        path = Path(checkpoint).expanduser().resolve(strict=True)
        model, serialization, task = (
            _worker.digest(path),
            "tf-saved-model",
            "segment_sum",
        )
    elif family == "uma":
        if (device, dtype, head) != ("cpu", "float32", None):
            raise CalculatorSpecError("UMA omat requires cpu, float32 and no head.")
        if checkpoint is None or not Path(checkpoint).expanduser().is_file():
            raise CalculatorSpecError("Supply a trusted local FAIRChem inference file.")
        path = Path(checkpoint).expanduser().resolve(strict=True)
        model, serialization, task = _worker.digest(path), "fairchem-inference", "omat"
    elif family == "nequip":
        # cpu and cuda. ROCm presents AMD GPUs through torch.cuda. Unlike the
        # other families the artifact here is compiled, and nequip bakes the
        # target device into it: a file built for one device is a different
        # artifact from one built for another. Its embedded metadata records
        # model_dtype, r_max, num_types and type_names but NOT the device, so
        # this check cannot confirm the pairing from the file. The two builds
        # hash differently, so they are distinct identities, and the worker
        # verifies the loaded calculator's device after construction; supply
        # the artifact compiled for the device being requested.
        if (
            device not in ("cpu", "cuda")
            or dtype not in ("float32", "float64")
            or head is not None
        ):
            raise CalculatorSpecError(
                "NequIP requires cpu or cuda, a compiled model dtype and no head."
            )
        if not checkpoint or not str(checkpoint).endswith(".nequip.pth"):
            raise CalculatorSpecError(
                "Supply a TorchScript .nequip.pth file compiled for this device."
            )
        path = Path(checkpoint).expanduser().resolve(strict=True)
        from ase.data import atomic_numbers

        with ZipFile(path) as archive:
            keys = [
                key for key in archive.namelist() if key.endswith("/extra/model_dtype")
            ]
            if len(keys) != 1 or archive.read(keys[0]) != dtype.encode():
                raise CalculatorSpecError(
                    "Compiled NequIP model_dtype does not match dtype"
                )
            symbols = (
                archive.read(keys[0].removesuffix("model_dtype") + "type_names")
                .decode()
                .split()
            )
            if (
                not symbols
                or len(symbols) != len(set(symbols))
                or not all(atomic_numbers.get(symbol) for symbol in symbols)
            ):
                raise CalculatorSpecError(
                    "Expected unique element symbols as NequIP types."
                )
        model, serialization, task = _worker.digest(path), "nequip-torchscript", "ase"
    elif family in ("mace", "chgnet", "sevennet"):
        # cpu, mps and cuda. ROCm presents AMD GPUs through torch.cuda, so one
        # device string covers both vendors. The worker already constructs these
        # three with the device it is handed and then checks that the loaded
        # parameters landed on it, so admitting the name is the whole change;
        # _worker.py is untouched and adapter_sha256 is unaffected.
        if device not in ("cpu", "mps", "cuda") or dtype not in (
            "float32",
            "float64",
        ):
            raise CalculatorSpecError(
                f"{family} requires cpu, mps or cuda with float32 or float64."
            )
        if device == "mps" and dtype != "float32":
            raise CalculatorSpecError("MPS requires float32")
        if checkpoint is None or not Path(checkpoint).expanduser().is_file():
            raise CalculatorSpecError(
                "Supply an existing trusted local checkpoint file."
            )
        path = Path(checkpoint).expanduser().resolve(strict=True)
        model = _worker.digest(path)
        if family == "sevennet":
            if model not in _SEVENNET:
                raise CalculatorSpecError(
                    "Expected SevenNet-0 dated 11Jul2024, SevenNet-l3i5, "
                    "SevenNet-Omni or SevenNet-Omni-i12"
                )
            task, tasks = _SEVENNET[model]
            if dtype != "float32":
                raise CalculatorSpecError("SevenNet requires float32.")
            if not tasks and head is not None:
                raise CalculatorSpecError(f"{task} requires float32 and no head.")
            if tasks and head not in tasks:
                raise CalculatorSpecError(
                    f"{task} needs a head naming its training set: {', '.join(tasks)}"
                )
            serialization = "sevenn-checkpoint"
        elif family == "chgnet":
            if (
                model
                != "d14ab7c0f093efe64b60a7bcd540bca10e74fb7f46c86108a079af60524659d1"
            ):
                raise CalculatorSpecError(
                    "Expected the packaged CHGNet 0.3.0 checkpoint"
                )
            if dtype != "float32" or head is not None:
                raise CalculatorSpecError("CHGNet requires float32 and no head.")
            serialization, task = "chgnet-0.3.0", "efsm"
        else:
            serialization, task = "mace-model", "energy"
            if head is None:
                head = "Default"
            if not isinstance(head, str) or not head.strip():
                raise CalculatorSpecError("Provide a nonempty head name.")
    elif family == "nequix":
        if (device, dtype, head) != ("cpu", "float32", None):
            raise CalculatorSpecError("Nequix requires cpu, float32 and no head.")
        if (
            checkpoint is None
            or not str(checkpoint).endswith(".nqx")
            or not Path(checkpoint).expanduser().is_file()
        ):
            raise CalculatorSpecError("Supply a trusted local Nequix .nqx file.")
        path = Path(checkpoint).expanduser().resolve(strict=True)
        model, serialization, task = _worker.digest(path), "nequix-equinox", "energy"
    elif family == "pet":
        # cpu only until an accelerator run passes: on "cuda" the neighbour list
        # goes through warp, which does not see AMD GPUs.
        if device != "cpu" or dtype not in ("float32", "float64"):
            raise CalculatorSpecError("PET requires cpu with float32 or float64.")
        if head is not None:
            raise CalculatorSpecError("PET takes no head.")
        if checkpoint is None or not Path(checkpoint).expanduser().is_file():
            raise CalculatorSpecError("Supply a trusted local PET .ckpt file.")
        path = Path(checkpoint).expanduser().resolve(strict=True)
        # upet reads the model, size and version from the published file name.
        if not re.fullmatch(r"pet-[a-z]+-[a-z]+-v\d+\.\d+\.\d+\.ckpt", path.name):
            raise CalculatorSpecError(
                "Keep the published PET file name, for example "
                "'pet-mad-s-v2.0.0.ckpt'."
            )
        model = _worker.digest(path)
        serialization, task = "metatrain-checkpoint", "energy"
    elif family in ("mattersim", "orb", "matgl"):
        # cpu and cuda only. ROCm presents AMD GPUs through torch.cuda, so one
        # device string covers both vendors. MPS is unqualified for these three.
        if device not in ("cpu", "cuda"):
            raise CalculatorSpecError(
                f"{family} requires cpu or cuda. MPS is not qualified for this "
                "family. ROCm builds use the cuda device type."
            )
        if checkpoint is None:
            raise CalculatorSpecError("Supply a trusted local checkpoint.")
        source = Path(checkpoint).expanduser()
        if family == "matgl":
            # matgl.load_model reads a model directory, not a single file.
            if not source.is_dir():
                raise CalculatorSpecError(
                    "Supply a local MatGL model directory, not a file."
                )
        elif not source.is_file():
            raise CalculatorSpecError(
                "Supply an existing trusted local checkpoint file."
            )
        path = source.resolve(strict=True)
        model = _worker.digest(path)
        if family == "mattersim":
            if dtype not in ("float32", "float64") or head is not None:
                raise CalculatorSpecError(
                    "MatterSim requires float32 or float64 and no head."
                )
            serialization, task = "mattersim-checkpoint", "m3gnet"
        elif family == "orb":
            if dtype != "float32":
                raise CalculatorSpecError("Orb inference requires float32.")
            if not isinstance(head, str) or not head.startswith("orb_"):
                raise CalculatorSpecError(
                    "Name the Orb architecture through head, for example "
                    "'orb_v3_conservative_inf_omat'."
                )
            serialization, task = "orb-checkpoint", head
        else:
            if dtype != "float32" or head is not None:
                raise CalculatorSpecError("MatGL requires float32 and no head.")
            serialization, task = "matgl-model", "pes"
    else:
        raise CalculatorSpecError(f"Unsupported worker family {family!r}")
    binding = _Binding(
        Path(prefix).expanduser().absolute() / "bin/python", path, timeout
    )
    channel = _Channel(binding, family=family)
    try:
        runtime = channel.request()
    finally:
        channel.close()
    package = {
        "chgnet": "chgnet",
        "sevennet": "sevenn",
        "nequip": "nequip",
        "mace": "mace-torch",
        "grace": "tensorpotential",
        "uma": "fairchem-core",
        "ase": "ase",
        "mattersim": "mattersim",
        "orb": "orb-models",
        "matgl": "matgl",
        "pet": "upet",
        "nequix": "nequix",
    }[family]
    if package not in runtime["packages"]:
        raise CalculatorBuildError(f"Missing {package} in worker prefix")
    worker = dict(
        runtime=runtime, dtype=dtype, format=serialization, task=task, head=head
    )
    if family == "grace":
        worker["tf_use_legacy_keras"] = True
    elif family == "uma":
        worker.update(
            inference_settings="single_point",
            workers=1,
            seed=41,
            external_references=False,
        )
    potential = Potential(family, model, device=device, options={"worker": worker})
    object.__setattr__(potential, "_binding", binding)
    _bindings[potential.fingerprint()] = binding
    return potential


class _Worker:
    """Marker for a runtime that verified the content-addressed checkpoint."""


def is_worker(calculator) -> bool:
    return isinstance(calculator, _Worker)


def create(spec: CalculatorSpec, binding: _Binding | None = None):
    """Build a persistent ASE calculator only for a locally registered spec."""
    import numpy as np
    from ase.calculators.calculator import Calculator, all_changes

    binding = binding or _bindings.get(spec.fingerprint())
    if binding is None:
        raise CalculatorBuildError(
            "Register this worker locally with Potential.isolated()."
        )

    class WorkerCalculator(Calculator, _Worker):
        calm_release_method = "close"

        @property
        def calm_spec(self) -> CalculatorSpec:
            return spec

        def __init__(self):
            super().__init__()
            self.channel = _Channel(binding, family=spec.family)
            self._release = weakref.finalize(self, self.channel.close)
            try:
                details = self.channel.request(
                    spec=spec.to_dict(),
                    checkpoint=str(binding.checkpoint) if binding.checkpoint else None,
                )
                if details["units"] != _worker.UNITS:
                    raise CalculatorBuildError("Incompatible worker units")
                self.implemented_properties = details["properties"]
            except BaseException:
                self.close()
                raise

        def close(self):
            self._release()

        def _validate_info(self, atoms):
            if spec.family == "uma":
                for key in ("charge", "spin"):
                    if atoms.info.get(key, 0) != 0:
                        raise CalculatorExecutionError(f"UMA omat requires zero {key}")

        def check_state(self, atoms, tol=1e-15):
            # ASE does not invalidate cached properties on atoms.info changes.
            self._validate_info(atoms)
            return super().check_state(atoms, tol=tol)

        def calculate(
            self, atoms=None, properties=("energy",), system_changes=all_changes
        ):
            super().calculate(atoms, properties, system_changes)
            self.results = {}
            atoms = self.atoms
            self._validate_info(atoms)
            if (atoms.numbers < 1).any():
                raise CalculatorExecutionError("Atomic numbers must be 1 or more")
            if not (
                np.isfinite(atoms.positions).all()
                and np.isfinite(atoms.cell.array).all()
            ):
                raise CalculatorExecutionError("Positions and cell must be finite")
            if (
                spec.family != "ase"
                and "stress" in properties
                and atoms.cell.rank != 3
            ):
                raise CalculatorExecutionError("stress requires a full-rank cell")
            if spec.family == "nequix" and atoms.pbc.any() and not atoms.pbc.all():
                raise CalculatorExecutionError(
                    "Nequix requires full periodicity or none"
                )
            if spec.family == "chgnet" and not atoms.pbc.all():
                raise CalculatorExecutionError("CHGNet requires full periodicity")
            if spec.family == "uma" and (not atoms.pbc.all() or atoms.cell.volume <= 0):
                raise CalculatorExecutionError("UMA omat requires a full periodic cell")
            for name in ("initial_charges", "initial_magmoms"):
                if atoms.has(name) and atoms.arrays[name].any():
                    raise CalculatorExecutionError(f"Unsupported worker input: {name}")
            values = self.channel.request(
                atoms=dict(
                    numbers=atoms.numbers.tolist(),
                    positions=atoms.positions.tolist(),
                    cell=atoms.cell.array.tolist(),
                    pbc=atoms.pbc.tolist(),
                    tags=atoms.get_tags().tolist(),
                ),
                properties=list(properties),
            )
            shapes = {
                "energy": ((),),
                "forces": ((len(atoms), 3),),
                "stress": ((6,), (3, 3)),
            }
            for key, value in values.items():
                array = np.asarray(value)
                if (
                    array.shape not in shapes.get(key, ())
                    or array.dtype.kind not in "fiu"
                    or not np.isfinite(array).all()
                ):
                    raise CalculatorExecutionError(f"Invalid worker {key}")
            for key in properties:
                if key not in values:
                    raise CalculatorExecutionError(
                        f"Worker did not return requested {key}"
                    )
            self.results = {
                key: float(value) if key == "energy" else np.asarray(value, float)
                for key, value in values.items()
            }

    return WorkerCalculator()
