"""Conservative reuse of verified project calculations and campaign stages."""

from __future__ import annotations

from hashlib import sha256
from types import CodeType
from pathlib import Path

from calm.exceptions import ProjectPersistenceError
from calm.interface.refinement import registry_search, relaxation, scan
from calm.interface.settings import EnergySettings, RelaxSettings
from calm.operations import retention
from calm.operations.implementation import runtime
from calm.operations.observation import observe_with
from calm.project.recording import Recorder
from calm.project.storage import codecs, history
from calm.serialization.json import canonical_json

UNKNOWN = "calculator provider does not expose verifiable runtime resource compatibility evidence; checkpoint reexecuted"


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
    if potential is None or potential.family != "ase":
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


def geometry_proof(stage, effective, inputs, outputs):
    from calm.interface.pipeline import construct_candidate_interface
    from calm.interface.search import search_interfaces

    keys = _routine_keys(
        [search_interfaces if stage == "search" else construct_candidate_interface]
    )
    if not inputs or not outputs or None in inputs or None in outputs or not keys:
        return None
    body = [stage, effective.to_dict(), inputs, outputs, runtime(), keys]
    return sha256(canonical_json(body).encode()).hexdigest()


def _complete_batch(rows, declaration_id):
    """Require contiguous completed items with the same declaration and evidence."""
    return bool(rows) and all(
        row["status"] == "completed"
        and row["input_declaration_id"] == declaration_id
        and row["item_ordinal"] == i
        and row["diagnostics"] == rows[0]["diagnostics"]
        for i, row in enumerate(rows)
    )


def _build_output_matches(project, candidate, interface, settings) -> bool:
    from calm.interface.model import Interface
    from calm.interface.pipeline import _effective_candidate_build_settings

    if not isinstance(interface, Interface) or interface.candidate is None:
        return False
    effective = _effective_candidate_build_settings(settings)
    # Compare JSON-native effective controls: storage represents translation
    # tuples as arrays, and the builder resolves partition aliases and registry.
    return (interface.candidate.scientific_id == candidate.scientific_id
            and interface.candidate.occurrence_id == candidate.occurrence_id
            and canonical_json(interface.settings.to_dict()) == canonical_json(effective.to_dict())
            and interface.stage == "built"
            and project._stored_content_id(interface) is not None)


def resume_geometry(project, campaign, index, stage, source_id, run_id, search, rows):
    """Verify the search or ordered build batch before writing a reuse checkpoint."""
    from calm.project.campaign_declarations import CampaignStageOutcome

    changed = "geometric input, output or implementation changed"
    if not _complete_batch(rows, campaign.declaration_id):
        return None, changed
    case = campaign.cases[index]
    effective = campaign.effective_settings[index]
    details = rows[0]["diagnostics"]
    output_ids = [row["output_content_id"] for row in rows]
    if stage == "search":
        inputs = (case.surface_a, case.surface_b)
        input_ids = [project._stored_content_id(surface) for surface in inputs]
        input_id = None
    else:
        if output_ids != details.get("outputs"):
            return None, changed
        input_id = project._stored_content_id(search)
        input_ids = [input_id]
    if not details.get("proof") or geometry_proof(stage, effective, input_ids, output_ids) != details["proof"]:
        return None, changed
    if stage == "build":
        if input_id is None or any(row["input_content_id"] != input_id for row in rows):
            return None, "exact upstream search content changed; build checkpoint reexecuted"
        inputs = project._selection_for_search(search, effective.build_selection, effective.build_settings)
        if details.get("selected_occurrence_ids") != [item.occurrence_id for item in inputs]:
            return None, "source search/build selection differs; build checkpoint reexecuted"

    outputs = tuple(codecs.decode_stored_record(project._store.read_content(cid)) for cid in output_ids)
    if stage == "search":
        if len(outputs) != 1:
            raise ProjectPersistenceError("Successful search checkpoint does not contain exactly one result.")
    elif len(outputs) != len(inputs) or any(
        not _build_output_matches(project, candidate, built, effective.build_settings)
        for candidate, built in zip(inputs, outputs, strict=True)
    ):
        return None, "saved built Interface differs from selected recipe"

    project._write_stage_checkpoint(
        run_id, index, stage, campaign.declaration_id,
        input_id=input_id, outputs=tuple(output_ids), status="completed",
        diagnostics=dict(details, reused_from_run=source_id),
    )
    return CampaignStageOutcome(
        stage, "completed", inputs=inputs, results=outputs, reused=True, source_run_id=source_id,
    ), None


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


