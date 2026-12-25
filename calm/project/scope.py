"""Permanent scientific scope of a local project. Never construct a calculator here."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any

from calm.calculators.potential import Potential
from calm.calculators.spec import CalculatorSpec
from calm.exceptions import ProjectPersistenceError
from calm.serialization.json import canonical_json


def _effective(spec: CalculatorSpec) -> dict:
    """Match ASE's materialized defaults to equivalent provider declarations."""
    values = spec.to_dict()
    if spec.family != "ase":
        return values
    # ASEProvider does not pass the device to the built-in calculators.
    values["device"] = None
    if spec.model == "EMT":
        from ase.calculators.emt import EMT

        defaults = EMT.default_parameters
    elif spec.model == "LJ":
        from ase.calculators.lj import LennardJones

        defaults = LennardJones.default_parameters
    elif spec.model == "Morse":
        from ase.calculators.morse import MorsePotential

        defaults = MorsePotential.default_parameters
    else:
        raise ProjectPersistenceError(f"Unsupported ASE potential {spec.model!r}.")
    options = {**defaults, **values["options"]}
    if spec.model == "LJ":
        if options["rc"] is None:
            options["rc"] = 3 * options["sigma"]
        if options["ro"] is None:
            options["ro"] = 0.66 * options["rc"]
    values["options"] = options
    return values


@dataclass(frozen=True)
class ProjectScope:
    """Canonical declaration, resolved controls and local resource checksums."""

    declaration: str

    @classmethod
    def create(cls, potential: Potential | CalculatorSpec | None) -> ProjectScope:
        if potential is None:
            return cls(canonical_json({"potential": None}))
        if not isinstance(potential, (Potential, CalculatorSpec)):
            raise TypeError("potential must be a CALM Potential or None.")
        from calm.calculators.identity import resource_digests

        spec = (
            potential
            if isinstance(potential, CalculatorSpec)
            else CalculatorSpec.from_dict(potential.to_spec())
        )
        try:
            resources = resource_digests(spec)
        except OSError as exc:
            raise ProjectPersistenceError(
                f"Cannot verify potential resources: {exc}"
            ) from exc
        if spec.family not in {"ase", "lammps"} and spec.model not in resources:
            if Path(spec.model).is_absolute() or spec.model.startswith(
                ("./", "../", "~/")
            ):
                raise ProjectPersistenceError(
                    f"Missing local potential file: {spec.model}"
                )
        return cls(
            canonical_json(
                dict(
                    potential=spec.to_dict(),
                    effective=_effective(spec),
                    resources=resources,
                )
            )
        )

    @property
    def digest(self) -> str:
        return sha256(self.declaration.encode()).hexdigest()

    @property
    def potential(self) -> Potential | None:
        spec = json.loads(self.declaration)["potential"]
        if spec is None:
            return None
        self._require_potential()
        return Potential(
            spec["family"],
            spec["model"],
            device=spec["device"],
            options=spec["options"],
        )

    @classmethod
    def restore(cls, declaration: str, digest: str) -> ProjectScope:
        scope = cls(declaration)
        if scope.digest != digest:
            raise ValueError("Project scope fingerprint mismatch.")
        data = json.loads(declaration)
        if data != {"potential": None}:
            spec = CalculatorSpec.from_dict(data["potential"])
            if (
                set(data) != {"potential", "effective", "resources"}
                or not isinstance(data["resources"], dict)
                or canonical_json(_effective(spec)) != canonical_json(data["effective"])
            ):
                raise ValueError("Invalid project potential declaration.")
        return scope

    def _require_potential(self) -> dict:
        data = json.loads(self.declaration)
        if data["potential"] is None:
            raise ProjectPersistenceError(
                "This project is permanently geometry-only. Create a separate project with a potential."
            )
        spec = data["potential"]
        if spec["family"] == "ase":
            from calm.calculators.registry import _validate_ase_spec

            try:
                _validate_ase_spec(spec)
            except ValueError as exc:
                raise ProjectPersistenceError(
                    f"Unverifiable historical ASE settings. Inspect the saved result only. {exc}"
                ) from exc
        return data

    def check_potential(self, potential: Potential | CalculatorSpec) -> dict:
        from calm.calculators.identity import resolved_spec_identity_evidence

        expected = self._require_potential()
        spec = (
            potential
            if isinstance(potential, CalculatorSpec)
            else CalculatorSpec.from_dict(potential.to_spec())
        )
        try:
            evidence = resolved_spec_identity_evidence(spec)
        except OSError as exc:
            raise ProjectPersistenceError(
                f"Cannot verify potential resources: {exc}"
            ) from exc
        if canonical_json(expected["effective"]) != canonical_json(
            _effective(spec)
        ) or expected["resources"] != evidence.get("resource_sha256", {}):
            raise ProjectPersistenceError(
                "The potential or its resources differ from the project's fixed potential."
            )
        return evidence

    def check_evidence(self, evidence: Mapping | None) -> None:
        from calm.keys.uid import calculator_uid

        expected = self._require_potential()
        if (
            not evidence
            or evidence.get("status") != "identified"
            or not evidence.get("spec")
        ):
            raise ProjectPersistenceError(
                "Cannot verify calculator identity against the project potential."
            )
        spec = CalculatorSpec.from_dict(evidence["spec"])
        if (
            evidence.get("calculator_uid") != calculator_uid(spec.to_dict())
            or canonical_json(_effective(spec)) != canonical_json(expected["effective"])
            or evidence.get("resource_sha256", {}) != expected["resources"]
        ):
            raise ProjectPersistenceError(
                "Calculator evidence conflicts with the project's fixed potential."
            )

    def check_uid(self, evidence: Mapping) -> None:
        """Typed manual references retain a calculator UID."""
        from calm.keys.uid import calculator_uid

        expected = self._require_potential()
        spec = expected["potential"]
        compatible = {calculator_uid(spec), calculator_uid(expected["effective"])}
        if spec["family"] == "ase":
            for device in ("cpu", None):
                for options in (spec["options"], expected["effective"]["options"], {}):
                    candidate = dict(spec, device=device, options=options)
                    if (
                        _effective(CalculatorSpec.from_dict(candidate))
                        == expected["effective"]
                    ):
                        compatible.add(calculator_uid(candidate))
        if (
            evidence.get("calculator_uid") not in compatible
            or evidence.get("resource_sha256", {}) != expected["resources"]
        ):
            raise ProjectPersistenceError(
                "Calculator UID conflicts with the project's fixed potential."
            )

    def check_node(self, kind: str, body: dict[str, Any]) -> None:
        """Validate each normalized node, including unnamed and nested dependencies."""
        if kind == "material" and body.get("optimization") is not None:
            self.check_evidence(body["optimization"]["calculator"])
        elif kind == "interface":
            evidence = body["atoms_info"].get("calm:relaxation_calculator_uid")
            if evidence is not None or body["stage"] == "relaxed":
                self.check_evidence({**(evidence or {}), "status": "identified"})
        elif kind in {
            "bulk_optimization_result",
            "strain_partition_scan",
            "registry_search_result",
        }:
            self.check_evidence(body["calculator"])
        elif (
            kind == "reference_energy_set"
            and body["origin"] == "manual_reference_settings"
        ):
            self.check_uid(body["calculator_evidence"])
        elif kind in {
            "energy_result",
            "strain_scan_raw_energy",
            "reference_energy_set",
        }:
            from .storage._wire import _identity_decode

            self.check_evidence(_identity_decode(body["calculator_evidence"]))
        elif kind == "relaxation_result":
            self.check_evidence(body["calculator_evidence"])
