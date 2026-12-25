"""Calculator provider implementations and helpers.

This module contains concrete provider implementations for external
calculator backends (MACE, CHGNet, GRACE, LAMMPS) as well as small helper functions
used when adapting user options to third-party constructors.
"""

from __future__ import annotations

import importlib.util
import inspect
from pathlib import Path
import re
import shlex
import shutil
import tempfile
from typing import Any
import weakref

from .exceptions import (
    CalculatorBuildError,
    CalculatorSpecError,
    OptionalDependencyError,
)
from .identity import resource_sha256
from .registry import CalculatorProvider
from .spec import CalculatorSpec
from .quiet import request_quiet


class MACEProvider(CalculatorProvider):
    """Provider for MACE foundation models via `mace.calculators.mace_mp`."""

    DEFAULT_MODEL = "medium-mpa-0"

    VALID_MODELS = {
        "small",
        "medium",
        "large",
        "medium-mpa-0",
        "medium-omat-0",
        "matpes-pbe",
        "matpes-r2scan",
        "small-off",
        "medium-off",
        "large-off",
    }

    @property
    def family(self) -> str:
        return "mace"

    def describe(self) -> str:
        return "MACE foundation model calculators via mace.calculators.mace_mp"

    def required_extras(self) -> tuple[str, ...]:
        return ("mace",)

    def is_available(self) -> bool:
        return importlib.util.find_spec("mace") is not None

    def list_models(self) -> tuple[str, ...]:
        return tuple(sorted(self.VALID_MODELS))

    def create(self, spec: CalculatorSpec, *, quiet: bool = False) -> Any:
        if not self.is_available():
            raise OptionalDependencyError(
                "MACE is not installed. Install it (e.g. `pip install mace-torch`) to use MACE calculators."
            )

        try:
            from mace.calculators import mace_mp
        except ImportError as exc:
            raise OptionalDependencyError(
                "MACE is installed but CALM could not import "
                "mace.calculators.mace_mp. Install or upgrade `mace-torch`."
            ) from exc

        device = spec.device or "cpu"
        options = spec.options_dict()

        # Guard against ambiguous double-specification.
        if "model" in options:
            raise CalculatorSpecError(
                "MACEProvider does not allow 'model' inside options; use spec.model."
            )
        if "device" in options:
            raise CalculatorSpecError(
                "MACEProvider does not allow 'device' inside options; use spec.device."
            )

        # CALM requests stress by default for MACE-MP calculations.
        options.setdefault("stress", True)
        if quiet:
            request_quiet(mace_mp, options)

        try:
            return mace_mp(model=spec.model, device=device, **options)
        except TypeError as e:
            raise CalculatorBuildError(
                f"Failed to construct MACE calculator via mace_mp(model={spec.model!r}, device={device!r}). "
                f"Unsupported option keys: {sorted(options)}"
            ) from e