def _find(project, interface, operation, settings, level, decision):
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
            if result_id is None:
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


def calculate(project, interface, operation, settings, reuse, level):
    from calm.interface.model import Interface

    store = project._store
    store.ensure_writable()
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
                )
        with observe_with(
            Recorder(project, "default", decision=decision, previous=value)
        ):
            return function(interface, settings=settings, potential=project.potential)


def stage_proof(project, stage, effective, inputs, outputs):
    """Bind all ordered evidence to the current settings and implementation."""
    from calm.interface.energy import standalone

    functions = []
    if stage == "refine":
        if effective.strain_settings is not None:
            functions.append(scan.scan_strain_partition)
        if effective.registry_settings is not None:
            functions.append(registry_search.search_registry)
    elif stage == "relax":
        functions = [relaxation.relax_interface]
    else:
        functions = [relaxation.evaluate_energy]
        if effective.energy_convention is not None:
            functions.extend(
                [
                    standalone.derive_interfacial_energy,
                    standalone.manual_reference_energies
                    if effective.reference_settings is not None
                    else standalone.evaluate_reference_energies,
                ]
            )
    identity = _identity(project._store.scope, functions)
    if not identity or not inputs or None in inputs or not outputs or None in outputs:
        return None
    controls = dict(
        stage=stage,
        settings=effective.to_dict(),
        inputs=inputs,
        outputs=outputs,
        retention=retention.requested_level() if stage == "relax" else "final",
        **identity,
    )
    return dict(
        **identity, digest=sha256(canonical_json(controls).encode()).hexdigest()
    )


def energy_targets(case, outcomes, build_inputs):
    for upstream in reversed(outcomes):
        if (
            upstream.stage in {"build", "refine", "relax"}
            and upstream.status == "completed"
        ):
            return build_inputs if upstream.stage == "refine" else upstream.results
    return case.initial_relaxations or case.initial_interfaces


def resume_stage(
    project, campaign, case_index, stage, source_id, run_id, outcomes, build_inputs, rows
):
    from calm.project.campaign_declarations import CampaignStageOutcome

    case = campaign.cases[case_index]
    effective = campaign.effective_settings[case_index]
    store = project._store
    if not _complete_batch(rows, campaign.declaration_id):
        return None, "incomplete or inconsistent stage; checkpoint reexecuted"
    details = rows[0]["diagnostics"]
    if not details.get("proof"):
        return None, UNKNOWN
    inputs = (
        energy_targets(case, outcomes, build_inputs)
        if stage == "energy"
        else project._campaign_stage_inputs(stage, case, outcomes, build_inputs)
    )
    input_ids = [project._stored_content_id(item) for item in inputs]
    output_ids = [row["output_content_id"] for row in rows]
    proof = stage_proof(project, stage, effective, input_ids, output_ids)
    if proof != details["proof"] or input_ids != details["input_content_ids"]:
        return (
            None,
            "different inputs, settings, implementation or evidence; checkpoint reexecuted",
        )
    if stage == "energy":
        expected = [
            cid
            for cid in input_ids
            for _ in range(3 if effective.energy_convention else 1)
        ]
    else:
        expected = [input_ids[0]] * len(rows)
    if expected != [row["input_content_id"] for row in rows]:
        return None, "different target membership; checkpoint reexecuted"
    outputs = tuple(
        codecs.decode_stored_record(store.read_content(cid)) for cid in output_ids
    )
    if stage in ("refine", "relax"):
        reason = project._calculator_checkpoint_ineligibility(
            stage,
            rows[0],
            outputs,
            effective,
            case,
            inputs,
            verified_ids=(input_ids, output_ids),
        )
        if reason:
            return None, reason
    if stage == "relax" and not all(
        _adequate(item, retention.requested_level()) for item in outputs
    ):
        return None, "insufficient retained relaxation evidence; checkpoint reexecuted"
    if stage == "energy" and not all(
        _adequate(item, "final")
        for item in outputs
        if isinstance(item, relaxation.EnergyResult)
    ):
        return None, "insufficient retained energy evidence; checkpoint reexecuted"
    diagnostics = dict(
        details, reused_from_run=source_id, resume_ineligible_reason=None
    )
    store.write_campaign_stage_checkpoint(
        run_id=run_id,
        case_ordinal=case_index,
        stage=stage,
        checkpoints=tuple(
            dict(row, run_id=run_id, diagnostics=diagnostics) for row in rows
        ),
    )
    return CampaignStageOutcome(
        stage,
        "completed",
        inputs=tuple(inputs),
        results=outputs,
        reused=True,
        source_run_id=source_id,
    ), None
