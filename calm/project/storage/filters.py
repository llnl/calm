"""Typed, serializable predicates for project inventories. Never accept SQL from a caller."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from math import isfinite
from typing import Any

from calm.project.storage import characterization, compact
from calm.structure.descriptors import FIELDS

CONTEXT = ("rank", "score", "is_pareto", "pareto_rank")
ENERGIES = ("total_energy_eV", "value_J_per_m2")
_COMPARISONS = ("==", "!=", "<", "<=", ">", ">=", "between")
_MISSING = ("is_missing", "is_present")


@dataclass(frozen=True)
class RelatedName:
    name: str


@dataclass(frozen=True)
class Field:
    sql: str
    dtype: type = str
    unit: str | None = None

    def display(self, value):
        if value is None:
            return None
        if self.dtype is tuple:
            return immutable(json.loads(value))
        return self.dtype(value)

    def parameter(self, name, value, unit):
        if (
            unit is not None
            and unit != self.unit
            and not (name in ("strain", "max_principal_strain", "strain_norm", "strain_a_rms", "strain_b_rms") and unit == "%")
        ):
            raise ValueError(
                f"Incompatible unit {unit!r} for {name}. Expected {self.unit or 'no unit'}."
            )
        if self.dtype is float:
            if type(value) not in (float, int) or not isfinite(value):
                raise ValueError(f"{name} requires a finite number.")
            return float(value) / 100 if unit == "%" else float(value)
        if self.dtype is tuple:
            if name in ("supercell_a", "supercell_b"):
                from calm.interface._candidate_view import exact_map

                return json.dumps(exact_map(value), separators=(",", ":"))
            if (
                not isinstance(value, tuple)
                or len(value) != 3
                or any(type(v) is not int for v in value)
            ):
                raise ValueError(f"{name} requires three integer Miller indices.")
            return json.dumps(value, separators=(",", ":"))
        if type(value) is not self.dtype:
            raise TypeError(f"{name} requires a {self.dtype.__name__} value.")
        if self.dtype is int and not -(2**63) <= value < 2**63:
            raise ValueError(f"{name} must be within SQLite's integer range.")
        return value


def formula(numbers):
    from ase.symbols import Symbols

    return Symbols(json.loads(numbers)).get_chemical_formula(
        mode="metal", empirical=True
    )


def _compact_value(payload, key):
    if key in ("n_admitted", "member_count"):
        return compact._header(compact.SEARCH, payload)[0][key]
    return compact._header(compact.CANDIDATE, payload)[0]["origin"][key]


def _recipe_field(key, dtype, unit=None):
    # A missing block must reach the verifier, not disappear through an inner join.
    block = f"(SELECT data FROM snapshot_blocks WHERE digest=c.recipe AND kind='recipe' AND version={compact.VERSION})"
    return Field(f"calm_recipe(c.recipe,{block},'{key}')", dtype, unit)


def register_functions(conn):
    db = conn.connection.driver_connection
    db.create_function("calm_formula", 1, formula, deterministic=True)
    db.create_function("calm_header", 2, _compact_value, deterministic=True)

    # Share verified scalar projections across predicates in one query only.
    projection = lru_cache(maxsize=32)(compact.recipe_projection)

    def recipe_value(digest, data, key):
        return compact.recipe_value(projection(digest, data), key)

    db.create_function("calm_recipe", 3, recipe_value, deterministic=True)
    characterization.register(db)


def _json(key, dtype=str):
    return Field(f"json_extract(s.payload,'$.{key}')", dtype)


def _face_fields(side):
    role = "surface_" + side
    contact = "top" if side == "a" else "bottom"
    source = f"""FROM snapshot_edges e JOIN snapshots f ON e.dependency_id=f.content_id
        WHERE e.owner_id=s.content_id AND e.role='{role}'"""
    return {
        "miller_" + side: Field(
            f"(SELECT json_extract(f.payload,'$.miller.values') {source})", tuple
        ),
        "termination_" + side: Field(
            f"(SELECT json_extract(f.payload,'$.termination_{contact}') {source})"
        ),
        "formula_"
        + side: Field(f"""(SELECT calm_formula(json_extract(b.payload,'$.structure.atomic_numbers.values'))
            FROM snapshot_edges e JOIN snapshot_edges m ON m.owner_id=e.dependency_id AND m.role='material'
            JOIN snapshots b ON b.content_id=m.dependency_id WHERE e.owner_id=s.content_id AND e.role='{role}')"""),
    }


def fields_for(family: str) -> dict[str, Field]:
    fields = {
        "kind": Field("s.kind"),
        "scientific_id": Field("s.scientific_id"),
        "content_id": Field("s.content_id"),
    }
    if family in FIELDS:
        for key, (dtype, unit, _) in FIELDS[family].items():
            fields[key] = Field(characterization.scalar(family, key), dtype, unit)
    if family == "materials":
        fields.update(
            formula=Field(
                "calm_formula(json_extract(s.payload,'$.structure.atomic_numbers.values'))"
            ),
            state=_json("state"),
        )
    if family == "surfaces":
        fields.update(
            formula=Field("""(SELECT calm_formula(json_extract(b.payload,'$.structure.atomic_numbers.values'))
            FROM snapshot_edges e JOIN snapshots b ON e.dependency_id=b.content_id
            WHERE e.owner_id=s.content_id AND e.role='material')"""),
            layers=_json("layers", int),
            miller=_json("miller.values", tuple),
            termination_top=_json("termination_top"),
            termination_bottom=_json("termination_bottom"),
            termination_shift=_json("termination_shift", int),
        )
    if family in ("searches", "candidates", "structures"):
        fields.update(_face_fields("a"), **_face_fields("b"))
    if family == "candidates":
        fields.update(
            rank=Field("c.rank", int),
            score=Field("c.score", float),
            buildable=Field("c.buildable", bool),
            strain=Field("c.strain", float, "1"),
            max_principal_strain=Field("c.strain", float, "1"),
            n_atoms=_recipe_field("n_atoms_estimate", int),
            n_atoms_estimate=_recipe_field("n_atoms_estimate", int),
            k_a=_recipe_field("k_a", int),
            k_b=_recipe_field("k_b", int),
            supercell_a=_recipe_field("supercell_a", tuple),
            supercell_b=_recipe_field("supercell_b", tuple),
            strain_norm=_recipe_field("strain_norm", float, "1"),
            d_gamma_deg=_recipe_field("d_gamma_deg", float, "deg"),
            occurrence_id=Field("c.occurrence_id"),
            is_pareto=Field("calm_header(s.payload,'is_pareto')", bool),
            pareto_rank=Field("calm_header(s.payload,'pareto_rank')", int),
        )
        for key in ("d_cell", "d_area", "d_size", "d_shape", "rel_da", "rel_db"):
            fields[key] = _recipe_field(key, float, "1")
    if family == "searches":
        fields.update(
            n_retained=Field("calm_header(s.payload,'member_count')", int),
            n_admitted=Field("calm_header(s.payload,'n_admitted')", int),
        )
    if family == "structures":
        fields["stage"] = _json("stage")
    if family == "results":
        from calm.project.storage.comparisons import result_fields

        expressions = result_fields()
        fields.update(
            retention=_json("retained.level"),
            has_forces=Field("json_type(s.payload,'$.retained.forces_eV_per_A')='array'", bool),
            has_stress=Field("json_type(s.payload,'$.retained.stress_eV_per_A3')='array'", bool),
            history_steps=Field("json_array_length(s.payload,'$.retained.history')", int),
            status=_json("status"),
            converged=_json("converged", bool),
            quantity=Field(expressions["quantity"]),
            unit=Field(expressions["unit"]),
            total_energy_eV=Field(expressions["total_energy_eV"], float, "eV"),
            value_J_per_m2=Field(expressions["value_J_per_m2"], float, "J/m²"),
        )
    return fields


def immutable(value):
    if (isinstance(value, tuple) and len(value) >= 3 and isinstance(value[0], str)
            and value[0] in ("supercell_a", "supercell_b")):
        from calm.interface._candidate_view import exact_map

        value = (*value[:2], exact_map(value[2]), *value[3:])
    if isinstance(value, (list, tuple)):
        return tuple(immutable(v) for v in value)
    if value is not None and type(value) not in (str, int, float, bool):
        raise TypeError("Use a scalar or a tuple of query conditions.")
    return value


def _field(fields, key, query, *, predicate=False):
    if key not in fields:
        raise ValueError(
            f"Unsupported {query.family} field {key!r}. Choose from {', '.join(fields)}."
        )
    if key in CONTEXT and query.search is None and query.search_id is None:
        if not query.aggregate or (not predicate and query.aggregate[0] != key):
            raise ValueError(
                f"{key} depends on the search. Use candidates(search=...) or "
                f".aggregate({key!r}, 'min') before filtering or sorting."
            )
    return fields[key]


def _comparison(field, condition, params):
    name, op, *args = condition
    if op in _MISSING and not args:
        return f"{field.sql} IS {'NOT ' if op == 'is_present' else ''}NULL"
    if op not in _COMPARISONS or len(args) not in (1, 2):
        raise ValueError(
            f"Use a comparison with a value, between with two bounds, or {_MISSING} without a value."
        )
    if field.dtype in (bool, tuple) and op not in ("==", "!="):
        raise ValueError(f"{name} supports equality and missing-value tests only.")
    value = args[0]
    unit = args[1] if len(args) == 2 else None
    if op == "between":
        if not isinstance(value, tuple) or len(value) != 2:
            raise ValueError("between requires (lower, upper) inclusive bounds.")
        if value[0] > value[1]:
            raise ValueError("between requires lower <= upper.")
    binds = []
    for item in value if op == "between" else (value,):
        key = f"value{len(params)}"
        params[key] = field.parameter(name, item, unit)
        binds.append(":" + key)
    return f"{field.sql} {op} {' AND '.join(binds)}"


def _compile(term, query, fields, params, *, attempt=False):
    """Return SQL and phase. A Boolean group must describe one population."""
    if not isinstance(term, tuple) or len(term) < 2 or not isinstance(term[0], str):
        raise ValueError(
            "Use (field, operator, value) or a Boolean group of conditions."
        )
    key = term[0]
    if key in ("and", "or", "not"):
        if (key == "not" and len(term) != 2) or (key != "not" and len(term) < 3):
            raise ValueError("not requires one condition, and/or require at least two.")
        children = [
            _compile(t, query, fields, params, attempt=attempt) for t in term[1:]
        ]
        if len({phase for _, phase in children}) != 1:
            raise ValueError(
                "Separate occurrence filters and aggregate filters into chained where() calls."
            )
        sql = f" {key} ".join(child for child, _ in children)
        return ("NOT " if key == "not" else "") + "(" + sql + ")", children[0][1]
    if not attempt and key in ("producer", "consumer"):
        if len(term) != 2:
            raise ValueError(
                "Use (producer or consumer, condition) to filter an operation attempt."
            )
        inner, _ = _compile(
            term[1],
            query,
            {
                "operation": Field("json_extract(op.payload,'$.operation')"),
                "status": Field("json_extract(op.payload,'$.status')"),
                "converged": Field("json_extract(op.payload,'$.converged')", bool),
            },
            params,
            attempt=True,
        )
        role = (
            "e.role LIKE 'output:%'"
            if key == "producer"
            else "(e.role LIKE 'input:%' OR e.role LIKE 'source:%')"
        )
        return (
            f"""EXISTS (SELECT 1 FROM snapshot_edges e JOIN snapshots op ON op.content_id=e.owner_id
            WHERE e.dependency_id=s.content_id AND {role} AND op.kind='operation_attempt' AND {inner})""",
            False,
        )
    if not attempt and key in ("upstream_of", "downstream_of"):
        if len(term) != 3 or term[1] != "==" or not isinstance(term[2], str):
            raise ValueError(f"Use {key} == a saved name.")
        param = f"related{len(params)}"
        params[param] = RelatedName(term[2])
        binding = ":" + param
        source = _related(binding, key == "upstream_of")
        return f"s.content_id IN ({source})", False
    if not attempt and key == "name":
        if term[1] in _MISSING and len(term) == 2:
            return (
                "NOT " if term[1] == "is_missing" else ""
            ) + "EXISTS (SELECT 1 FROM names n WHERE n.content_id=s.content_id)", False
        if term[1] == "!=":
            test = _comparison(Field("n.name"), ("name", "==", *term[2:]), params)
            return (
                f"NOT EXISTS (SELECT 1 FROM names n WHERE n.content_id=s.content_id AND {test})",
                False,
            )
        test = _comparison(Field("n.name"), term, params)
        return (
            f"EXISTS (SELECT 1 FROM names n WHERE n.content_id=s.content_id AND {test})",
            False,
        )
    field = _field(fields, key, query, predicate=True)
    aggregate = bool(query.aggregate and key == query.aggregate[0])
    if aggregate:
        field = Field(f"{query.aggregate[1]}({field.sql})", field.dtype, field.unit)
    return _comparison(field, term, params), aggregate


def compile_filters(query, params: dict[str, Any]):
    fields = fields_for(query.family)
    if query.aggregate is not None:
        if (
            query.family != "candidates"
            or (query.exact and not query.identity)
            or query.search is not None
            or query.search_id is not None
            or len(query.aggregate) != 2
            or query.aggregate[0] not in CONTEXT
            or query.aggregate[1] not in ("min", "max")
        ):
            raise ValueError(
                "Use min or max of rank, score, is_pareto or pareto_rank on candidate identities across searches."
            )
    for key, descending in query.ordering:
        _field(fields, key, query)
        if type(descending) is not bool:
            raise TypeError("descending must be a boolean.")
    energies = {key for key, _ in query.ordering if key in ENERGIES}
    if len(energies) > 1:
        raise ValueError(
            "Cannot order raw and normalized energies together. Choose one energy dimension."
        )
    if query.across_groups and not energies:
        raise ValueError("across_groups applies to an energy field.")
    for key in query.groups:
        _field(fields, key, query)
    if type(query.across_groups) is not bool:
        raise TypeError("across_groups must be a boolean.")
    if query.maximum is not None and (
        type(query.maximum) is not int or not 1 <= query.maximum < 2**63
    ):
        raise ValueError(
            "limit requires a positive integer within SQLite's integer range."
        )
    where, having = [], []
    for term in query.predicates:
        clause, aggregate = _compile(term, query, fields, params)
        (having if aggregate else where).append(clause)
    if query.exact and having:
        raise ValueError(
            "Choose a search to filter individual contributors on a contextual field."
        )
    return fields, where, having


def occurrence_terms(query):
    """An expanded identity inherits row criteria, never tests on the parent aggregate."""
    fields = fields_for(query.family)
    return tuple(
        term for term in query.predicates if not _compile(term, query, fields, {})[1]
    )


def _related(binding: str, upstream: bool) -> str:
    """Traverse dependencies, relaxation endpoints and recorded input/output links.

    A search found through one member is contextual. Do not walk from it
    into siblings. Match the stopping rules of history.scientific_graph.
    """
    source, target = (
        ("owner_id", "dependency_id") if upstream else ("dependency_id", "owner_id")
    )
    stop = (
        "(e.role LIKE 'source:%')"
        if upstream
        else f"(e.role='candidate_collection' AND node.cid!={binding})"
    )
    first, last = ("o", "i") if upstream else ("i", "o")
    via_source = "(i.role LIKE 'source:%')" if upstream else "0"
    search_context = (
        f"""UNION
        SELECT m.dependency_id,0 FROM snapshot_edges h JOIN snapshot_edges m ON m.owner_id=h.dependency_id
        WHERE h.owner_id={binding} AND h.role='candidate_collection' AND m.role='candidate'"""
        if not upstream
        else """UNION
        SELECT h.owner_id,1 FROM nodes node
        JOIN snapshot_edges m ON m.dependency_id=node.cid AND m.role='candidate'
        JOIN snapshot_edges h ON h.dependency_id=m.owner_id AND h.role='candidate_collection'
        WHERE NOT node.stop"""
    )
    return f"""WITH RECURSIVE nodes(cid,stop) AS (
        SELECT {binding},0 {search_context if not upstream else ""} UNION
        SELECT e.{target},{stop} FROM nodes node
        JOIN snapshot_edges e ON e.{source}=node.cid
        JOIN snapshots owner ON owner.content_id=e.owner_id
        WHERE NOT node.stop AND owner.kind!='operation_attempt'
        UNION SELECT {last}.dependency_id,0 FROM nodes node
        JOIN snapshot_edges {first} ON {first}.dependency_id=node.cid
        JOIN snapshot_edges {last} ON i.owner_id=o.owner_id
        WHERE NOT node.stop AND o.role='terminal_interface' AND i.role='input_interface'
        UNION SELECT {last}.dependency_id,{via_source} FROM nodes node
        JOIN snapshot_edges {first} ON {first}.dependency_id=node.cid
        JOIN snapshot_edges {last} ON i.owner_id=o.owner_id
        WHERE NOT node.stop AND o.role LIKE 'output:%'
          AND (i.role LIKE 'input:%' OR i.role LIKE 'source:%')
        {search_context if upstream else ""}
    ) SELECT cid FROM nodes WHERE cid!={binding}"""
