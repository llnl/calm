"""Conservative reuse of verified project calculations."""

from __future__ import annotations

from hashlib import sha256
from types import CodeType
from pathlib import Path

from calm.exceptions import ProjectPersistenceError
from calm.interface.refinement import relaxation
from calm.interface.settings import EnergySettings, RelaxSettings
from calm.operations import retention
from calm.operations.implementation import runtime
from calm.operations.observation import observe_with
from calm.operations.reporting import current
from calm.project.recording import Recorder
from calm.project.storage import codecs, history
from calm.serialization.json import canonical_json

def _code_key(code):
    return [
        code.co_code.hex(),
        code.co_names,
        code.co_varnames,
        [
            _code_key(value)
            if isinstance(value, CodeType)
            else repr(value)
            if not isinstance(value, frozenset)
            else sorted(map(repr, value))
            for value in code.co_consts
        ],
    ]


def _routine_keys(functions):
    """Check every wrapper as well as the underlying package operation."""
    root = Path(__file__).resolve().parents[1]
    keys = []
    for operation in functions:
        seen = set()
        while operation is not None:
            code = getattr(operation, "__code__", None)
            if (
                not code
                or code in seen
                or not Path(code.co_filename).resolve().is_relative_to(root)
            ):
                return None
            seen.add(code)
            keys.append(_code_key(code))
            operation = getattr(operation, "__wrapped__", None)
    return sha256(canonical_json(keys).encode()).hexdigest()


def _identity(scope, functions):
    from calm.calculators.registry import ASEProvider, default_registry
    from calm.calculators import runtime as calculators

    potential = scope.potential
    # The code below verifies host ASE routines only. Isolated EMT runs
    # another interpreter, just like the MLIP workers.
    if potential is None or potential.family != "ase" or "worker" in potential.options:
        return None
    provider = default_registry().provider("ase")
    if type(provider) is not ASEProvider:
        return None
    keys = _routine_keys(
        [*functions, provider.create, calculators.construct_calculator]
    )
    if keys is None:
        return None
    from ase.calculators.emt import EMT
    from ase.calculators.lj import LennardJones
    from ase.calculators.morse import MorsePotential

    model = {"EMT": EMT, "LJ": LennardJones, "Morse": MorsePotential}[potential.model]
    methods = [
        getattr(method, "__code__", None)
        for method in (model.__init__, model.calculate)
    ]
    if None in methods:
        return None
    model_digest = sha256(
        canonical_json([_code_key(code) for code in methods]).encode()
    ).hexdigest()
    return dict(
        software=runtime(), scope=scope.digest, routines=keys, model=model_digest
    )


def _adequate(output, level):
    evidence = output.retained
    return (
        getattr(output, "converged", True)
        and evidence is not None
        and evidence.level == level
        and dict(evidence.software) == retention.software_versions()
        and (level == "final" or bool(evidence.history))
        and (
            level != "trajectory"
            or evidence.trajectory is not None
            and evidence.trajectory.verify() == "match"
        )
    )


def _find(project, interface, operation, settings, level, decision, bound):
    key = project._closure(interface)[1]
    store = project._store
    with store._reader() as conn:
        rows = conn.exec_driver_sql(
            """
          SELECT a.* FROM snapshot_edges e JOIN snapshots a ON a.content_id=e.owner_id
          WHERE e.dependency_id=? AND e.role='input:interface'
          AND a.kind='operation_attempt' ORDER BY a.rowid DESC""",
            (key,),
        )
        for row in rows:
            data, edges = history._metadata(conn, row)
            previous = data.get("reuse", {})
            if (
                data["operation"] != operation
                or data["status"] != "completed"
                or previous.get("source")
                or previous.get("identity") != decision["identity"]
                or canonical_json(data.get("settings"))
                != canonical_json(settings.to_dict())
            ):
                continue
            result_id = next(
                (cid for role, _, cid in edges if role == "output:result"), None
            )
            if result_id is None or (bound is not None and result_id != bound):
                continue
            record = store._read_graph(conn, result_id)
            if record["graph"][result_id]["dependencies"][0][2] != key:
                raise ProjectPersistenceError(
                    "Stored result belongs to a different interface."
                )
            value = codecs.decode_stored_record(record)
            if not isinstance(
                value,
                relaxation.EnergyResult
                if operation == "evaluate_energy"
                else relaxation.RelaxationResult,
            ):
                raise ProjectPersistenceError(
                    "Stored result type differs from the operation."
                )
            store.scope.check_evidence(value.calculator_evidence)
            if (
                _adequate(value, level)
                and value.settings.to_dict() == settings.to_dict()
            ):
                decision.update(
                    source=row.content_id,
                    attempt_id=data["attempt_id"],
                    reason="verified success",
                )
                return value
    decision["reason"] = "no compatible successful attempt with the requested evidence"
    return None


def calculate(project, interface, operation, settings, reuse, level, name=None):
    from calm.interface.model import Interface

    from calm.project.storage.store import SnapshotNameConflictError

    store = project._store
    store.ensure_writable()
    bound = None
    if name is not None:
        with store._reader() as conn:
            bound = store.destination(conn, name)
    if not isinstance(interface, Interface) or type(reuse) is not bool:
        raise TypeError("Provide an Interface and a Boolean reuse flag.")
    if operation == "evaluate_energy":
        function = relaxation.evaluate_energy
        cls = EnergySettings
        if level not in (None, "final"):
            raise ValueError(
                "Only relaxation supports history and trajectory retention."
            )
        level = "final"
    elif operation == "relax_interface":
        function = relaxation.relax_interface
        cls = RelaxSettings
    else:
        raise ValueError("Choose evaluate_energy or relax_interface.")
    settings = cls() if settings is None else settings
    if not isinstance(settings, cls):
        raise TypeError(f"Expected {cls.__name__}.")
    settings.validate()
    if project.potential is None:
        raise ProjectPersistenceError(
            "A geometry-only project cannot run calculator work."
        )
    identity = _identity(store.scope, [function])
    decision = dict(
        requested=reuse, identity=identity, reason="recomputation requested"
    )
    with retention.using(project._retention, retention=level, exclude=project.path):
        value = None
        if reuse:
            if identity is None:
                decision["reason"] = "unverified implementation or provider"
            else:
                value = _find(
                    project,
                    interface,
                    operation,
                    settings,
                    retention.requested_level(),
                    decision,
                    bound,
                )
        if bound is not None:
            if value is None or project._closure(value)[1] != bound:
                raise SnapshotNameConflictError(
                    f"{name!r} is already bound. Use reuse=True for verified identical work or choose a new name."
                )
        report = current("calculate")
        if report is not None:
            report.operation = operation
            if value is not None:
                report.reuse = "Reused verified result. Calculation skipped"
            else:
                if reuse:
                    report.reuse = "Recomputed. " + decision["reason"]
                report.start()
            report.diagnostic("reuse", requested=reuse, matched=value is not None, reason=decision["reason"])
        with observe_with(
            Recorder(project, "default", decision=decision, previous=value, name=name)
        ):
            return function(interface, settings=settings, potential=project.potential)
