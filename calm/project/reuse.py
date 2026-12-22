"""Conservative reuse of verified project calculations."""

from __future__ import annotations

from hashlib import sha256
from types import CodeType
from pathlib import Path

from calm.exceptions import ProjectPersistenceError
from calm.bulk import optimization
from calm.bulk.material import Material
from calm.interface.refinement import registry_search, relaxation, scan
from calm.interface.settings import EnergySettings, RegistrySettings, RelaxSettings, StrainPartitionSettings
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


def _request(project, interface, operation, settings, level):
    from calm.interface.model import Interface

    operations = {
        "evaluate_energy": (relaxation.evaluate_energy, EnergySettings, relaxation.EnergyResult, "interface"),
        "relax_interface": (relaxation.relax_interface, RelaxSettings, relaxation.RelaxationResult, "input_interface"),
        "scan_strain_partition": (scan.scan_strain_partition, StrainPartitionSettings, scan.StrainPartitionScan,
                                  "source_interface"),
        "search_registry": (registry_search.search_registry, RegistrySettings, registry_search.RegistrySearchResult,
                            "source_interface"),
        "optimize_bulk": (optimization.optimize_bulk, optimization.BulkOptimizationSettings,
                          optimization.BulkOptimizationResult, "input_material"),
    }
    if operation not in operations:
        raise ValueError("Choose one of " + ", ".join(operations))
    function, cls, result_type, source = operations[operation]
    expected = Material if operation == "optimize_bulk" else Interface
    if not isinstance(interface, expected):
        raise TypeError(f"Provide a {expected.__name__}.")
    if operation not in ("optimize_bulk", "relax_interface"):
        if level not in (None, "final"):
            raise ValueError("Only relaxation and bulk optimization support history and trajectory retention.")
        level = "final"
    if settings is None and cls is not StrainPartitionSettings:
        settings = cls()
    if not isinstance(settings, cls):
        raise TypeError(f"Expected {cls.__name__}.")
    if operation != "optimize_bulk":
        settings.validate()
    if operation == "scan_strain_partition" and settings.resolve_metric() != "potential_energy_density_eV_per_A2":
        raise ValueError("Use standalone scan_strain_partition with an explicit convention for gamma.")
    if project.potential is None:
        raise ProjectPersistenceError(
            "A geometry-only project cannot run calculator work."
        )
    project._store.scope.check_potential(project.potential)
    return function, settings, result_type, source, level


def _assess(project, conn, interface, operation, request, bound, identity, name):
    """Use the original execution evidence. A recorded override is never proof."""
    _, settings, result_type, source, level = request
    store = project._store
    key = project._inspection_id(interface)
    expected = canonical_json(settings.to_dict())

    def inspect_result(cid):
        value = codecs.decode_stored_record(store._read_graph(conn, cid))
        if not isinstance(value, result_type):
            return None, "different operation"
        if project._inspection_id(getattr(value, source)) != key:
            return None, "different input geometry or occurrence"
        if canonical_json(value.settings.to_dict()) != expected:
            return None, "different settings"
        evidence = value.calculator if hasattr(value, "calculator") else value.calculator_evidence
        store.scope.check_evidence(evidence)
        if hasattr(value, "retained"):
            if not _adequate(value, level):
                return None, "unsuccessful result or incompatible retention evidence"
        elif value.status != "completed" or value.best_interface is None:
            return None, "incomplete calculation"
        return value, None

    if bound is not None:
        # A second calculation can produce identical bytes. Prefer the attempt
        # that bound this name, following any reuse link to the execution.
        producers = {}
        named = None
        for row in conn.exec_driver_sql(
            """SELECT a.* FROM snapshot_edges e JOIN snapshots a ON a.content_id=e.owner_id
               WHERE e.dependency_id=? AND e.role='output:result'
               AND a.kind='operation_attempt' ORDER BY a.rowid""", (bound,),
        ):
            data, edges = history._metadata(conn, row)
            if data["status"] != "completed":
                continue
            prior = data.get("reuse", {})
            if prior.get("accepted_reason"):
                continue
            origin = prior.get("source", row.content_id)
            if prior.get("source"):
                if ("source:reuse", 0, origin) not in edges:
                    raise ProjectPersistenceError("Reuse evidence lacks the original execution.")
            else:
                producers[origin] = (data, edges)
            if named is None and data.get("saved_name") == name:
                named = origin
        if named is None and len(producers) == 1:
            named = next(iter(producers))
        producer, links = producers.get(named, ({}, ()))
        origin = dict(source=named, attempt_id=producer.get("attempt_id"))
        value, problem = inspect_result(bound)
        if problem:
            return dict(decision="incompatible", reason=problem, **origin), None
        prior = producer.get("reuse", {}).get("identity")
        if prior is not None and (
            producer["operation"] != operation or canonical_json(producer.get("settings")) != expected
            or not any(role in ("input:interface", "input:material") and cid == key for role, _, cid in links)
        ):
            return dict(decision="incompatible", reason="different execution evidence", **origin), None
        if prior is None or identity is None:
            return dict(decision="unverifiable", reason="unverified implementation or provider", **origin), value
        if prior != identity:
            return dict(decision="incompatible", reason="implementation or provider changed", **origin), None
        return dict(decision="verified", reason="verified success", **origin), value

    # An unbound destination may reuse any verified execution for these inputs.
    rows = conn.exec_driver_sql(
        """SELECT a.* FROM snapshot_edges e JOIN snapshots a ON a.content_id=e.owner_id
           WHERE e.dependency_id=? AND e.role IN ('input:interface','input:material')
           AND a.kind='operation_attempt' ORDER BY a.rowid DESC""", (key,),
    )
    for row in rows:
        data, edges = history._metadata(conn, row)
        previous = data.get("reuse", {})
        if (data["operation"] != operation or data["status"] != "completed"
                or previous.get("source") or previous.get("accepted_reason")
                or identity is None or previous.get("identity") != identity
                or canonical_json(data.get("settings")) != expected):
            continue
        cid = next((cid for role, _, cid in edges if role == "output:result"), None)
        if cid is not None:
            value, problem = inspect_result(cid)
            if not problem:
                return dict(decision="verified", reason="verified success",
                            source=row.content_id, attempt_id=data["attempt_id"]), value
    reason = ("unverified implementation or provider" if identity is None else
              "no compatible successful attempt with the requested evidence")
    return dict(decision="missing", reason=reason), None


