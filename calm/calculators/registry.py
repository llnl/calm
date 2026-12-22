"""Registry and provider abstractions for calculator backends.

This module defines interfaces and a simple registry used to map logical
calculator "families" (e.g. "ase", "lammps", "mace") to concrete provider
implementations. It intentionally keeps runtime imports minimal so the registry
can be queried even when optional backends are not installed.
"""

from __future__ import annotations

import importlib.util
from collections.abc import Mapping
from math import isfinite
from dataclasses import dataclass
from typing import Any

from .exceptions import (
    CalculatorBuildError,
    CalculatorError,
    CalculatorRegistryError,
    CalculatorSpecError,
    OptionalDependencyError,
)
from .spec import CalculatorSpec, _MORSE_NEIGHBORS
from .quiet import request_quiet


class CalculatorProvider:
    """Provider interface for constructing ASE-compatible calculators."""

    @property
    def family(self) -> str:  # pragma: no cover
        raise NotImplementedError

    def describe(self) -> str:  # pragma: no cover
        return ""

    def required_extras(self) -> tuple[str, ...]:  # pragma: no cover
        return ()

    def is_available(self) -> bool:  # pragma: no cover
        return True

    def list_models(self) -> tuple[str, ...]:  # pragma: no cover
        return ()

    def normalize_spec(
        self, spec: "CalculatorSpec"
    ) -> "CalculatorSpec":  # pragma: no cover
        """Normalize and validate a spec (default: passthrough).

        Providers may override this to fill declared defaults or validate
        supported models and options. Runtime aliases are unsupported.
        """
        return spec

    def create(self, spec: CalculatorSpec) -> Any:  # pragma: no cover
        raise NotImplementedError


@dataclass(frozen=True)
class ProviderInfo:
    family: str
    available: bool
    description: str
    required_extras: tuple[str, ...]


class CalculatorRegistry:
    """Registry mapping calculator 'families' to providers."""

    def __init__(self) -> None:
        self._providers: dict[str, CalculatorProvider] = {}

    def register(
        self, provider: CalculatorProvider, *, overwrite: bool = False
    ) -> None:
        family = provider.family
        if not isinstance(family, str) or not family:
            raise CalculatorRegistryError("Provider family must be a non-empty string.")
        if family != family.strip() or family != family.lower():
            raise CalculatorRegistryError(
                "Provider family must use its canonical lowercase identifier "
                "without surrounding whitespace."
            )
        if (family in self._providers) and not overwrite:
            raise CalculatorRegistryError(
                f"Provider for family '{family}' is already registered. "
                f"Pass overwrite=True to replace it."
            )
        self._providers[family] = provider

    def has(self, family: str) -> bool:
        return isinstance(family, str) and family in self._providers

    def families(self) -> tuple[str, ...]:
        return tuple(sorted(self._providers))

    def provider(self, family: str) -> CalculatorProvider:
        if not isinstance(family, str):
            raise TypeError("Calculator family must be a string.")
        key = family
        if key not in self._providers:
            raise CalculatorRegistryError(
                f"Unknown calculator family '{family}'. Available families: {list(self._providers)}"
            )
        return self._providers[key]

    def info(self) -> tuple[ProviderInfo, ...]:
        out: list[ProviderInfo] = []
        for fam in self.families():
            p = self._providers[fam]
            available = bool(p.is_available())
            out.append(
                ProviderInfo(
                    family=fam,
                    available=available,
                    description=str(p.describe() or ""),
                    required_extras=tuple(p.required_extras() or ()),
                )
            )
        return tuple(out)

    def create(self, spec: CalculatorSpec, *, quiet: bool = False) -> Any:
        if not isinstance(spec, CalculatorSpec):
            raise TypeError(
                "CalculatorRegistry.create requires a CalculatorSpec instance."
            )
        if "worker" in spec.options:
            from .isolated import create

            return create(spec)
        provider = self.provider(spec.family)
        try:
            normalized = provider.normalize_spec(spec)
            if not isinstance(normalized, CalculatorSpec):
                raise CalculatorRegistryError(
                    f"Provider {provider.family!r} returned an invalid normalized specification."
                )
            controls: dict[str, Any] = {}
            if quiet:
                # Adapters opt in by explicitly accepting quiet=False. Keep
                # existing create(spec) providers on their original call path.
                request_quiet(provider.create, controls, adapter=True)
            return provider.create(normalized, **controls)
        except CalculatorError:
            raise
        except Exception as e:
            raise CalculatorBuildError(
                f"Provider '{provider.family}' failed to build calculator for spec: {spec.label()}. "
                f"Underlying error: {type(e).__name__}: {e}"
            ) from e