class CHGNetProvider(CalculatorProvider):
    """Provider for CHGNet pretrained models via ``CHGNetCalculator``.

    The provider keeps import-time behavior lightweight: importing CALM only
    registers this provider, while importing CHGNet and loading the requested
    model happens only inside :meth:`create`.
    """

    DEFAULT_MODEL = "0.3.0"

    VALID_MODELS = (
        "0.3.0",
        "0.2.0",
        "r2scan",
    )

    @property
    def family(self) -> str:
        return "chgnet"

    def describe(self) -> str:
        return "CHGNet pretrained models via chgnet.model.dynamics.CHGNetCalculator"

    def required_extras(self) -> tuple[str, ...]:
        return ("chgnet",)

    def is_available(self) -> bool:
        return importlib.util.find_spec("chgnet") is not None

    def list_models(self) -> tuple[str, ...]:
        return self.VALID_MODELS

    def normalize_spec(self, spec: CalculatorSpec) -> CalculatorSpec:
        if spec.model == "default":
            raise CalculatorSpecError(
                f"CHGNet model 'default' is retired; use {self.DEFAULT_MODEL!r}."
            )
        if spec.model not in self.VALID_MODELS:
            raise CalculatorSpecError(
                f"Unsupported CHGNet model {spec.model!r}. "
                f"Supported models are: {', '.join(self.VALID_MODELS)}."
            )
        return spec

    def create(self, spec: CalculatorSpec, *, quiet: bool = False) -> Any:
        spec = self.normalize_spec(spec)
        if not self.is_available():
            raise OptionalDependencyError(
                "CHGNet is not installed. Install it (e.g. `pip install chgnet`) to use CHGNet calculators."
            )

        try:
            from chgnet.model import CHGNet
            from chgnet.model.dynamics import CHGNetCalculator
        except ImportError as exc:
            raise OptionalDependencyError(
                "CHGNet is installed but CALM could not import CHGNet/CHGNetCalculator. "
                "Install or upgrade the `chgnet` package."
            ) from exc

        options = spec.options_dict()
        for forbidden in ("model", "model_name", "device", "use_device"):
            if forbidden in options:
                raise CalculatorSpecError(
                    f"CHGNetProvider does not allow {forbidden!r} inside options; "
                    "use CalculatorSpec fields instead."
                )

        load_kwargs: dict[str, Any] = {}
        if spec.model:
            load_kwargs["model_name"] = spec.model
        if quiet:
            request_quiet(CHGNet.load, load_kwargs)

        try:
            model = CHGNet.load(**load_kwargs)
        except TypeError as exc:
            raise CalculatorBuildError(
                f"Failed to load CHGNet model {spec.model!r}. "
                "The installed CHGNet version may not support this model name."
            ) from exc

        calc_kwargs = dict(options)
        if spec.device:
            calc_kwargs["use_device"] = spec.device
        if quiet:
            request_quiet(CHGNetCalculator, calc_kwargs)

        try:
            return CHGNetCalculator(model=model, **calc_kwargs)
        except TypeError as exc:
            raise CalculatorBuildError(
                f"Failed to construct CHGNetCalculator for model={spec.model!r}. "
                f"Unsupported option keys: {sorted(options)}"
            ) from exc


class GRACEProvider(CalculatorProvider):
    """Provider for GRACE foundation models via `tensorpotential.calculator.grace_fm`."""

    DEFAULT_MODEL = "GRACE-1L-OMAT"

    VALID_MODELS = {
        "GRACE-1L-OMAT",
        "GRACE-2L-OMAT",
        "GRACE-1L-OAM",
        "GRACE-2L-OAM",
        "GRACE-1L-MP-r6",
        "GRACE-2L-MP-r5",
        "GRACE-2L-MP-r6",
    }

    @property
    def family(self) -> str:
        return "grace"

    def describe(self) -> str:
        return (
            "GRACE foundation model calculators via tensorpotential.calculator.grace_fm"
        )

    def required_extras(self) -> tuple[str, ...]:
        return ("tensorpotential",)

    def is_available(self) -> bool:
        return importlib.util.find_spec("tensorpotential") is not None

    def list_models(self) -> tuple[str, ...]:
        return tuple(sorted(self.VALID_MODELS))

    def create(self, spec: CalculatorSpec, *, quiet: bool = False) -> Any:
        if not self.is_available():
            raise OptionalDependencyError(
                "GRACE is not installed. Install the tensorpotential package to use GRACE calculators."
            )

        try:
            from tensorpotential.calculator import grace_fm
        except ImportError as exc:
            raise OptionalDependencyError(
                "GRACE is installed but CALM could not import "
                "tensorpotential.calculator.grace_fm. Install or upgrade "
                "`tensorpotential`."
            ) from exc

        options = spec.options_dict()
        if "model" in options:
            raise CalculatorSpecError(
                "GRACEProvider does not allow 'model' inside options; use spec.model."
            )

        # GRACE model construction does not consume CalculatorSpec.device.
        if quiet:
            request_quiet(grace_fm, options)
        try:
            return grace_fm(spec.model, **options)
        except TypeError as e:
            raise CalculatorBuildError(
                f"Failed to construct GRACE calculator via grace_fm(model={spec.model!r}). "
                f"Unsupported option keys: {sorted(options)}"
            ) from e


def _as_str_list(values: Any, key: str) -> list[str]:
    """Preserve command order and reject silent stringification of malformed inputs."""
    if isinstance(values, str):
        values = [values]
    if not isinstance(values, list) or any(
        not isinstance(value, str) or not value.strip() for value in values
    ):
        raise CalculatorSpecError(f"LAMMPS {key} requires a string or list of nonempty strings.")
    return values


