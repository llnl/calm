"""Public Potential facade.

``Potential`` is a lightweight specification until ``calculator()`` or
``validate()`` is called. This keeps imports cheap and prevents accidental model
initialization during API exploration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from os import PathLike
from typing import Any, Mapping


@dataclass(frozen=True)
class Potential:
    """Describe a calculator or machine-learned interatomic potential lazily.

    The facade stores provider, model, device, and provider-specific options
    without importing or initializing the underlying calculator. Construction is
    deferred until ``calculator()``, ``validate()``, or another calculator-
    backed workflow is invoked.

    ``quiet=True`` requests less output from providers with a local control.
    Explicit provider options take precedence. Imports and other third-party
    output may still be visible. CALM leaves application output untouched.

    Successful construction establishes runtime availability only. It does not by
    itself establish scientific suitability for a material system.
    """

    family: str
    model: str | None = None
    device: str = "cpu"
    options: Mapping[str, Any] | None = None
    quiet: bool = False
    _binding: Any = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        from calm.calculators.spec import CalculatorSpec

        snapshot = CalculatorSpec(
            family=self.family,
            model=self.model or "unspecified",
            device=self.device,
            options={} if self.options is None else self.options,
        )
        if "worker" in snapshot.options:
            worker = snapshot.options["worker"]
            if not isinstance(worker, Mapping) or worker.get("dtype") not in ("float32", "float64"):
                raise ValueError("Use Potential.isolated() to register a worker.")
        # CalculatorSpec recursively freezes JSON-like mappings/sequences and
        # validates finite values. Retain its private immutable tree here.
        object.__setattr__(self, "options", snapshot.options)

    @property
    def name(self) -> str:
        return f"{self.family}:{self.model}" if self.model else str(self.family)

    @classmethod
    def isolated(
        cls,
        family: str,
        *,
        prefix: str | PathLike,
        checkpoint: str | PathLike | None = None,
        device: str = "cpu",
        dtype: str = "float64",
        head: str | None = None,
        timeout: float = 120.0,
    ) -> "Potential":
        """Register a trusted local prefix and snapshot its runtime and model.

        Probe the prefix immediately. Model construction waits for calculator
        use. The deadline in seconds applies to each worker exchange. Register
        again after restarting Python, including before reusing a saved spec.
        Explicit calculator() callers own the worker and must call close().
        """
        from .isolated import register

        return register(prefix, family, checkpoint, device, dtype, head, timeout)

    @classmethod
    def grace(
        cls,
        model: str = "GRACE-1L-OMAT",
        *,
        device: str = "cpu",
        quiet: bool = False,
        **kwargs,
    ) -> "Potential":
        return cls("grace", model, device=device, options=dict(kwargs), quiet=quiet)

    @classmethod
    def mace(
        cls,
        model: str = "medium-mpa-0",
        *,
        device: str = "cpu",
        quiet: bool = False,
        **kwargs,
    ) -> "Potential":
        return cls("mace", model, device=device, options=dict(kwargs), quiet=quiet)

    @classmethod
    def from_ase(
        cls, calculator: Any, *, name: str = "ase-calculator", quiet: bool = False
    ) -> "Potential":
        raise TypeError(
            "Potential.from_ase is not supported: use calculator= with the live "
            "ASE instance for one synchronous operation."
        )

    @classmethod
    def available(cls):
        from calm.calculators.api import list_providers

        return tuple(list_providers())

    @classmethod
    def info(cls, name: str) -> dict[str, Any]:
        return {"name": name, "available_providers": cls.available()}

    def to_spec(self) -> dict[str, Any]:
        """Return the exact current CalculatorSpec mapping without importing backends."""

        from calm.calculators.spec import CalculatorSpec, _MORSE_NEIGHBORS

        return {
            "schema_version": 1,
            "family": self.family,
            "model": self.model,
            "version": None,
            "source": _MORSE_NEIGHBORS if (self.family, self.model) == ("ase", "Morse") else None,
            "device": self.device,
            "dtype": self.options["worker"]["dtype"] if "worker" in self.options else None,
            "options": (
                CalculatorSpec(
                    family=self.family,
                    model=self.model or "unspecified",
                    device=self.device,
                    options=self.options,
                ).options_dict()
            ),
        }

    def calculator(self):
        # Each explicit request constructs an independent runtime. The immutable
        # specification never owns or caches a mutable calculator instance.
        from calm.calculators.runtime import _construct_from_snapshot
        from calm.calculators.spec import CalculatorSpec

        return _construct_from_snapshot(CalculatorSpec.from_dict(self.to_spec()), self)

    def identity(self) -> dict[str, Any]:
        """Return calculator evidence for comparison with saved calculations."""
        from calm.calculators.runtime import operation_calculator_identity

        return operation_calculator_identity(potential=self)

    def unsupported_elements(self, structure: Any) -> tuple[str, ...] | None:
        """Return known unsupported symbols, or None when coverage is unknown."""
        self.check()
        if self.family != "ase" or self.model != "EMT":
            return None
        from ase.calculators.emt import parameters

        atoms = (structure.to_ase() if hasattr(structure, "to_ase")
                 else getattr(structure, "atoms", structure))
        symbols = atoms.get_chemical_symbols() if hasattr(atoms, "get_chemical_symbols") else atoms
        return tuple(sorted(set(symbols) - parameters.keys()))

    def check(
        self, structure: Any | None = None, *, elements: list[str] | None = None
    ) -> bool | None:
        """Check construction alone or return True, False or unknown for coverage."""
        if elements is None and structure is None:
            from .runtime import resolve_calculator

            with resolve_calculator(potential=self):
                return True
        missing = self.unsupported_elements(elements if elements is not None else structure)
        return None if missing is None else not missing

    def validate(
        self, structure: Any | None = None, *, elements: list[str] | None = None
    ) -> "Potential":
        """Require construction and, if specified, confirmed element coverage."""
        supported = self.check(structure, elements=elements)
        if supported is None:
            raise ValueError("Element coverage is unknown. Check the provider's model documentation.")
        if not supported:
            raise ValueError("Unsupported elements. Inspect potential.unsupported_elements(structure).")
        return self

    def supports(self, structure: Any) -> bool | None:
        """Return True, False or None for unknown coverage. Provider errors propagate."""
        return self.check(structure)

    def fingerprint(self) -> str:
        from calm.calculators.spec import CalculatorSpec

        return CalculatorSpec.from_dict(self.to_spec()).fingerprint()
