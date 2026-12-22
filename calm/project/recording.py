"""Internal, synchronous publication of completed scientific calls and failures."""

from __future__ import annotations

from datetime import datetime, timezone
from inspect import signature
import platform
from typing import Any, Callable
from uuid import uuid4
from weakref import ref

import ase
from ase import Atoms
import numpy as np

from calm._version import __version__
from calm.bulk.material import Material
from calm.calculators.potential import Potential
from calm.exceptions import CALMError, ProjectPersistenceError
from calm.interface.model import InterfaceCandidate
from calm.interface.results import InterfaceSearchResult
from calm.slab.surface import SurfaceCollection
from calm.operations.observation import ObservableInput, suspended
from calm.operations.reporting import current
from calm.operations.retention import owning_attempt
from calm.project.storage.history import ATTEMPT
from calm.project.storage.store import SnapshotStore, StoredSnapshot, _normalize
from calm.serialization.json import json_native

POLICIES = ("explicit", "completed", "default", "comprehensive")


class Origins:
    """Keep exact loaded aliases and producer IDs only while their input lives."""

    def __init__(self):
        self._entries = {}

    def remember(self, value: Any, **source: Any) -> None:
        if isinstance(value, SurfaceCollection):
            for index, surface in enumerate(value):
                self.remember(surface, ordinal=index, **source)
            return
        if isinstance(value, InterfaceSearchResult) and len(value):
            # All candidates in a search share one privately owned ordered
            # surface pair. Keep a single weak key even for large populations.
            value = value[0]._surface_a
        if not isinstance(value, ObservableInput):
            return
        key = id(value)
        entries = self._entries
        entries[key] = (ref(value, lambda _: entries.pop(key, None)), source)

    def get(self, value: Any) -> dict | None:
        entry = self._entries.get(id(value))
        if entry is not None and entry[0]() is value:
            return entry[1]
        if isinstance(value, InterfaceCandidate):
            source = self.get(value._surface_a)
            if source is not None:
                return dict(source, ordinal=value.origin["ordinal"])
        return None


def _settings(value: Any) -> Any:
    """Only serialize explicit scientific settings, never a live calculator."""
    if isinstance(value, Potential):
        return value.to_spec()
    if type(value).__module__.startswith("calm.") and hasattr(value, "to_dict"):
        value = value.to_dict()
    try:
        return json_native(value)
    except (ValueError, TypeError):
        return {"type": f"{type(value).__module__}.{type(value).__qualname__}"}


def _arguments(
    operation: Callable, args: tuple, kwargs: dict, result: Any
) -> tuple[dict, dict]:
    try:
        arguments = signature(operation).bind_partial(*args, **kwargs).arguments
    except TypeError:
        # Preserve diagnostics for invalid call signatures.
        arguments = dict(kwargs)
    inputs, requested = {}, {}
    for role, value in arguments.items():
        if role == "material" and isinstance(value, Atoms):
            if isinstance(result, SurfaceCollection) and len(result):
                value = result[0].material
            elif hasattr(result, "input_material"):
                value = result.input_material
            else:
                try:
                    value = Material.from_ase(value)
                except (CALMError, ValueError, TypeError):
                    # Invalid raw inputs have no valid scientific snapshot.
                    pass
        if isinstance(value, ObservableInput):
            inputs["candidate" if role == "self" else role] = value
        elif role == "controls" and isinstance(value, dict):
            requested.update(
                {
                    key: _settings(item)
                    for key, item in value.items()
                    if not key.startswith("_")
                }
            )
        elif role == "calculator" and value is not None:
            requested[role] = {
                "type": f"{type(value).__module__}.{type(value).__qualname__}"
            }
        else:
            requested[role] = _settings(value)
    return inputs, requested