def check_reuse(project, interface, operation, settings, name, level):
    request = _request(project, interface, operation, settings, level)
    store = project._store
    with store._reader() as conn:
        bound = store.destination(conn, name)
        request = (*request[:-1], project._retention[0] if request[-1] is None else request[-1])
        if request[-1] not in ("final", "history", "trajectory"):
            raise ValueError("Choose final, history or trajectory retention.")
        if bound is None:
            return dict(decision="missing", reason="no saved result under this name", attempt_id=None, source=None)
        decision, _ = _assess(project, conn, interface, operation, request, bound,
                              _identity(store.scope, [request[0]]), name)
        return {"source": None, "attempt_id": None, **decision}


def calculate(project, interface, operation, settings, reuse, level, name=None, accept_unverified=None):
    from calm.project.storage.store import SnapshotNameConflictError

    store = project._store
    store.ensure_writable()
    if type(reuse) is not bool:
        raise TypeError("Provide a Boolean reuse flag.")
    if accept_unverified is not None and (not reuse or name is None or
            not isinstance(accept_unverified, str) or not accept_unverified.strip()):
        raise ValueError("Supply a nonempty reason with name and reuse=True.")
    request = _request(project, interface, operation, settings, level)
    function, settings, _, _, level = request
    identity = _identity(store.scope, [function])
    decision = dict(requested=reuse, identity=identity, reason="recomputation requested")
    with retention.using(project._retention, retention=level, exclude=project.path):
        value = None
        with store._reader() as conn:
            bound = None if name is None else store.destination(conn, name)
            if reuse:
                outcome, value = _assess(project, conn, interface, operation,
                                         (*request[:-1], retention.requested_level()), bound, identity, name)
                decision.update(outcome)
                if outcome["decision"] == "unverifiable":
                    if accept_unverified is None:
                        value = None
                    else:
                        decision["accepted_reason"] = accept_unverified.strip()
                if accept_unverified is not None and outcome["decision"] != "unverifiable":
                    raise ValueError("Only an unverifiable named result can be accepted explicitly.")
        if bound is not None and (value is None or project._inspection_id(value) != bound):
            raise SnapshotNameConflictError(
                f"{name!r} is already bound. {decision['reason']}. Check project.check_reuse() or use a new name."
            )
        report = current("calculate")
        if report is not None:
            report.operation = operation
            if value is not None:
                report.reuse = ("Accepted unverifiable result with recorded reason. Calculation skipped"
                                if "accepted_reason" in decision else "Reused verified result. Calculation skipped")
            else:
                if reuse:
                    report.reuse = "Recomputed. " + decision["reason"]
                report.start()
            report.diagnostic("reuse", requested=reuse, matched=value is not None, reason=decision["reason"])
        with observe_with(
            Recorder(project, "default", decision=decision, previous=value, name=name)
        ):
            return function(interface, settings=settings, potential=project.potential)
