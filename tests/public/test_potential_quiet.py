from __future__ import annotations

import importlib
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

from calm.calculators.exceptions import CalculatorBuildError
from calm.calculators.potential import Potential


@pytest.mark.parametrize("outcome", ["success", "failure"])
def test_quiet_construction_keeps_host_output_and_state(outcome):
    # A regression can redirect even pytest's file descriptors. Isolate the
    # process and make the constructor wait for a concurrent host writer.
    probe = """
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from calm import Potential
from calm.calculators.exceptions import CalculatorBuildError
from calm.calculators.registry import ASEProvider

root = logging.getLogger()
root.setLevel(logging.INFO)
handler = logging.StreamHandler(sys.stderr)
root.addHandler(handler)
providers = [logging.getLogger(name) for name in
             ('absl', 'tensorflow', 'torch', 'grpc', 'mace', 'chgnet', 'grace')]
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '1'

def state():
    return (root.level, tuple(root.handlers), handler.level,
            [logger.level for logger in providers], dict(os.environ),
            sys.stdout, sys.stderr, os.fstat(1)[:3], os.fstat(2)[:3])

def host():
    print('host stdout', flush=True)
    print('host stderr', file=sys.stderr, flush=True)
    logging.getLogger('host').info('host info')
    return state()

before = state()
during = []
error = CalculatorBuildError('controlled failure')
runtime = object()

def create(spec):
    during.append(pool.submit(host).result(timeout=5))
    if sys.argv[1] == 'failure':
        raise error
    return runtime

with ThreadPoolExecutor(max_workers=1) as pool, patch.object(ASEProvider, 'create', side_effect=create) as build:
    try:
        result = Potential('ase', 'EMT', quiet=True).calculator()
    except CalculatorBuildError as caught:
        assert sys.argv[1] == 'failure' and caught is error
    else:
        assert sys.argv[1] == 'success' and result is runtime
    build.assert_called_once()
    assert state() == before
    assert during == [before]
"""
    child = subprocess.run(
        [sys.executable, "-c", probe, outcome],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True, text=True, timeout=30,
    )
    assert child.returncode == 0, child.stderr
    assert child.stdout.splitlines() == ["host stdout"]
    assert child.stderr.splitlines() == ["host stderr", "host info"]


def test_potential_creation_does_not_import_calculators():
    # The lightweight package owns Potential and its spec. Constructing them
    # must not load the registry, adapters or calculator backends.
    child = subprocess.run(
        [sys.executable, "-c", """
import sys
from calm import Potential
Potential.grace(quiet=True)
Potential.mace(quiet=True)
backends = {'calm.calculators.providers', 'calm.calculators.registry',
            'ase.calculators.emt', 'tensorpotential', 'mace', 'chgnet'}
assert not backends.intersection(sys.modules), backends.intersection(sys.modules)
"""],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True, text=True, timeout=30,
    )
    assert child.returncode == 0, child.stderr


def test_potential_calculator_uses_registry_with_quiet(monkeypatch):
    called = {}

    def make_calculator(spec, *, quiet):
        assert quiet is True
        called["made"] = True
        return "FAKE_CALC"

    calculator_api = importlib.import_module("calm.calculators.api")
    monkeypatch.setattr(calculator_api, "make_calculator", make_calculator)

    p = Potential.grace("GRACE-1L-OMAT", device="cpu", quiet=True)
    calc = p.calculator()
    assert calc == "FAKE_CALC"
    assert called.get("made") is True
    assert not any(hasattr(value, "calculate") for value in vars(p).values())


def test_validate_is_the_only_eager_validation_method(monkeypatch):
    def make_calculator(spec, *, quiet):
        assert quiet is True
        return "FAKE_CALC"

    calculator_api = importlib.import_module("calm.calculators.api")
    monkeypatch.setattr(calculator_api, "make_calculator", make_calculator)

    p = Potential.grace("GRACE-1L-OMAT", device="cpu", quiet=True)
    assert p.validate() is p
    assert not hasattr(Potential, "require")


