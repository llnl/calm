"""Exact runtime construction helpers for calculator-backed workflows."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from .spec import CalculatorSpec
from .identity import resolved_spec_identity_evidence



@dataclass(frozen=True, slots=True)
class ResolvedCalculator:
    """Calculator borrowed or constructed for one synchronous operation.

    ``calculator`` is a live runtime, never a scientific snapshot. Direct ASE
    instances are borrowed and remain caller-owned. Provider-backed Potential
    instances are constructed for this resolution scope and are not cached or
    attached to the Potential value.
    """

    calculator: Any
    ownership: str
    evidence: dict[str, Any]
    _release: Any = None

    def close(self) -> None:
        """Release an owned runtime using its provider-supported lifecycle."""
        if self.ownership != "owned" or self._release is None:
            return
        release = self._release
        object.__setattr__(self, "_release", None)
        release()

    def __del__(self):
        # Fallback for owned runtimes returned by the lower-level resolver.
        # Normal callers should use the context manager so cleanup timing is
        # deterministic; borrowed calculators are never closed here.
        try:
            self.close()
        except Exception:
            pass


def _evaluation_caches(calculator: Any) -> tuple[Any, ...]:
    """Check the entire ASE combination before changing any member."""
    from ase.calculators.calculator import BaseCalculator
    from ase.calculators.loggingcalc import LoggingCalculator
    from ase.calculators.mixing import LinearCombinationCalculator
    from ase.calculators.singlepoint import SinglePointCalculator

    from .exceptions import CalculatorExecutionError

    if isinstance(calculator, SinglePointCalculator):
        raise CalculatorExecutionError(
            "SinglePointCalculator stores previous results. Supply a calculator that can recompute them."
        )
    if isinstance(calculator, LoggingCalculator):
        return (calculator, *_evaluation_caches(calculator.calculator))
    if isinstance(calculator, LinearCombinationCalculator):
        return (calculator, *(cache for child in calculator.mixer.calcs for cache in _evaluation_caches(child)))
    return (calculator,) if isinstance(calculator, BaseCalculator) else ()


def clear_calculator_cache(calculator: Any) -> None:
    """Drop ASE state, including partial results left by failed proposals."""
    for cache in _evaluation_caches(calculator):
        # Match ASE BaseCalculator.get_property's changed-structure path.
        # Its default comparison omits tags and some other provider inputs.
        # Do not call provider-specific reset hooks or close borrowed runtimes.
        cache.atoms = None
        cache.results = {}


def attach_calculator(atoms: Any, calculator: Any) -> None:
    """Start an independent ASE evaluation on a detached working structure."""
    clear_calculator_cache(calculator)
    atoms.calc = calculator


@contextmanager
def resolve_calculator(*, calculator: Any = None, potential: Any = None):
    """Resolve exactly one direct ASE calculator or reusable Potential.

    The yielded value is intended for a single synchronous operation. Callers
    must attach it only to detached working ASE Atoms and must not close a
    borrowed calculator. No process-wide cache, provider fallback, or thread
    sharing guarantee is introduced.
    """

    if potential is not None and calculator is None:
        resolved = create_calculator_from_potential(potential)
    else:
        resolved = resolve_calculator_inputs(calculator=calculator, potential=potential)
    try:
        yield resolved
    finally:
        resolved.close()


def resolve_calculator_inputs(
    *,
    calculator: Any = None,
    potential: Any = None,
    require_identified: bool = False,
    allow_unknown: bool = True,
):
    """Return a borrowed direct calculator or a freshly constructed Potential runtime.

    This non-context variant is useful for clients whose normal control flow
    already scopes one synchronous operation. The caller must not close a
    borrowed calculator and must not retain the returned live runtime as domain
    state. It never mutates or caches a runtime on the Potential.
    """

    if (calculator is None) == (potential is None):
        raise ValueError("Provide exactly one of calculator= or potential=.")

    from ase.calculators.calculator import BaseCalculator

    from .exceptions import CalculatorFingerprintError
    from .identity import calculator_identity_evidence

    if calculator is not None:
        if not isinstance(calculator, BaseCalculator):
            if not require_identified:
                raise TypeError("calculator must be an ASE Calculator instance.")
        if isinstance(calculator, BaseCalculator):
            _evaluation_caches(calculator)  # Reject snapshots before entering a scan.
            evidence = calculator_identity_evidence(calculator)
        else:
            from .identity import get_calculator_uid

            uid = get_calculator_uid(calculator)
            evidence = {
                "status": "identified",
                "calculator_uid": uid,
                "spec": None,
                "family": None,
                "model": None,
                "options": None,
                "limitation": "Explicit calculator UID only; no reconstructible configuration is recorded.",
            }
        if (require_identified or not allow_unknown) and evidence["status"] == "unknown":
            raise CalculatorFingerprintError(
                "Cannot establish the direct calculator identity required by this operation. "
                + str(evidence["limitation"])
            )
        return ResolvedCalculator(
            calculator=calculator,
            ownership="borrowed",
            evidence=evidence,
        )

    from calm.calculators.potential import Potential

    if not isinstance(potential, Potential):
        raise TypeError("potential must be a Potential specification.")
    return create_calculator_from_potential(potential)


def _provider_release(runtime: Any, spec: CalculatorSpec):
    """Return cleanup only when the provider declares its lifecycle hook."""
    release_name = getattr(runtime, "calm_release_method", None)
    if release_name is None and spec.family == "lammps":
        release_name = "clean"
    if isinstance(release_name, str):
        cleaner = getattr(runtime, release_name, None)
        if callable(cleaner):
            stage = getattr(runtime, "_calm_lammps_stage", None)
            if stage is not None:
                def release():
                    try:
                        cleaner()
                    finally:
                        stage()
                return release
            return cleaner
    return None


def _construct_from_snapshot(spec: CalculatorSpec, potential: Any) -> Any:
    """Use the same spec for execution and evidence, including local workers."""
    if potential._binding is not None:
        from .isolated import create

        return create(spec, potential._binding)
    return construct_calculator(spec, quiet=potential.quiet)


def create_calculator_from_potential(potential: Any) -> ResolvedCalculator:
    """Construct one provider runtime from an immutable Potential snapshot."""
    from calm.calculators.potential import Potential

    if not isinstance(potential, Potential):
        raise TypeError("potential must be a Potential specification.")
    spec = CalculatorSpec.from_dict(potential.to_spec())
    evidence = resolved_spec_identity_evidence(spec)
    runtime = _construct_from_snapshot(spec, potential)
    release = _provider_release(runtime, spec)
    if spec.family == "lammps":
        staged = getattr(runtime, "_calm_lammps_resource_sha256", {})
        expected = evidence.get("resource_sha256", {})
        if staged != expected:
            from .exceptions import CalculatorSpecError

            if release is not None:
                if hasattr(runtime, "_calm_lammps_stage"):
                    release()
                else:
                    runtime.clean(force=True)
            changed = sorted(k for k in staged.keys() | expected.keys() if staged.get(k) != expected.get(k))
            raise CalculatorSpecError(f"LAMMPS inputs changed between identity capture and staging: {changed}")
    if spec.family == "lammps" and callable(getattr(runtime, "clean", None)):
        object.__setattr__(runtime, "calm_release_method", "clean")
    return ResolvedCalculator(
        calculator=runtime,
        ownership="owned",
        evidence=evidence,
        _release=release,
    )


def resolve_calculator_instance(
    *, calculator: Any = None, potential: Any = None
) -> ResolvedCalculator:
    """Return only a borrowed direct calculator without a lifetime scope.

    Provider-owned Potential runtimes must be consumed inside
    :func:`resolve_calculator` so any supported resource cleanup is honored.
    """
    resolved = resolve_calculator_inputs(calculator=calculator, potential=potential)
    if resolved.ownership == "owned":
        resolved.close()
        raise RuntimeError(
            "Use resolve_calculator() as a context manager for Potential-backed evaluation."
        )
    return resolved


def operation_calculator_identity(*, calculator: Any = None, potential: Any = None) -> dict[str, Any]:
    """Return immutable identity evidence without constructing Potential runtimes."""
    if (calculator is None) == (potential is None):
        raise ValueError("Provide exactly one of calculator= or potential=.")
    if potential is not None:
        from calm.calculators.potential import Potential

        if not isinstance(potential, Potential):
            raise TypeError("potential must be a Potential specification.")
        spec = CalculatorSpec.from_dict(potential.to_spec())
        return resolved_spec_identity_evidence(spec)
    from ase.calculators.calculator import BaseCalculator

    from .identity import calculator_identity_evidence

    if isinstance(calculator, BaseCalculator):
        evidence = calculator_identity_evidence(
            calculator, require_reconstructible=True
        )
        return evidence
    from .identity import get_calculator_uid
    from .exceptions import CalculatorFingerprintError

    try:
        return {
            "status": "identified",
            "calculator_uid": get_calculator_uid(calculator),
            "spec": None,
            "family": None,
            "model": None,
            "options": None,
            "limitation": "Explicit UID/configuration only; no ASE capabilities verified.",
        }
    except CalculatorFingerprintError:
        raise


def construct_calculator(
    spec: CalculatorSpec,
    *,
    quiet: bool = False,
) -> Any:
    """Construct exactly the requested calculator once.

    Output suppression is a presentation policy only. It never changes the
    selected provider, retries construction, or converts a construction failure
    into a fallback calculator.
    """

    if not isinstance(spec, CalculatorSpec):
        raise TypeError("construct_calculator requires a CalculatorSpec instance.")

    from .api import make_calculator

    return make_calculator(spec, quiet=True) if quiet else make_calculator(spec)
