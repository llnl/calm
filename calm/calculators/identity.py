"""Deterministic identities for live calculator instances."""

from __future__ import annotations

import re
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
from typing import Any

from calm.keys.uid import calculator_uid

from .exceptions import CalculatorFingerprintError
from .spec import CalculatorSpec, _MORSE_NEIGHBORS


_ASE_MODELS = {
    ("ase.calculators.emt", "EMT"): "EMT",
    ("ase.calculators.lj", "LennardJones"): "LJ",
    ("ase.calculators.morse", "MorsePotential"): "Morse",
}


def _builtin_ase_spec(calculator: Any) -> CalculatorSpec | None:
    """Read the live configuration before considering user annotations."""
    cls = type(calculator)
    model = _ASE_MODELS.get((cls.__module__, cls.__qualname__))
    if model is None:
        return None
    parameters = getattr(calculator, "parameters", None)
    source = None
    if model == "Morse":
        from ase.neighborlist import neighbor_list

        if getattr(calculator, "neighbor_list", None) is not neighbor_list:
            raise CalculatorFingerprintError(
                "Custom Morse neighbor_list cannot be verified. Use the standard ASE neighbor list."
            )
        source = _MORSE_NEIGHBORS
    if not isinstance(parameters, Mapping):
        raise CalculatorFingerprintError("Missing ASE calculator parameters.")
    return CalculatorSpec(family="ase", model=model, source=source, options=dict(parameters))


def get_calculator_spec(calculator: Any) -> CalculatorSpec:
    """Recover persistence provenance before starting a live calculation.

    CALM checks built-in ASE parameters and the Morse neighbor list. Other live
    calculators must declare a ``calm_spec`` CalculatorSpec (or its mapping),
    since a runtime class name or hash cannot reconstruct an MLIP model.
    """

    spec = _builtin_ase_spec(calculator)
    if spec is not None:
        return spec

    declared = getattr(calculator, "calm_spec", None)
    if isinstance(declared, CalculatorSpec):
        return declared
    if isinstance(declared, Mapping):
        return CalculatorSpec.from_dict(declared)
    if declared is not None:
        raise CalculatorFingerprintError("calm_spec must be a CalculatorSpec or mapping.")

    raise CalculatorFingerprintError(
        "Cannot establish a CalculatorSpec for this live calculator before "
        "optimization. Use potential=... or declare calculator.calm_spec "
        "with its exact CalculatorSpec."
    )


def get_calculator_uid(calculator: Any) -> str:
    """Return a deterministic CALM UID for a live calculator or UID string.

    Explicit calculator UIDs are preferred. Otherwise CALM hashes the calculator
    import path together with JSON-like ``parameters`` or ``todict()`` output
    when available. For reproducible workflows, a persisted
    :class:`~calm.calculators.spec.CalculatorSpec` remains the authoritative
    configuration record.
    """

    if calculator is None:
        return "calc:none"

    if isinstance(calculator, str):
        if calculator.startswith("calc:"):
            return calculator
        return calculator_uid({"value": calculator})

    builtin = _builtin_ase_spec(calculator)
    if builtin is not None:
        try:
            return calculator_uid(builtin.to_dict())
        except Exception as exc:
            raise CalculatorFingerprintError(
                "Recognized ASE calculator parameters are not canonically serializable: "
                f"{type(exc).__name__}: {exc}"
            ) from exc

    # A standalone UID identifies the execution instance only; it does not
    # supersede a reconstructible configuration for recognized/spec-bearing
    # calculators. Keep the two pieces distinct in evidence.
    for attribute in ("calm_uid", "calculator_uid", "uid"):
        value = getattr(calculator, attribute, None)
        if isinstance(value, str) and value.strip():
            return value if value.startswith("calc:") else calculator_uid({"value": value})

    declared_spec = getattr(calculator, "calm_spec", None)
    if declared_spec is not None:
        spec = (
            declared_spec
            if isinstance(declared_spec, CalculatorSpec)
            else CalculatorSpec.from_dict(declared_spec)
            if isinstance(declared_spec, Mapping)
            else None
        )
        if spec is None:
            raise CalculatorFingerprintError(
                "calm_spec must be a CalculatorSpec or mapping."
            )
        try:
            return calculator_uid(spec.to_dict())
        except Exception as exc:
            raise CalculatorFingerprintError(
                "Calculator calm_spec is not canonically serializable: "
                f"{type(exc).__name__}: {exc}"
            ) from exc

    payload: dict[str, Any] = {
        "type": f"{type(calculator).__module__}.{type(calculator).__qualname__}",
    }

    parameters = getattr(calculator, "parameters", None)
    if parameters is not None:
        if not isinstance(parameters, Mapping):
            raise CalculatorFingerprintError(
                "Live calculator parameters must be a mapping to establish "
                "an exact deterministic identity."
            )
        payload["parameters"] = dict(parameters)
    else:
        to_dict = getattr(calculator, "todict", None)
        if callable(to_dict):
            try:
                serialized = to_dict()
            except Exception as exc:
                raise CalculatorFingerprintError(
                    "Live calculator todict() failed while establishing its "
                    f"deterministic identity: {type(exc).__name__}: {exc}"
                ) from exc
            if not isinstance(serialized, Mapping):
                raise CalculatorFingerprintError(
                    "Live calculator todict() must return a mapping to establish "
                    "an exact deterministic identity."
                )
            payload["parameters"] = dict(serialized)

    if "parameters" not in payload:
        raise CalculatorFingerprintError(
            "Live calculator has no explicit CALM UID and exposes neither a "
            "mapping-valued parameters attribute nor a mapping-valued todict()."
        )

    label = getattr(calculator, "label", None)
    if isinstance(label, str) and label:
        payload["label"] = label

    try:
        return calculator_uid(payload)
    except Exception as exc:
        raise CalculatorFingerprintError(
            "Live calculator settings are not canonically serializable: "
            f"{type(exc).__name__}: {exc}"
        ) from exc


