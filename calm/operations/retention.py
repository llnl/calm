"""Passive result capture at scientific boundaries, independent of persistence."""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from math import isfinite
import os
from pathlib import Path
import platform
from tempfile import NamedTemporaryFile
from uuid import uuid4
from weakref import proxy

import ase
import numpy as np
from ase import Atoms
from ase.calculators.calculator import compare_atoms

from calm.operations.files import checksum, external_directory
from calm.operations.observation import _owner
from calm.operations.reporting import follow_optimizer
from calm._version import __version__

_LEVELS = ("final", "history", "trajectory")
_defaults = ContextVar("calm_retention", default=None)
_attempt = ContextVar("calm_retention_attempt", default=None)


def software_versions() -> dict[str, str]:
    """Record the runtime used by the measurement, independently of later exports."""
    return dict(
        calm=__version__,
        python=platform.python_version(),
        ase=ase.__version__,
        numpy=np.__version__,
    )


def defaults(level="final", directory=None):
    if level not in _LEVELS:
        raise ValueError(f"Choose retention from {_LEVELS}.")
    directory = None if directory is None else Path(directory).expanduser().absolute()
    if level == "trajectory" and directory is None:
        raise ValueError("Trajectory retention requires a trajectory_directory.")
    return level, directory


@contextmanager
def using(settings, *, retention=None, trajectory_directory=None, exclude=None):
    level, folder = settings
    selected = defaults(
        level if retention is None else retention,
        folder if trajectory_directory is None else trajectory_directory,
    )
    token = _defaults.set((_owner(), selected, exclude))
    try:
        yield
    finally:
        _defaults.reset(token)


def requested_level():
    context = _defaults.get()
    return context[1][0] if context and context[0] == _owner() else "final"


@contextmanager
def owning_attempt(identifier):
    token = _attempt.set((_owner(), identifier))
    try:
        yield
    finally:
        _attempt.reset(token)


@dataclass(frozen=True, slots=True)
class TrajectoryReference:
    """One external ASE trajectory with an owner and a SHA-256 digest."""

    path: str
    owner: str
    sha256: str
    frames: int
    format: str = "ase.traj"

    def __post_init__(self):
        if (
            not isinstance(self.path, str)
            or not Path(self.path).is_absolute()
            or "\x00" in self.path
        ):
            raise ValueError("Invalid trajectory path.")
        if type(self.frames) is not int or self.frames < 1 or self.format != "ase.traj":
            raise ValueError("Invalid trajectory format or frame count.")
        for value, size in ((self.sha256, 64), (self.owner, 32)):
            if (
                not isinstance(value, str)
                or len(value) != size
                or set(value) - set("0123456789abcdef")
            ):
                raise ValueError("Invalid trajectory identity.")

    def location(self, *, remap: Mapping | None = None) -> Path:
        """Replace the exact original directory only when explicitly requested."""
        path = Path(self.path)
        if remap:
            for source, destination in remap.items():
                if Path(source).expanduser().absolute() == path.parent:
                    return Path(destination).expanduser().absolute() / path.name
        return path

    def verify(self, *, remap: Mapping | None = None, check: bool = True) -> str:
        """Return missing, unverified, changed or match without loading frames."""
        path = self.location(remap=remap)
        try:
            if not path.is_file():
                return "missing"
            if not check:
                return "unverified"
            return "match" if checksum(path) == self.sha256 else "changed"
        except FileNotFoundError:
            return "missing"
        except OSError:
            return "unverified"

    def open(self, *, remap: Mapping | None = None):
        """Verify the file before returning an ASE trajectory reader. Close after use."""
        from ase.io.trajectory import Trajectory

        status = self.verify(remap=remap)
        path = self.location(remap=remap)
        if status == "missing":
            raise FileNotFoundError(path)
        if status != "match":
            raise ValueError(f"Trajectory checksum {status} for {path}.")
        frames = Trajectory(str(path), "r")
        try:
            if len(frames) != self.frames:
                raise ValueError("Trajectory frame count does not match the reference.")
            for index, frame in enumerate(frames):
                if (
                    frame.info.get("calm_owner") != self.owner
                    or frame.info.get("step") != index
                ):
                    raise ValueError(
                        "Trajectory owner or step does not match the reference."
                    )
            return frames
        except BaseException:
            frames.close()
            raise


@dataclass(frozen=True, slots=True)
class Step:
    """Available ASE values for one accepted optimizer state, including step zero."""

    step: int
    energy_eV: float | None
    max_force_eV_per_A: float | None