def _validate_kwargs_for_callable(
    callable_obj: Any,
    kwargs: dict[str, Any],
) -> dict[str, Any]:
    """Return ``kwargs`` after rejecting silently unsupported fields.

    ASE constructor signatures can change across versions. CALM must not adapt
    to those changes by dropping requested settings because that would create a
    calculator different from the persisted specification.
    """

    try:
        sig = inspect.signature(callable_obj)
    except (TypeError, ValueError):
        return dict(kwargs)

    # If the callable accepts **kwargs, don't filter.
    for p in sig.parameters.values():
        if p.kind is inspect.Parameter.VAR_KEYWORD:
            return dict(kwargs)

    allowed = set(sig.parameters.keys())
    unsupported = sorted(set(kwargs) - allowed)
    if unsupported:
        raise CalculatorSpecError(
            f"{callable_obj!r} does not accept requested calculator option(s): "
            f"{unsupported}."
        )
    return dict(kwargs)


_LAMMPS_COEFF_FILES = {
    "eam": 1, "eam/alloy": 1, "eam/fs": 1, "eam/he": 1, "eam/cd": 1,
    "snap": 2, "pod": 2, "table": 1,
}
_LAMMPS_NATIVE_MLIAP = {
    "model": {"linear", "quadratic", "nn"},
    "descriptor": {"sna", "so3", "ace"},
}
_LAMMPS_INLINE_STYLES = {"zero", "lj/cut", "lj/cut/coul/cut", "lj/cut/coul/long", "morse", "buck"}
_LAMMPS_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?")
_LAMMPS_COMMAND_SPECIAL = "\n\r\x00$&\\#;\"'"
_LAMMPS_BOUND_LIBRARY_COMMANDS = {
    "amendments", "lammps_header", "post_changebox_cmds",
}
_LAMMPS_BOUND_LIBRARY_KEYWORDS = {
    "units", "atom_style", "atom_modify", "boundary", "mass", "neighbor",
    "neigh_modify", "newton", "pair_modify", "special_bonds", "kspace_style",
}


def _lammps_words(line: str) -> list[str]:
    if any(ch in line for ch in ('\n', '\r', '\x00', '$', '&', '\\', '#')):
        raise CalculatorSpecError("Use literal LAMMPS pair commands without substitutions or continuations.")
    try:
        return shlex.split(line)
    except ValueError as exc:
        raise CalculatorSpecError("Invalid quoting in LAMMPS pair command.") from exc


def _staged_operand(token: str, sources: list[Path], stage: Path | None) -> str:
    # Bare names address the declared basename. An explicit path must resolve
    # to the declared source and cannot silently select another file.
    path = Path(token).expanduser()
    for source in sources if stage is not None else ():
        if token == source.name or path.absolute() == source:
            target = stage / source.name
            if any(ch in str(target) for ch in _LAMMPS_COMMAND_SPECIAL):
                raise CalculatorSpecError(f"Unsupported characters in LAMMPS staged path: {target}")
            return f'"{target}"' if any(ch.isspace() for ch in str(target)) else str(target)
    raise CalculatorSpecError(f"LAMMPS potential operand {token!r} must identify a declared file in 'files'.")


def _bind_lammps_pair(style_line, coeff_lines, sources, stage):
    """Bind file operands for the supported, non-hybrid command forms."""
    style, *args = _lammps_words(style_line) or [""]
    stem = style.removesuffix("/kk") if style == "mliap/kk" else style
    count = _LAMMPS_COEFF_FILES.get(stem, 0)
    if stem == "mliap":
        groups = list(zip(args[::3], args[1::3], args[2::3]))
        if len(args) != 6 or {g[0] for g in groups} != _LAMMPS_NATIVE_MLIAP.keys() or any(
            kind not in _LAMMPS_NATIVE_MLIAP[key] for key, kind, _ in groups
        ):
            raise CalculatorSpecError("Use native LAMMPS mliap model and descriptor file operands.")
        style_line = " ".join([style, *(
            word for key, kind, file in groups
            for word in (key, kind, _staged_operand(file, sources, stage))
        )])
    elif style == "table":
        if len(args) != 2 or args[0] not in {"lookup", "linear", "spline", "bitmap"} or not args[1].isdigit():
            raise CalculatorSpecError(f"Unsupported LAMMPS table style syntax: {style_line!r}.")
    elif style and ((style not in _LAMMPS_INLINE_STYLES and not count) or any(
        not _LAMMPS_NUMBER.fullmatch(word) for word in args
    )):
        raise CalculatorSpecError(f"Unsupported LAMMPS pair_style file syntax: {style_line!r}.")

    result = []
    for line in coeff_lines:
        words = _lammps_words(line)
        if len(words) < 2 or any(not re.fullmatch(r"[0-9*]+", w) for w in words[:2]):
            raise CalculatorSpecError(f"Invalid LAMMPS pair_coeff: {line!r}.")
        if count:
            files = words[2:2 + count]
            tail = words[2 + count:]
            if len(files) != count or any(not re.fullmatch(r"[\w.+-]+", w) for w in tail):
                raise CalculatorSpecError(f"Unsupported LAMMPS pair_coeff file syntax: {line!r}.")
            paths = [_staged_operand(file, sources, stage) for file in files]
            line = " ".join([*words[:2], *paths, *tail])
        elif stem == "mliap":
            if len(words) < 3 or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", w) for w in words[2:]):
                raise CalculatorSpecError(f"Use only element names in mliap pair_coeff: {line!r}.")
        elif any(not _LAMMPS_NUMBER.fullmatch(word) for word in words[2:]):
            raise CalculatorSpecError(f"Unsupported LAMMPS pair_coeff file syntax: {line!r}.")
        result.append(line)
    return style_line, result


