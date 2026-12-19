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

        from calm.calculators.spec import CalculatorSpec

        return {
            "schema_version": 1,
            "family": self.family,
            "model": self.model,
            "version": None,
            "source": None,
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

    def check(
        self, structure: Any | None = None, *, elements: list[str] | None = None
    ) -> bool:
        if elements is None and structure is not None:
            atoms = (
                structure.to_ase()
                if hasattr(structure, "to_ase")
                else getattr(structure, "atoms", structure)
            )
            if hasattr(atoms, "get_chemical_symbols"):
                elements = sorted(set(atoms.get_chemical_symbols()))
        # Provider-specific elemental support is not yet centralized; for now
        # check only that the calculator can be constructed.
        from .runtime import resolve_calculator

        with resolve_calculator(potential=self):
            return True

    def validate(
        self, structure: Any | None = None, *, elements: list[str] | None = None
    ) -> "Potential":
        """Validate the potential by attempting to construct the underlying calculator.

        This is a public, descriptive API for examples and user code. It raises
        on failure and returns self on success to support fluent usage.
        """
        self.check(structure, elements=elements)
        return self

    def supports(self, structure: Any) -> bool:
        """Return true after exact provider validation.

        CALM does not yet own a provider-independent element-support registry.
        Configuration, dependency, and construction failures therefore
        propagate instead of being collapsed into a false support result.
        """

        self.check(structure)
        return True

    def unsupported_elements(self, structure: Any) -> tuple[str, ...]:
        self.check(structure)
        return ()

    def fingerprint(self) -> str:
        from calm.calculators.spec import CalculatorSpec

        return CalculatorSpec.from_dict(self.to_spec()).fingerprint()