@dataclass(frozen=True, slots=True)
class Retained:
    """Final values in ASE order, optional scalar history and external frames.

    Stress uses ASE Voigt order xx, yy, zz, yz, xz, xy. Forces are Cartesian
    calculator forces, before applying optimizer constraints. None is unavailable.
    """

    level: str
    energy_eV: float | None
    forces_eV_per_A: tuple[tuple[float, ...], ...] | None
    stress_eV_per_A3: tuple[float, ...] | None
    history: tuple[Step, ...] = ()
    trajectory: TrajectoryReference | None = None
    software: tuple[tuple[str, str], ...] = ()

    def to_dict(self):
        return dict(
            level=self.level,
            energy_eV=self.energy_eV,
            forces_eV_per_A=self.forces_eV_per_A,
            stress_eV_per_A3=self.stress_eV_per_A3,
            history=[asdict(step) for step in self.history],
            trajectory=None if self.trajectory is None else asdict(self.trajectory),
            **({"software": dict(self.software)} if self.software else {}),
        )

    @classmethod
    def restore(cls, data, *, count, steps, energy=None):
        """Validate stored evidence against the owning result, without file I/O."""
        if not isinstance(data, Mapping) or set(data) | {"software"} != set(
            cls.__dataclass_fields__
        ):
            raise ValueError("Invalid retained result fields.")
        software = data.get("software", {})
        if not isinstance(software, Mapping) or any(
            not isinstance(v, str) or not v for v in software.values()
        ):
            raise ValueError("Invalid retained software evidence.")
        level = data["level"]
        if level not in _LEVELS:
            raise ValueError("Invalid retention level.")
        values = data["forces_eV_per_A"]
        stress = data["stress_eV_per_A3"]
        if values is not None:
            values = tuple(tuple(row) for row in values)
            if len(values) != count or any(len(row) != 3 for row in values):
                raise ValueError("Invalid retained force shape.")
        if stress is not None:
            stress = tuple(stress)
            if len(stress) != 6:
                raise ValueError("Invalid retained stress shape.")
        history = tuple(Step(**item) for item in data["history"])
        if len(history) != (0 if level == "final" else steps + 1):
            raise ValueError("Retention history does not match the optimizer steps.")
        for i, point in enumerate(history):
            if (
                type(point.step) is not int
                or point.step != i
                or (
                    point.max_force_eV_per_A is not None
                    and point.max_force_eV_per_A < 0
                )
            ):
                raise ValueError("Invalid retention step.")
        ref = data["trajectory"]
        if ref is not None:
            ref = TrajectoryReference(**ref)
        if (level == "trajectory") != (ref is not None) or (
            ref and ref.frames != len(history)
        ):
            raise ValueError("Inconsistent trajectory reference.")
        total = data["energy_eV"]
        if (energy is not None and energy != total) or (
            history and history[-1].energy_eV != total
        ):
            raise ValueError("Retained energy disagrees with the final state.")

        def finite(value):
            return type(value) in (int, float) and isfinite(value)

        if (
            not finite(total)
            or any(not finite(x) for vector in values or () for x in vector)
            or any(not finite(x) for x in stress or ())
            or any(
                x is not None and not finite(x)
                for p in history
                for x in (p.energy_eV, p.max_force_eV_per_A)
            )
        ):
            raise ValueError("Invalid retained numerical property.")
        if history:
            expected = (
                None if values is None else float(np.linalg.norm(values, axis=1).max())
            )
            if history[-1].max_force_eV_per_A != expected:
                raise ValueError("Invalid retained final force maximum.")
        return cls(
            level, total, values, stress, history, ref, tuple(sorted(software.items()))
        )


def _available(atoms, *, energy=None, forces=None, stress=None):
    """Consult the exact current cache. Never call a calculator method."""
    calc = atoms.calc
    results = getattr(calc, "results", {})
    source = getattr(calc, "atoms", None)
    if (
        not isinstance(results, Mapping)
        or not isinstance(source, Atoms)
        or compare_atoms(source, atoms, tol=0)
    ):
        results = {}
    values = {}
    for key, value, shape in (
        ("energy", energy if energy is not None else results.get("energy"), ()),
        ("forces", results.get("forces", forces), (len(atoms), 3)),
        ("stress", results.get("stress", stress), (6,)),
    ):
        if value is None:
            continue
        try:
            array = np.asarray(value, dtype=float)
            if key == "stress" and array.shape == (3, 3):
                from ase.stress import full_3x3_to_voigt_6_stress

                array = full_3x3_to_voigt_6_stress(array)
            if array.shape == shape and np.isfinite(array).all():
                values[key] = float(array) if not shape else array.copy()
        except (ValueError, TypeError, OverflowError):
            continue
    return values