def _bind_lammps_options(options, sources, stage, *, library):
    if not library:
        if sources and options.keys() & {"kim_interactions", "model_init", "model_post", "fix"}:
            raise CalculatorSpecError("Declare potential files in supported pair commands, outside opaque scripts.")
        if "pair_style" in options or "pair_coeff" in options:
            style, coeff = _bind_lammps_pair(
                options.get("pair_style", ""), options.get("pair_coeff", []), sources, stage,
            )
            if "pair_style" in options:
                options["pair_style"] = style
            if "pair_coeff" in options:
                options["pair_coeff"] = coeff
        return
    if sources:
        for key in _LAMMPS_BOUND_LIBRARY_COMMANDS & options.keys():
            for command in options[key]:
                _check_bound_lammps_command(command)
    style = ""
    commands = []
    for command in options["lmpcmds"]:
        if "\n" in command or "\r" in command:
            raise CalculatorSpecError("Supply one LAMMPS library command per entry.")
        key, *rest = command.split(maxsplit=1)
        if key in {"pair_style", "pair_coeff"}:
            if not rest:
                raise CalculatorSpecError(f"Missing arguments for LAMMPS {key}.")
            if key == "pair_style":
                style = rest[0]
                bound, _ = _bind_lammps_pair(style, [], sources, stage)
            else:
                _, (bound,) = _bind_lammps_pair(style, rest, sources, stage)
            command = f"{key} {bound}"
        elif sources:
            _check_bound_lammps_command(command)
        commands.append(command)
    options["lmpcmds"] = commands


def _check_bound_lammps_command(command: str) -> None:
    if command.split()[0] not in _LAMMPS_BOUND_LIBRARY_KEYWORDS or any(
        ch in command for ch in _LAMMPS_COMMAND_SPECIAL
    ):
        raise CalculatorSpecError(f"Unsupported command with staged LAMMPS files: {command!r}. "
                                  "Use explicit supported pair commands.")


