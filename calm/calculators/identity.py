"""Deterministic identities for live calculator instances."""

from __future__ import annotations

import re
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
from typing import Any

from calm.keys.uid import calculator_uid

from .exceptions import CalculatorFingerprintError
from .spec import CalculatorSpec


def get_calculator_spec(calculator: Any) -> CalculatorSpec:
    """Recover persistence provenance before starting a live calculation.

    Built-in ASE calculators expose their complete parameters. Other live
    calculators must declare a ``calm_spec`` CalculatorSpec (or its mapping),
    since a runtime class name or hash cannot reconstruct an MLIP model.
    """

    # Built-in ASE configuration is authoritative even if an incidental
    # ``calm_spec`` annotation is present. This keeps UID and configuration
    # evidence aligned with the actual runtime parameters.
    models = {
        ("ase.calculators.emt", "EMT"): "EMT",
        ("ase.calculators.lj", "LennardJones"): "LJ",
        ("ase.calculators.morse", "MorsePotential"): "Morse",
    }
    cls = type(calculator)
    model = models.get((cls.__module__, cls.__qualname__))
    parameters = getattr(calculator, "parameters", None)
    if model is not None and isinstance(parameters, Mapping):
        return CalculatorSpec(family="ase", model=model, options=dict(parameters))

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

    model_names = {
        ("ase.calculators.emt", "EMT"): "EMT",
        ("ase.calculators.lj", "LennardJones"): "LJ",
        ("ase.calculators.morse", "MorsePotential"): "Morse",
    }
    model = model_names.get((type(calculator).__module__, type(calculator).__qualname__))
    parameters = getattr(calculator, "parameters", None)
    if model is not None and isinstance(parameters, Mapping):
        try:
            return calculator_uid(
                CalculatorSpec(family="ase", model=model, options=dict(parameters)).to_dict()
            )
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
    return _spec_evidence(spec, {})


_FILE_OPTIONS = ("files", "parameters_file", "model_path", "model_paths", "weights", "weights_path")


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
        from .registry import ASEProvider

        return model in ASEProvider.VALID_MODELS and not required and not digests
    if not isinstance(model, str):
        return False
    # For LAMMPS the model is a label and resources are declared in options.
    # A bare filename is otherwise indistinguishable from a provider alias
    # during offline replay. Auxiliary files cannot attest to that model.
    if family != "lammps":
        required.add(model)
    return bool(required) and required == digests.keys()


def resource_digests(spec: CalculatorSpec) -> dict[str, str]:
    """Identify explicitly supplied local weight and parameter files by content."""
    if spec.family == "ase":
        return {}
    if "worker" in spec.options:
        # A worker verifies these exact bytes at load time. There is no path
        # in saved data, only the content address of the local artifact.
        if not re.fullmatch("[0-9a-f]{64}", spec.model):
            raise CalculatorFingerprintError("Expected a checkpoint SHA-256.")
        return {spec.model: spec.model}
    options = spec.options_dict()
    paths = []
    if spec.family != "lammps" and Path(spec.model).expanduser().is_file():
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
        digest = sha256()
        with Path(path).expanduser().open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        digests[path] = digest.hexdigest()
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