def _result(level, values, history=(), reference=None):
    forces, stress = values.get("forces"), values.get("stress")
    return Retained(
        level,
        values.get("energy"),
        None if forces is None else tuple(map(tuple, forces.tolist())),
        None if stress is None else tuple(stress.tolist()),
        tuple(history),
        reference,
        tuple(sorted(software_versions().items())),
    )


def final_values(atoms, energy):
    return _result("final", _available(atoms, energy=energy))


class Capture:
    """Stream detached ASE frames, keeping only one pending state in memory."""

    def __init__(self, retention=None, trajectory=None):
        context = _defaults.get()
        if context and context[0] != _owner():
            context = None
        level, folder = context[1] if context else ("final", None)
        self.level = level if retention is None else retention
        self.path = None
        if self.level not in _LEVELS:
            raise ValueError(f"Choose retention from {_LEVELS}.")
        if self.level == "trajectory":
            attempt = _attempt.get()
            self.owner = (
                attempt[1] if attempt and attempt[0] == _owner() else uuid4().hex
            )
            if trajectory is None and folder is None:
                raise ValueError(
                    "Provide trajectory= for external trajectory retention."
                )
            self.path = (
                folder / f"{self.owner}.traj"
                if trajectory is None
                else Path(trajectory).expanduser().absolute()
            )
            if (
                context
                and context[2]
                and self.path.resolve().is_relative_to(context[2])
            ):
                raise ValueError("Choose a trajectory path outside the project.")
            if os.path.lexists(self.path):
                raise FileExistsError(self.path)
        elif trajectory is not None:
            raise ValueError("A trajectory path requires retention='trajectory'.")
        self.history = []
        self._last_state = None
        self._last_values = {}
        self._pending = self._writer = self._temporary = None

    def __enter__(self):
        if self.path is not None:
            from ase.io.trajectory import Trajectory

            external_directory(self.path.parent)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                dir=self.path.parent, delete=False, suffix=".traj"
            ) as stream:
                self._temporary = Path(stream.name)
            try:
                self._writer = Trajectory(str(self._temporary), "w", properties=[])
            except BaseException:
                self._temporary.unlink(missing_ok=True)
                raise
        return self

    def __exit__(self, exc_type, *_):
        try:
            if self._writer is not None:
                self._writer.close()
            elif exc_type is None and self._temporary is not None:
                os.link(self._temporary, self.path)
        finally:
            if self._temporary is not None:
                self._temporary.unlink(missing_ok=True)

    def attach(self, optimizer, atoms):
        if self.level != "final":
            optimizer.attach(self._observe, 1, proxy(optimizer), atoms)
        follow_optimizer(optimizer, "Relaxing")

    def _observe(self, optimizer, atoms):
        self._step(atoms, int(optimizer.nsteps), _available(atoms))

    def remember(self, atoms):
        """Preserve properties that a later request can evict at the same state."""
        values = _available(atoms)
        if self._last_state is None or compare_atoms(self._last_state, atoms, tol=0):
            self._last_values = {}
            self._last_state = atoms.copy()
        self._last_values.update(values)

    def _step(self, atoms, index, values):
        if index == len(self.history) - 1:
            # The optimizer's last callback can precede the final energy request.
            self.history.pop()
            self._pending = None
        if index != len(self.history):
            raise ValueError("Optimizer omitted a retention step.")
        if self._pending is not None:
            frame, cached = self._pending
            self._writer.write(frame, **cached)
        forces = values.get("forces")
        maximum = (
            None if forces is None else float(np.linalg.norm(forces, axis=1).max())
        )
        self.history.append(Step(index, values.get("energy"), maximum))
        self._last_state = atoms.copy()
        self._last_values = values
        if self._writer is not None:
            frame = self._last_state
            frame.info = {"calm_owner": self.owner, "step": index}
            self._pending = frame, values

    def finish(self, atoms, steps, energy, forces, stress=None):
        values = _available(atoms, energy=energy, forces=forces, stress=stress)
        if self._last_state is not None and not compare_atoms(
            self._last_state, atoms, tol=0
        ):
            values = {**self._last_values, **values}
        if self.level != "final":
            self._step(atoms, steps, values)
        reference = None
        if self._writer is not None:
            frame, cached = self._pending
            self._writer.write(frame, **cached)
            self._writer.close()
            self._writer = self._pending = None
            reference = TrajectoryReference(
                str(self.path), self.owner, checksum(self._temporary), len(self.history)
            )
        return _result(self.level, values, self.history, reference)