def calculator_identity_evidence(
    calculator: Any, *, require_reconstructible: bool = False
) -> dict[str, Any]:
    """Describe recognized calculator identity without inventing certainty.

    Built-in ASE calculators and live calculators with a valid ``calm_spec``
    produce reconstructible CalculatorSpec evidence. Other calculators may
    still execute a raw calculation, but their identity is explicitly unknown.
    """

    if calculator is None:
        raise TypeError("A calculator instance is required.")
    try:
        spec = get_calculator_spec(calculator)
    except CalculatorFingerprintError as exc:
        if require_reconstructible:
            raise
        explicit_uid = None
        cls = type(calculator)
        # A rejected built-in cannot recover a verified UID from an annotation.
        if (cls.__module__, cls.__qualname__) not in _ASE_MODELS:
            for attribute in ("calm_uid", "calculator_uid", "uid"):
                value = getattr(calculator, attribute, None)
                if isinstance(value, str) and value.strip():
                    explicit_uid = (
                        value if value.startswith("calc:") else calculator_uid({"value": value})
                    )
                    break
        return {
            "status": "unknown",
            "calculator_uid": explicit_uid,
            "spec": None,
            "family": None,
            "model": None,
            "options": None,
            "limitation": str(exc),
        }
    # A live calculator may have loaded different bytes from the same path.
    # Only the provider construction path can attest to the files it used.
    if "worker" in spec.options:
        from .isolated import is_worker

        if is_worker(calculator):
            return resolved_spec_identity_evidence(spec)
    if spec.family == "ase":
        from .registry import ASEProvider, _validate_ase_spec

        if spec.model in ASEProvider.VALID_MODELS:
            _validate_ase_spec(spec.to_dict())
    return _spec_evidence(spec, {})


_FILE_OPTIONS = ("files", "parameters_file", "model_path", "model_paths", "weights", "weights_path")


def require_consistent_resources(current: Mapping, sources: Mapping[str, Mapping]) -> None:
    """Reject conflicting file digests among calculations with a shared UID.

    Refinement permits borrowed calculators without file attestations. Compare
    the evidence that is known, including the two preparations against each
    other. Energy derivation still requires complete matching_resources.
    """
    known = dict(current.get("resource_sha256", {}))
    for label, evidence in sources.items():
        for path, digest in evidence.get("resource_sha256", {}).items():
            if known.setdefault(path, digest) != digest:
                raise ValueError(
                    f"{label} has conflicting calculator resource evidence for {path}. "
                    "Restore the original file or prepare both bulks with consistent resources."
                )