def _staged_lammps(constructor, options: dict[str, Any], files: list[str], *, library=False) -> Any:
    """Keep ASE's overwriting copy loop away from shared paths."""
    root = options.get("tmp_dir")
    if not files and root is None:
        _bind_lammps_options(options, [], None, library=library)
        return constructor(**options)
    parent = Path(root).expanduser().absolute() if root is not None else None
    if parent is not None and parent.is_symlink():
        raise CalculatorSpecError(f"LAMMPS staging directory is a symbolic link: {parent}")
    sources = [Path(filename).expanduser().absolute() for filename in files]
    names = set()
    for source in sources:
        if source.name in names:
            raise CalculatorSpecError(f"Duplicate LAMMPS staging basename: {source.name}")
        names.add(source.name)
        if not source.is_file():
            raise CalculatorSpecError(f"Missing LAMMPS input file: {source}")
        if parent is not None:
            destination = parent / source.name
            if destination.is_symlink() or destination.exists():
                raise CalculatorSpecError(f"LAMMPS staging destination already exists: {destination}")

    if parent is not None:
        parent.mkdir(exist_ok=True)
    # Each calculator owns its whole directory, including during concurrent checks.
    # ASE otherwise forces keep_tmp_files=True for an explicit tmp_dir.
    stage = Path(tempfile.mkdtemp(prefix="LAMMPS-", dir=parent)).resolve()
    try:
        if not library and any(ch.isspace() or ch in _LAMMPS_COMMAND_SPECIAL for ch in str(stage)):
            raise CalculatorSpecError("LAMMPS run requires a literal, whitespace-free tmp_dir for ASE input generation.")
        digests = {name: resource_sha256(source) for name, source in zip(files, sources, strict=True)}
        for name, source in zip(files, sources, strict=True):
            target_path = stage / source.name
            with source.open("rb") as stream, target_path.open("xb") as target:
                shutil.copyfileobj(stream, target)
            if resource_sha256(target_path) != digests[name]:
                raise CalculatorSpecError(f"LAMMPS input changed during staging: {source}")
        _bind_lammps_options(options, sources, stage, library=library)
        if library:
            runtime = constructor(**options)
            # LAMMPSlib may call clean() between evaluations. Keep the files
            # until CALM releases the runtime or its caller drops the instance.
            runtime._calm_lammps_stage = weakref.finalize(runtime, shutil.rmtree, stage)
        else:
            runtime = constructor(**{**options, "tmp_dir": str(stage), "files": []})
            runtime.parameters["files"] = files
            runtime.parameters["keep_tmp_files"] = options.get("keep_tmp_files", False)
        runtime._calm_lammps_resource_sha256 = digests
        return runtime
    except BaseException:
        shutil.rmtree(stage)
        raise