def validate_ase_options(model: str, options: Mapping) -> None:
    """Accept only self-contained built-in settings, including on offline replay."""
    allowed = {
        "EMT": ("asap_cutoff",),
        "LJ": ("epsilon", "sigma", "rc", "ro", "smooth"),
        "Morse": ("epsilon", "rho0", "r0", "rcut1", "rcut2"),
    }
    if model not in allowed:
        raise CalculatorSpecError(f"Unknown ASE calculator model {model!r}.")
    if model == "EMT" and set(options) == {"worker"}:
        # Isolated EMT uses a registered runtime and no model parameters.
        worker = options["worker"]
        if (isinstance(worker, Mapping) and worker.get("format") == "builtin"
                and worker.get("task") == "EMT" and worker.get("dtype") == "float64"
                and isinstance(worker.get("runtime"), Mapping)):
            return
        raise CalculatorSpecError("Invalid ASE worker settings. Use Potential.isolated().")
    for key, value in options.items():
        if key not in allowed[model]:
            raise CalculatorSpecError(
                f"Unsupported ASE {model} option {key!r}. Use inline settings: "
                + ", ".join(allowed[model]) + "."
            )
        if key in ("smooth", "asap_cutoff"):
            if type(value) is not bool:
                raise CalculatorSpecError(f"ASE {model} {key} must be Boolean.")
        elif value is None and key in ("rc", "ro"):
            continue
        elif isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0 or (
            value == 0 and key not in ("epsilon", "ro", "rcut1")
        ):
            raise CalculatorSpecError(f"Invalid numeric ASE {model} option {key!r}.")
    if model == "LJ" and options.get("smooth"):
        rc = options.get("rc") or 3 * options.get("sigma", 1.)
        if options.get("ro") is not None and options["ro"] >= rc:
            raise CalculatorSpecError("Smooth LJ requires ro < rc.")
    if model == "Morse" and options.get("rcut1", 1.9) >= options.get("rcut2", 2.7):
        raise CalculatorSpecError("Morse requires rcut1 < rcut2.")


def _validate_ase_spec(spec: Mapping) -> None:
    """Require evidence of the live neighbor policy omitted by ASE parameters."""
    validate_ase_options(spec["model"], spec["options"])
    if spec["model"] == "Morse" and spec.get("source") != _MORSE_NEIGHBORS:
        raise CalculatorSpecError(
            "Unverified Morse neighbor_list. Recalculate with the standard ASE neighbor list."
        )


class ASEProvider(CalculatorProvider):
    """Provider for lightweight ASE built-in calculators (e.g. EMT)."""

    VALID_MODELS: tuple[str, ...] = ("EMT", "LJ", "Morse")
    DEFAULT_MODEL: str = "EMT"

    @property
    def family(self) -> str:
        return "ase"

    def describe(self) -> str:
        return "ASE built-in calculators (emt/lj/morse/...); intended for testing and baselines."

    def required_extras(self) -> tuple[str, ...]:
        return ("ase",)

    def is_available(self) -> bool:
        return importlib.util.find_spec("ase") is not None

    def list_models(self) -> tuple[str, ...]:
        return self.VALID_MODELS

    def create(self, spec: CalculatorSpec) -> Any:
        if not self.is_available():
            raise OptionalDependencyError(
                "ASE is required to build 'ase' calculators. Please install ase."
            )

        model = spec.model
        if model not in self.VALID_MODELS:
            raise CalculatorSpecError(
                f"Unknown ASE calculator model {model!r}. "
                f"Supported models are: {', '.join(self.VALID_MODELS)}."
            )

        options = spec.options_dict()
        validate_ase_options(model, options)
        if model == "EMT":
            from ase.calculators.emt import EMT

            runtime = EMT(**options)
            return runtime

        if model == "LJ":
            from ase.calculators.lj import LennardJones

            runtime = LennardJones(**options)
            return runtime

        if model == "Morse":
            from ase.calculators.morse import MorsePotential

            runtime = MorsePotential(**options)
            return runtime

        raise AssertionError("Validated ASE model was not dispatched.")


_DEFAULT_REGISTRY: CalculatorRegistry | None = None


def default_registry() -> CalculatorRegistry:
    """Return a process-global registry with calm's built-in providers registered."""
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        reg = CalculatorRegistry()
        reg.register(ASEProvider())

        # Provider classes are import-light; optional backend imports happen only
        # inside provider ``create`` methods. A broken provider module is a CALM
        # defect and must not be hidden by partial registry construction.
        from .providers import (
            CHGNetProvider,
            GRACEProvider,
            LAMMPSProvider,
            MACEProvider,
        )

        reg.register(MACEProvider())
        reg.register(CHGNetProvider())
        reg.register(GRACEProvider())
        reg.register(LAMMPSProvider())

        _DEFAULT_REGISTRY = reg
    return _DEFAULT_REGISTRY