def _model_is_file(family: str, model: str, options: Mapping) -> bool:
    """Classify provider inputs without consulting the working directory."""
    if "worker" in options:
        return True  # Content address verified by the worker.
    if family in {"ase", "chgnet", "grace", "lammps"}:
        return False
    if family == "mace":
        from .providers import MACEProvider

        return model not in MACEProvider.VALID_MODELS and (
            "/" in model or model.endswith((".model", ".pt", ".pth"))
        )
    return True


def matching_resources(first: Mapping, second: Mapping) -> bool:
    """Compare recorded resources offline, independently of the calculator UID.

    A specification names a configuration, not the contents of its files.
    UID-only manual evidence can confirm a resource-free ASE calculation.
    Other providers need attestations for their external resources.
    """
    digests = first.get("resource_sha256", {})
    if not isinstance(digests, Mapping) or digests != second.get("resource_sha256", {}):
        return False
    if any(
        not isinstance(path, str) or not path or not isinstance(value, str)
        or not re.fullmatch("[0-9a-f]{64}", value)
        for path, value in digests.items()
    ):
        return False
    spec = first.get("spec")
    if not isinstance(spec, Mapping):
        return False
    options = spec.get("options", {})
    if not isinstance(options, Mapping):
        return False
    required = set()
    for key in _FILE_OPTIONS:
        values = options.get(key, ())
        if isinstance(values, str):
            values = (values,)
        if not isinstance(values, (tuple, list)) or any(not isinstance(v, str) for v in values):
            return False
        required.update(values)
    family = spec.get("family")
    model = spec.get("model")
    if family == "ase":
        from .registry import _validate_ase_spec

        try:
            _validate_ase_spec(spec)
            if second.get("spec") is not None:
                _validate_ase_spec(second["spec"])
        except ValueError:
            return False
        return not required and not digests
    if not isinstance(model, str):
        return False
    if _model_is_file(family, model, options):
        required.add(model)
    elif family != "lammps":
        # Auxiliary files cannot establish which weights an alias loaded.
        return False
    return bool(required) and required == digests.keys()


def resource_sha256(path: Path) -> str:
    """Hash a local resource using the same path expansion as its loader."""
    digest = sha256()
    with path.expanduser().open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resource_digests(spec: CalculatorSpec) -> dict[str, str]:
    """Identify explicitly supplied local weight and parameter files by content."""
    if spec.family == "ase":
        from .registry import _validate_ase_spec

        _validate_ase_spec(spec.to_dict())
        return {}
    if "worker" in spec.options:
        # A worker verifies these exact bytes at load time. There is no path
        # in saved data, only the content address of the local artifact.
        if not re.fullmatch("[0-9a-f]{64}", spec.model):
            raise CalculatorFingerprintError("Expected a checkpoint SHA-256.")
        return {spec.model: spec.model}
    options = spec.options_dict()
    paths = []
    if _model_is_file(spec.family, spec.model, options) and Path(spec.model).expanduser().is_file():
        paths.append(spec.model)
    for key in _FILE_OPTIONS:
        values = options.get(key, [])
        if isinstance(values, str):
            paths.append(values)
        elif isinstance(values, list):
            paths.extend(values)
    digests = {}
    for path in paths:
        if not isinstance(path, str) or path in digests:
            continue
        digests[path] = resource_sha256(Path(path))
    return digests


def resolved_spec_identity_evidence(spec: CalculatorSpec) -> dict[str, Any]:
    """Create immutable provenance from the exact resolved provider spec."""
    if not isinstance(spec, CalculatorSpec):
        raise TypeError("spec must be a CalculatorSpec.")
    return _spec_evidence(spec, resource_digests(spec))


def _spec_evidence(spec: CalculatorSpec, resources: dict[str, str]) -> dict[str, Any]:
    return {
        **({"resource_sha256": resources} if resources else {}),
        "status": "identified",
        "calculator_uid": calculator_uid(spec.to_dict()),
        "spec": spec.to_dict(),
        "family": spec.family,
        "model": spec.model,
        "options": spec.options_dict(),
        "limitation": None,
    }
