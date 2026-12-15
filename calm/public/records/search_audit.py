"""Read-only public view of interface-search enumeration accounting."""

from __future__ import annotations

import csv
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from calm.interface.matching.audit import CoupledMatchEnumerationAudit, normalize_enumeration_audit


def _cumulative_rows(rows: list[dict[str, int]]) -> list[dict[str, int]]:
    if not rows:
        return []
    keys = [key for key in rows[0] if key != "k"]
    running = {key: 0 for key in keys}
    output: list[dict[str, int]] = []
    for row in rows:
        for key in keys:
            running[key] += int(row[key])
        output.append({"k": int(row["k"]), **running})
    return output


@dataclass(frozen=True)
class InterfaceSearchEnumerationAudit:
    """Immutable public accounting for one completed interface search.

    The persisted payload stores noncumulative rows. Cumulative rows are derived
    on request so the original per-index accounting remains available.
    """

    _payload_json: str

    @classmethod
    def from_value(cls, value: Any) -> "InterfaceSearchEnumerationAudit":
        if isinstance(value, cls):
            payload = value.to_dict(cumulative=False)
        else:
            if not isinstance(value, (Mapping, CoupledMatchEnumerationAudit)):
                raise TypeError(
                    "enumeration audit must be an InterfaceSearchEnumerationAudit, "
                    "CoupledMatchEnumerationAudit, or mapping."
                )
            payload = normalize_enumeration_audit(value)
        return cls(
            json.dumps(
                payload,
                sort_keys=True,
                separators=(",", ":"),
            )
        )

    def _payload(self) -> dict[str, Any]:
        return json.loads(self._payload_json)

    @property
    def schema(self) -> str:
        return str(self._payload()["schema"])

    @property
    def implementation(self) -> str:
        return str(self._payload()["implementation"])

    @property
    def k_max(self) -> int:
        return int(self._payload()["k_max"])

    @property
    def totals(self) -> dict[str, dict[str, int]]:
        payload = self._payload()["totals"]
        return {
            section: {key: int(value) for key, value in counts.items()}
            for section, counts in payload.items()
        }

    @property
    def surface_symmetry_a(self) -> dict[str, Any] | None:
        value = self._payload().get("surface_symmetry_A")
        return None if value is None else dict(value)

    @property
    def surface_symmetry_b(self) -> dict[str, Any] | None:
        value = self._payload().get("surface_symmetry_B")
        return None if value is None else dict(value)

    @property
    def search_space(self) -> dict[str, int] | None:
        """Return global HNF-pair populations, or ``None`` for v1 audits."""

        value = self._payload().get("search_space")
        if value is None:
            return None
        return {key: int(count) for key, count in value.items()}

    @property
    def identity_reduction(self) -> dict[str, int] | None:
        """Return exact coupled-identity populations, or ``None`` for v1."""

        value = self._payload().get("identity_reduction")
        if value is None:
            return None
        return {key: int(count) for key, count in value.items()}

    def _rows(self, section: str, *, cumulative: bool) -> list[dict[str, int]]:
        rows = [
            {key: int(value) for key, value in row.items()}
            for row in self._payload()[section]
        ]
        return _cumulative_rows(rows) if cumulative else rows

    def surface_a_rows(self, *, cumulative: bool = False) -> list[dict[str, int]]:
        """Return per-index enumeration accounting for surface A."""

        return self._rows("surface_A", cumulative=cumulative)

    def surface_b_rows(self, *, cumulative: bool = False) -> list[dict[str, int]]:
        """Return per-index enumeration accounting for surface B."""

        return self._rows("surface_B", cumulative=cumulative)

    def pair_rows(self, *, cumulative: bool = False) -> list[dict[str, int]]:
        """Return per-index coupled-pair and correspondence accounting."""

        return self._rows("pairs", cumulative=cumulative)

    def to_dict(self, *, cumulative: bool = False) -> dict[str, Any]:
        """Return a detached JSON-serializable representation."""

        payload = self._payload()
        if cumulative:
            payload["surface_A"] = self.surface_a_rows(cumulative=True)
            payload["surface_B"] = self.surface_b_rows(cumulative=True)
            payload["pairs"] = self.pair_rows(cumulative=True)
        return payload

    def to_dataframe(self, section: str, *, cumulative: bool = False):
        """Return one audit section as a pandas DataFrame."""

        try:
            import pandas as pd
        except ImportError as exc:
            raise ImportError(
                "to_dataframe() requires pandas. Use the row methods when "
                "pandas is unavailable."
            ) from exc

        normalized = str(section).strip().lower()
        readers = {
            "surface_a": self.surface_a_rows,
            "surface_b": self.surface_b_rows,
            "pairs": self.pair_rows,
        }
        try:
            rows = readers[normalized](cumulative=cumulative)
        except KeyError as exc:
            raise ValueError(
                "section must be one of 'surface_a', 'surface_b', or 'pairs'."
            ) from exc
        return pd.DataFrame.from_records(rows)

    def write_tables(
        self,
        directory: str | Path,
        *,
        cumulative: bool = False,
    ) -> tuple[Path, ...]:
        """Write the audit JSON and three CSV tables to ``directory``."""

        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        written: list[Path] = []

        json_path = root / "enumeration_audit.json"
        json_path.write_text(
            json.dumps(self.to_dict(cumulative=cumulative), indent=2) + "\n",
            encoding="utf-8",
        )
        written.append(json_path)

        sections = (
            ("surface_a", self.surface_a_rows(cumulative=cumulative)),
            ("surface_b", self.surface_b_rows(cumulative=cumulative)),
            ("pairs", self.pair_rows(cumulative=cumulative)),
        )
        for name, rows in sections:
            path = root / f"{name}.csv"
            with path.open("w", newline="", encoding="utf-8") as stream:
                if rows:
                    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
            written.append(path)

        return tuple(written)