class LAMMPSProvider(CalculatorProvider):
    """LAMMPS calculators via ASE.

    This provider is intentionally low-level and forwards options directly into
    ASE's LAMMPS calculators.

    Conventions
    -----------
    * ``spec.model`` is treated as a LAMMPS ``pair_style`` (unless ``model`` is
      ``"custom"``).
    * Provide LAMMPS inputs in ``spec.options`` using either:

      - ``parameters``: a dict of LAMMPS key/value inputs (e.g. ``pair_style``,
        ``pair_coeff``), plus any ASE LAMMPS calculator kwargs.
      - Convenience top-level keys like ``pair_style``, ``pair_coeff``,
        ``parameters_file``, and ``files``.

    Backend selection
    -----------------
    By default, CALM uses :class:`ase.calculators.lammpsrun.LAMMPS` (subprocess
    backend). To use the in-process backend, set ``options={"backend": "lib"}``.
    """

    @property
    def family(self) -> str:
        return "lammps"

    def describe(self) -> str:
        return "LAMMPS calculators via ASE (lammpsrun/lammpslib)"

    def required_extras(self) -> tuple[str, ...]:
        # ASE is a core dependency of CALM.
        return ()

    def is_available(self) -> bool:
        return importlib.util.find_spec("ase") is not None and (
            importlib.util.find_spec("ase.calculators.lammpsrun") is not None
            or importlib.util.find_spec("ase.calculators.lammpslib") is not None
        )

    def list_models(self) -> tuple[str, ...]:
        # LAMMPS supports many pair styles; `model` is treated as pair_style.
        return ("custom",)

    def create(self, spec: CalculatorSpec) -> Any:
        if not self.is_available():
            raise OptionalDependencyError(
                "ASE LAMMPS calculator bindings are not available. Install/upgrade ASE."
            )

        options = spec.options_dict()
        backend = options.pop("backend", "run")
        if not isinstance(backend, str):
            raise CalculatorSpecError("LAMMPS option 'backend' must be a string.")

        # Backend-agnostic convenience inputs.
        parameters = options.pop("parameters", {})
        if not isinstance(parameters, dict):
            raise CalculatorSpecError("LAMMPS option 'parameters' must be a dict.")
        if parameters.keys() & {"files", "parameters_file", "parameters", "backend", "lmpcmds"}:
            raise CalculatorSpecError("Declare LAMMPS files and backend options at the top level.")
        duplicates = parameters.keys() & options.keys()
        if duplicates:
            raise CalculatorSpecError(
                f"LAMMPS options {sorted(duplicates)} specified both at the top level "
                "and inside options['parameters']."
            )
        files = _as_str_list(options.pop("files", []), "files")
        files.extend(_as_str_list(options.pop("parameters_file", []), "parameters_file"))
        for key in ("pair_style", "pair_coeff"):
            if key in options:
                parameters[key] = options.pop(key)

        # Treat spec.model as the sole pair_style owner unless the explicit
        # custom mode is selected.
        if spec.model and spec.model != "custom":
            if "pair_style" in parameters:
                raise CalculatorSpecError(
                    "LAMMPS pair_style must be specified either by spec.model "
                    "or in options['parameters'], not both. Use model='custom' "
                    "when parameters owns pair_style."
                )
            parameters["pair_style"] = spec.model

        if "pair_style" in parameters:
            style = parameters["pair_style"]
            if not isinstance(style, str) or not style.strip():
                raise CalculatorSpecError("LAMMPS pair_style must be a nonempty string.")
        if "pair_coeff" in parameters:
            parameters["pair_coeff"] = _as_str_list(parameters["pair_coeff"], "pair_coeff")
            if not parameters["pair_coeff"]:
                raise CalculatorSpecError("LAMMPS pair_coeff cannot be empty.")

        if backend == "run":
            try:
                from ase.calculators.lammpsrun import LAMMPS as _LAMMPS
            except ImportError as exc:
                raise OptionalDependencyError(
                    "ASE does not expose ase.calculators.lammpsrun.LAMMPS. "
                    "Install/upgrade ASE or use backend='lib' if available."
                ) from exc

            if "lmpcmds" in options:
                raise CalculatorSpecError("LAMMPS lmpcmds requires backend='lib'.")
            # ASE reserves parameters= for a parameter file, not a mapping.
            init_kwargs = {**parameters, "files": files, **options}
            # ASE accepts these parameters but its run input writer omits them.
            for key in ("pair_modify", "special_bonds"):
                if init_kwargs.get(key) is not None:
                    raise CalculatorSpecError(
                        f"LAMMPS run does not emit {key}. Use an explicit command "
                        "in lmpcmds with backend='lib'."
                    )
            unsupported = init_kwargs.keys() - _LAMMPS.default_parameters.keys() - {
                "command", "label", "directory", "package", "bond_style", "angle_style",
                "dihedral_style", "improper_style", "kspace_style", "model_init", "model_post",
                "neighbor", "newton", "kim_interactions", "group", "velocity", "fix",
                "timestep", "minimize", "run",
            }
            if unsupported:
                raise CalculatorSpecError(f"Unsupported LAMMPS run options {sorted(unsupported)}.")
            init_kwargs = _validate_kwargs_for_callable(_LAMMPS, init_kwargs)
            return _staged_lammps(_LAMMPS, init_kwargs, files)

        if backend == "lib":
            try:
                from ase.calculators.lammpslib import LAMMPSlib as _LAMMPSlib
            except ImportError as exc:
                raise OptionalDependencyError(
                    "ASE does not expose ase.calculators.lammpslib.LAMMPSlib. "
                    "Install/upgrade ASE or use backend='run'."
                ) from exc

            unsupported = options.keys() - _LAMMPSlib.default_parameters.keys() - {
                "lmpcmds", "label", "directory",
            }
            if unsupported:
                raise CalculatorSpecError(
                    f"Unsupported LAMMPS library options {sorted(unsupported)}. "
                    "Use lammps_header or lmpcmds for LAMMPS commands."
                )
            for key in ("lammps_header", "amendments", "post_changebox_cmds", "extra_cmd_args"):
                if key in options:
                    options[key] = _as_str_list(options[key], key)
            if "lmpcmds" in options:
                if parameters:
                    raise CalculatorSpecError("Specify either lmpcmds or pair parameters, not both.")
                commands = _as_str_list(options.pop("lmpcmds"), "lmpcmds")
            else:
                if parameters.keys() - {"pair_style", "pair_coeff"}:
                    raise CalculatorSpecError("Use lmpcmds for additional LAMMPS library commands.")
                commands = []
                if "pair_style" in parameters:
                    commands.append(f"pair_style {parameters['pair_style']}")
                commands.extend(f"pair_coeff {line}" for line in parameters.get("pair_coeff", []))
            if not commands:
                raise CalculatorSpecError("LAMMPS library requires nonempty commands.")
            init_kwargs = {"lmpcmds": commands, **options}
            init_kwargs = _validate_kwargs_for_callable(_LAMMPSlib, init_kwargs)
            return _staged_lammps(_LAMMPSlib, init_kwargs, files, library=True)

        raise CalculatorSpecError(
            f"Unknown LAMMPS backend {backend!r}. Expected exactly 'run' or 'lib'."
        )