def test_potential_to_spec_preserves_provider_options() -> None:
    potential = Potential.mace(
        "medium-mpa-0",
        device="cuda",
        stress=False,
        dispersion=True,
    )

    assert potential.to_spec() == {
        "schema_version": 1,
        "family": "mace",
        "model": "medium-mpa-0",
        "version": None,
        "source": None,
        "device": "cuda",
        "dtype": None,
        "options": {"stress": False, "dispersion": True},
    }


@pytest.mark.parametrize("family", ["grace", "mace"])
def test_backend_quiet_switch_preserves_model_and_options(monkeypatch, family):
    from calm.calculators.registry import default_registry

    package, module, function = (
        ("tensorpotential", "calculator", "grace_fm") if family == "grace"
        else ("mace", "calculators", "mace_mp")
    )
    provider = default_registry().provider(family)
    monkeypatch.setattr(provider, "is_available", lambda: True)
    backend = ModuleType(f"{package}.{module}")

    def factory(model, *, quiet=False, **kwargs):
        return model, quiet, kwargs

    setattr(backend, function, factory)
    monkeypatch.setitem(sys.modules, package, ModuleType(package))
    monkeypatch.setitem(sys.modules, backend.__name__, backend)
    potential = Potential(family, provider.DEFAULT_MODEL, quiet=True)
    model, quiet, options = potential.calculator()
    assert model == provider.DEFAULT_MODEL and quiet is True
    assert options == ({"device": "cpu", "stress": True} if family == "mace" else {})


def test_mace_default_matches_provider_model_name() -> None:
    assert Potential.mace().model == "medium-mpa-0"


def test_quiet_potential_construction_failure_is_not_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calculator_api = importlib.import_module("calm.calculators.api")
    calls = 0

    def fail(spec, *, quiet):
        nonlocal calls
        assert quiet is True
        del spec
        calls += 1
        raise CalculatorBuildError("construction failed")

    monkeypatch.setattr(calculator_api, "make_calculator", fail)
    with pytest.raises(CalculatorBuildError, match="construction failed"):
        Potential.grace(quiet=True).calculator()
    assert calls == 1


def test_external_ase_potential_has_live_identity_but_no_persisted_spec() -> None:
    calculator = type(
        "ExternalCalculator",
        (),
        {"parameters": {"cutoff": 4.5}},
    )()
    with pytest.raises(TypeError, match="calculator="):
        Potential.from_ase(calculator, name="external")


def test_support_queries_preserve_provider_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    potential = Potential.grace(quiet=True)

    def fail_check(self, structure=None, *, elements=None):
        del self, structure, elements
        raise CalculatorBuildError("provider construction failed")

    monkeypatch.setattr(Potential, "check", fail_check)

    with pytest.raises(CalculatorBuildError, match="provider construction failed"):
        potential.supports(object())
    with pytest.raises(CalculatorBuildError, match="provider construction failed"):
        potential.unsupported_elements(object())


def test_coverage_is_distinct_from_construction(monkeypatch):
    import calm
    from ase import Atoms
    from calm.calculators.providers import GRACEProvider

    emt = calm.Potential("ase", "EMT")
    assert emt.supports(Atoms("CuNi")) is True and emt.unsupported_elements(Atoms("CuNi")) == ()
    assert emt.supports(Atoms("LiF")) is False
    assert "Li" in emt.unsupported_elements(Atoms("LiF"))
    with pytest.raises(ValueError, match="Unsupported"):
        emt.validate(elements=["Li", "F"])
    lj = calm.Potential("ase", "LJ")
    assert lj.check() is True
    assert lj.supports(Atoms("Cu")) is lj.unsupported_elements(Atoms("Cu")) is None
    with pytest.raises(ValueError, match="unknown"):
        lj.validate(Atoms("Cu"))
    monkeypatch.setattr(GRACEProvider, "is_available", lambda self: False)
    with pytest.raises(calm.ProviderUnavailableError):
        calm.Potential.grace().supports(Atoms("Cu"))
    assert calm.generate_surfaces(calm.tutorial_structure("cu"), miller=(1, 0, 0), layers=2).one().to_ase()