class Recorder:
    """Observe one execution context. Never hold a writer while running science."""

    def __init__(self, project: Any, policy: str, *, decision=None, previous=None, name=None):
        self.name = name
        self.decision = decision
        self.previous = previous
        self.project = project
        self.policy = policy
        self._stack: list[str] = []
        self._pending: list[tuple] = []

    def _preflight(self, args: tuple, kwargs: dict) -> dict | None:
        """Check controls and existing dependency evidence before invoking science."""
        from calm.calculators.runtime import operation_calculator_identity

        self.project._store.ensure_writable()
        scope = self.project._store.scope
        potential = kwargs.get("potential")
        calculator = kwargs.get("calculator")
        evidence = None
        if potential is not None:
            evidence = scope.check_potential(potential)
        if calculator is not None:
            try:
                evidence = operation_calculator_identity(calculator=calculator)
            except Exception as exc:
                raise ProjectPersistenceError(
                    f"Cannot verify calculator identity: {exc}"
                ) from exc
            scope.check_evidence(evidence)

        def check(record, payload, edges, cid):
            scope.check_node(record.kind, payload)

        for value in (*args, *kwargs.values()):
            if isinstance(value, ObservableInput):
                self.project._closure(value, publish=check)
        return evidence

    def __call__(self, operation: Callable, args: tuple, kwargs: dict) -> Any:
        evidence = None if self._stack else self._preflight(args, kwargs)
        if self.policy == "explicit" or (
            self._stack and self.policy != "comprehensive"
        ):
            return operation(*args, **kwargs)
        attempt = {
            "attempt_id": uuid4().hex,
            "parent_attempt_id": self._stack[-1] if self._stack else None,
            "operation": operation.__qualname__,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        if self.name is not None and not self._stack:
            attempt["requested_name"] = self.name
        if self.decision is not None and not self._stack:
            attempt["reuse"] = self.decision
        self._stack.append(attempt["attempt_id"])
        try:
            with owning_attempt(attempt["attempt_id"]):
                result = (
                    self.previous
                    if self.previous is not None
                    else operation(*args, **kwargs)
                )
        except ProjectPersistenceError:
            raise
        except Exception as error:
            if self.policy != "completed":
                if evidence is not None:
                    attempt["calculator_evidence"] = evidence
                try:
                    self._finish(attempt, operation, args, kwargs, error=error)
                except ProjectPersistenceError as failure:
                    if error.__cause__ is None:
                        raise error from failure
                    # Preserve the calculator traceback as the primary cause.
                    error.recording_error = failure
                    error.add_note(
                        f"Recording unconfirmed. Check project history before retrying. {failure}"
                    )
            raise
        else:
            report = current(operation.__name__) if len(self._stack) == 1 else None
            if report is not None:
                report.returned = True
            self._finish(attempt, operation, args, kwargs, result=result)
            if report is not None:
                report.published = True
            return result
        finally:
            self._stack.pop()
            if not self._stack:
                self._pending.clear()

    @suspended()
    def _finish(
        self,
        data: dict,
        operation: Callable,
        args: tuple,
        kwargs: dict,
        *,
        result: Any = None,
        error: Exception | None = None,
    ) -> None:
        data["ended_at"] = datetime.now(timezone.utc).isoformat()
        # A scan can recover from failed samples. No nested persistence
        # exception may be mistaken for one of those scientific failures.
        self._pending.append((data, operation, args, kwargs, result, error))
        if len(self._stack) > 1:
            return
        store = self.project._store
        try:
            events = [self._prepare(*call) for call in self._pending]
            with store._writer() as conn, store._publication(conn) as publish:
                for data, _, _ in events:
                    for origin in data["sources"].values():
                        if origin.get("name") is None:
                            continue
                        try:
                            binding = SnapshotStore.resolve_name(conn, origin["name"])
                        except KeyError as exc:
                            raise ProjectPersistenceError(
                                "Recorded input was retired. Reload the input before recording."
                            ) from exc
                        if binding["content_id"] != origin["content_id"]:
                            raise ProjectPersistenceError("Recorded input binding changed.")
                if self.name is not None and events[-1][2] is not None:
                    name = self.name
                    result = events[-1][2]
                    if not getattr(result, "converged", True) or getattr(result, "status", None) in (
                        "partial", "failed", "incomplete"
                    ):
                        attempt = 1
                        while conn.exec_driver_sql(
                            "SELECT 1 FROM names WHERE name=?", (f"{name}-attempt-{attempt}",)
                        ).first():
                            attempt += 1
                        name = f"{name}-attempt-{attempt}"
                    events[-1][0]["saved_name"] = name
                output_ids = [self._publish(publish, *event) for event in events]
                if self.name is not None and output_ids[-1] is not None:
                    store._bind_name(conn, output_ids[-1], events[-1][0]["saved_name"])
        except ProjectPersistenceError:
            raise
        except Exception as exc:
            raise ProjectPersistenceError(
                f"Could not record {data['operation']}: {exc}"
            ) from exc
        for (event, _, output), output_id in zip(events, output_ids, strict=True):
            if output is not None:
                self.project._origins.remember(
                    output, attempt_id=event["attempt_id"], content_id=output_id
                )

    def _prepare(self, data, operation, args, kwargs, result, error):
        inputs, requested = _arguments(operation, args, kwargs, result)
        data.update(
            status="failed" if error is not None else "completed",
            requested=requested,
            software=dict(
                calm=__version__,
                python=platform.python_version(),
                ase=ase.__version__,
                numpy=np.__version__,
            ),
            sources={
                role: origin
                for role, value in inputs.items()
                if (origin := self.project._origins.get(value)) is not None
            },
        )
        if error is not None:
            data["failure"] = {"type": type(error).__qualname__, "message": str(error)}
        if isinstance(result, SurfaceCollection):
            data["settings"] = [_settings(surface.generation) for surface in result]
        evidence = error if error is not None else result
        for key in (
            "settings",
            "calculator_evidence",
            "calculator",
            "effective_seed",
            "converged",
            "termination_reason",
            "n_steps",
            "status",
            "operation_id",
            "diagnostic",
        ):
            if hasattr(evidence, key):
                data["result_status" if key == "status" else key] = _settings(
                    getattr(evidence, key)
                )
        return data, inputs, result

    def _publish(
        self, publish: Callable, data: dict, inputs: dict, result: Any
    ) -> str | None:
        links = []
        origin = data.get("reuse", {}).get("source")
        if origin:
            links.append(("source:reuse", 0, origin))
        for role, value in inputs.items():
            _, cid = self.project._closure(value, publish=publish)
            links.append((f"input:{role}", 0, cid))
            origin = data["sources"].get(role)
            if origin is not None and "selection_id" in origin:
                links.append(
                    (
                        f"source:selection:{role}",
                        origin["selection_position"],
                        origin["selection_id"],
                    )
                )
            if origin is not None and "ordinal" in origin:
                links.append(
                    (f"source:{role}", origin["ordinal"], origin["content_id"])
                )
        output_id = None
        if result is not None:
            from calm.interface.refinement.relaxation import RelaxationResult

            def publish_output(record, payload, edges, cid):
                publish(record, payload, edges, cid)
                if (
                    isinstance(result, RelaxationResult)
                    and record.kind == "relaxation_result"
                ):
                    for role, ordinal, dependency in edges:
                        if role == "terminal_interface":
                            links.append(
                                ("output:terminal_interface", ordinal, dependency)
                            )

            _, output_id = self.project._closure(result, publish=publish_output)
            links.append(("output:result", 0, output_id))
        # Keep a compact, independent check on filtered reads. A lost edge
        # must not turn a real attempt into an apparently empty history.
        data["edge_count"] = len(links)
        record = StoredSnapshot(ATTEMPT, data, dependencies=tuple(links))
        publish(record, *_normalize(record))
        return output_id
