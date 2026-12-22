#!/usr/bin/env python3
"""Generate CALM's compact, user-facing public API reference."""

from __future__ import annotations

from collections import defaultdict
import inspect
from io import StringIO
from itertools import accumulate
import importlib
import json
from pathlib import Path
import re
import tokenize
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "engineering" / "architecture" / "current-public-contract.json"
OUTPUT_ROOT = Path("reference/api")


PROJECT_GROUPS = (
    "project",
    "queries_and_provenance",
)

PROJECT_GROUP_TITLES = {
    "project": "Snapshot persistence and lineage",
    "queries_and_provenance": "Project discovery",
}

PROJECT_GROUP_GUIDES = {
    "project": (("Projects", "../../use/projects.md"),),
    "queries_and_provenance": (("Projects", "../../use/projects.md"),),
}

EXCEPTION_GUIDES = {
    "WorkflowError": (("Public API overview", "../public-api.md"),),
    "IncompatibleReferenceError": (("Energy and reference conventions", "../../understand/energetics.md"),),
    "UnsupportedOperationError": (("Build and refine interfaces", "../../use/build-refine.md"),),
    "AmbiguousSelectionError": (("Geometry troubleshooting", "../troubleshooting-geometry.md"),),
    "IncompleteSearchError": (("Search outcomes", "../../use/searches.md#diagnose-an-empty-or-incomplete-search"),),
    "ProviderUnavailableError": (("Calculation troubleshooting", "../troubleshooting-calculations.md"),),
    "CalculationError": (("Calculation troubleshooting", "../troubleshooting-calculations.md"),),
    "CalmPublicAPIError": (("Public API overview", "../public-api.md"),),
    "CalmDependencyError": (
        ("Calculator support", "../calculator-support.md"),
        ("Calculation troubleshooting", "../troubleshooting-calculations.md"),
    ),
    "CalmNoCandidatesError": (
        ("Searches and candidates", "../../use/searches.md"),
        ("Geometry troubleshooting", "../troubleshooting-geometry.md"),
    ),
    "ProjectPersistenceError": (
        ("Projects", "../../use/projects.md"),
        ("Geometry troubleshooting", "../troubleshooting-geometry.md"),
    ),
    "UnsupportedReferenceWorkflowError": (
        ("Relax and evaluate", "../../use/relax-evaluate.md"),
        ("Energy and reference conventions", "../../understand/energetics.md"),
    ),
}

UTILITY_GUIDES = {
    "set_verbosity": (("Follow a calculation", "../../use/searches.md#follow-a-calculation"),),
    "verbosity": (("Follow a calculation", "../../use/searches.md#follow-a-calculation"),),
    "tutorial_structure": (("Build your first interface", "../../learn/first-interface.md"),),
    "load_structure": (("Materials", "../../use/materials.md"),),
    "write_structure": (("Materials", "../../use/materials.md"),),
    "write_json": (("Projects", "../../use/projects.md"),),
    "read_export_metadata": (("Export files", "../../use/projects.md#export-files"),),
    "verify_export": (("Export files", "../../use/projects.md#export-files"),),
    "export": (("Export files", "../../use/projects.md#export-files"),),
    "verify_manifest": (("Check reproducibility", "../../use/projects.md#check-reproducibility"),),
}

PROJECT_PURPOSE_OVERRIDES = {
    "save": "Bind an immutable name to a scientific snapshot or a query definition.",
    "load": "Reopen a query or selection by name, or load a scientific snapshot by name or exact entry.",
    "names": "List saved names in sorted order.",
    "lineage": "Trace scientific dependencies and downstream consumers.",
    "history": "Inspect recorded attempts, settings and outcomes.",
    "close": "Close project storage.",
}

_FORBIDDEN_VISIBLE_TERMS = (
    "current-schema",
    "durable query view",
    "public Material facade",
    "project projection",
    "persisted payload",
    "serializer",
    "authority",
    "internal workspace state",
    "project-bound dataset record",
    "project-bound campaign record",
    "campaign-run record",
    "saved interface and energy records",
)


def _contract() -> dict[str, Any]:
    payload = json.loads(CONTRACT.read_text(encoding="utf-8"))
    if payload["schema_version"] != "calm.public_api_contract.v4":
        raise ValueError("Unsupported public API contract schema")
    return payload


def _load_symbol(qualified_name: str) -> Any:
    module_name, separator, symbol_name = qualified_name.rpartition(".")
    if not separator:
        raise ValueError(f"Invalid qualified name {qualified_name!r}")
    return getattr(importlib.import_module(module_name), symbol_name)


def _clean_public_text(text: str) -> str:
    replacements = (
        ("identity, authority, and ", "identity and "),
        ("Authoritative materialized surface records", "Generated surfaces"),
        ("Materialized surface records", "Generated surfaces"),
        ("Durable search records", "Saved searches"),
        ("Saved search records", "Saved searches"),
        ("relaxed-interface records", "relaxed interfaces"),
        ("whose records retain", "that retains"),
        ("authoritative persisted ", "saved "),
        ("persisted authoritative ", "saved "),
        ("authoritative ", ""),
        ("Persist ", "Save "),
        ("persist ", "save "),
        ("durable ", "saved "),
        ("Durable ", "Saved "),
        ("Complete public ", "Complete "),
        ("Complete typed ", "Complete "),
        (", and authority", ""),
        (" and authority", ""),
        ("Authoritative ", ""),
        ("persisted ", "saved "),
        ("Persisted ", "Saved "),
        ("durable project-bound search view", "saved search"),
        ("durable project view", "saved search"),
        ("durable query view", "saved search"),
        ("directory-backed ", ""),
        ("current-schema", "current-format"),
        ("project projection", "saved project material"),
        ("public Material facade", "material"),
        ("durable view", "saved search"),
        ("Durable view", "Saved search"),
        ("projection", "view"),
        ("Projection", "View"),
        ("identity-bearing", "scientifically defining"),
        ("first-class ", ""),
        ("canonical surface helper", "supported surface workflow"),
        ("canonical settings", "settings"),
        ("canonical operational grid", "default grid"),
        ("canonical operational result limit", "default result limit"),
        ("current operational result limit", "default result limit"),
        ("operational value", "default value"),
        ("Accepted canonical values", "Accepted values"),
        ("Ordered canonical subsequence", "Ordered subsequence"),
        ("canonical potential-energy-density objective", "default potential-energy-density objective"),
        ("records the deliberately narrower identity equivalence", "uses only the identity operation"),
        ("target-specific seed from the run and interface identities", "target-specific seed from the selected run and interface"),
        ("joined-record path", "joined-result path"),
        ("stable public contract", "current public API"),
        ("learning contract", "learning configuration"),
        ("scientific identity", "scientific inputs"),
        ("identity-construction", "implementation"),
        ("Artifact identity", "Artifact identifier"),
        ("Campaign identity", "Campaign identifier"),
        ("Campaign-run identity", "Campaign run identifier"),
        ("Candidate identity and Pareto-policy provenance", "Candidate identifiers and Pareto status"),
        ("Dataset identity", "Dataset identifiers"),
        ("Edge identity", "Edge identifier"),
        ("Concise identity and size summary", "Concise identifier and size summary"),
        ("Interface identity", "Interface identifiers"),
        ("Reference identity", "Reference identifiers"),
        ("Run identity", "Run identifiers"),
        ("Search identity", "Search identifiers"),
    )
    result = text.strip()
    for old, new in replacements:
        result = result.replace(old, new)
    result = re.sub(r"\s+", " ", result).strip()
    if result and result[0].islower():
        result = result[0].upper() + result[1:]
    return result


def _project_purpose(row: dict[str, Any]) -> str:
    return PROJECT_PURPOSE_OVERRIDES.get(row["name"], _clean_public_text(row["purpose"]))


def _format_annotation(annotation: Any) -> str:
    if annotation is inspect.Signature.empty:
        return ""
    if isinstance(annotation, str):
        text = annotation
    else:
        text = inspect.formatannotation(annotation)
        if "Literal" in text:
            # inspect can strip qualifiers inside runtime typing reprs, even
            # inside an enclosing Union. Protect values from the raw repr.
            raw = repr(annotation)
            if _literal_string_spans(raw):
                text = raw
    # A quoted forward reference is a type name; a quoted Literal value is
    # data, and must not have its quotes or even its spelling normalized.
    pieces = []
    offset = 0
    for start, stop in _literal_string_spans(text):
        pieces.extend((_simplify_annotation_names(text[offset:start]), text[start:stop]))
        offset = stop
    pieces.append(_simplify_annotation_names(text[offset:]))
    text = "".join(pieces)
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"'}:
        text = text[1:-1]
    return text


def _simplify_annotation_names(text: str) -> str:
    text = text.replace("typing.", "")
    text = text.replace("_CampaignCaseVariant", "Any")
    text = re.sub(r"\bSnapshotProject\b", "Project", text)
    text = re.sub(r"\bReferenceEnergyCapability\b", "ReferenceCapability", text)
    text = re.sub(r"'([A-Za-z_][A-Za-z0-9_]*)'", r"\1", text)
    return re.sub(r"calm(?:\.[A-Za-z_][A-Za-z0-9_]*)+\.([A-Za-z_][A-Za-z0-9_]*)", r"\1", text)


def _literal_string_spans(text: str) -> tuple[tuple[int, int], ...]:
    """Find strings inside Literal subscriptions without evaluating types."""
    if "Literal" not in text:
        return ()
    try:
        tokens = [
            token for token in tokenize.generate_tokens(StringIO(text).readline)
            if token.type not in (tokenize.NL, tokenize.NEWLINE, tokenize.ENDMARKER)
        ]
    except (IndentationError, tokenize.TokenError):
        return ()
    if (
        len(tokens) == 1 and tokens[0].type == tokenize.STRING
        and text[0] == text[-1] and text[0] in {"'", '"'}
    ):
        # A forward annotation may explicitly quote the entire type expression.
        return tuple((a + 1, b + 1) for a, b in _literal_string_spans(text[1:-1]))

    offsets = tuple(accumulate(map(len, StringIO(text)), initial=0))
    inside_literal: list[bool] = []
    spans = []
    previous = None
    for token in tokens:
        if token.type == tokenize.OP:
            if token.string in {"[", "(", "{"}:
                starts_literal = (
                    token.string == "[" and previous is not None
                    and previous.type == tokenize.NAME and previous.string == "Literal"
                )
                enclosing_literal = bool(inside_literal) and inside_literal[-1]
                inside_literal.append(starts_literal or enclosing_literal)
            elif token.string in {"]", ")", "}"} and inside_literal:
                inside_literal.pop()
        elif token.type == tokenize.STRING and inside_literal and inside_literal[-1]:
            (start_line, start_column), (stop_line, stop_column) = token.start, token.end
            spans.append((
                offsets[start_line - 1] + start_column,
                offsets[stop_line - 1] + stop_column,
            ))
        previous = token
    return tuple(spans)


def _format_parameter(parameter: inspect.Parameter) -> str:
    prefix = ""
    if parameter.kind is inspect.Parameter.VAR_POSITIONAL:
        prefix = "*"
    elif parameter.kind is inspect.Parameter.VAR_KEYWORD:
        prefix = "**"
    text = prefix + parameter.name
    annotation = _format_annotation(parameter.annotation)
    if annotation:
        text += f": {annotation}"
    if parameter.default is not inspect.Parameter.empty:
        default = repr(parameter.default)
        if default == "<factory>":
            default = "<factory>"
        text += f" = {default}"
    return text


def _signature_parts(obj: Any, *, drop_first: bool = False) -> tuple[list[str], str]:
    signature = inspect.signature(obj)
    parameters = list(signature.parameters.values())
    if drop_first and parameters and parameters[0].name in {"self", "cls"}:
        parameters = parameters[1:]

    parts: list[str] = []
    saw_var_positional = False
    positional_only_count = sum(
        parameter.kind is inspect.Parameter.POSITIONAL_ONLY for parameter in parameters
    )
    for index, parameter in enumerate(parameters):
        if (
            parameter.kind is inspect.Parameter.KEYWORD_ONLY
            and not saw_var_positional
            and "*" not in parts
        ):
            parts.append("*")
        parts.append(_format_parameter(parameter))
        if parameter.kind is inspect.Parameter.VAR_POSITIONAL:
            saw_var_positional = True
        if positional_only_count and index + 1 == positional_only_count:
            parts.append("/")
    returns = _format_annotation(signature.return_annotation)
    return parts, returns


def _signature_text(display_name: str, obj: Any, *, drop_first: bool = False) -> str:
    try:
        parts, returns = _signature_parts(obj, drop_first=drop_first)
    except (TypeError, ValueError):
        return display_name
    one_line = f"{display_name}({', '.join(parts)})"
    if returns:
        one_line += f" -> {returns}"
    if len(one_line) <= 96 and all(len(part) <= 72 for part in parts):
        return one_line
    lines = [f"{display_name}("]
    lines.extend(f"    {part}," for part in parts)
    closing = ")"
    if returns:
        closing += f" -> {returns}"
    lines.append(closing)
    return "\n".join(lines)


def _signature_block(display_name: str, obj: Any, *, drop_first: bool = False) -> str:
    return "```text\n" + _signature_text(display_name, obj, drop_first=drop_first) + "\n```"


def _google_section(docstring: str, section: str) -> list[tuple[str, str]]:
    lines = inspect.cleandoc(docstring or "").splitlines()
    marker = f"{section}:"
    try:
        start = lines.index(marker) + 1
    except ValueError:
        return []

    entries: list[tuple[str, list[str]]] = []
    current: list[str] | None = None
    current_name = ""
    for line in lines[start:]:
        if line and not line.startswith(" ") and line.endswith(":"):
            break
        match = re.match(r"^    ([^\s][^:]*):\s*(.*)$", line)
        if match:
            if current is not None:
                entries.append((current_name, current))
            current_name = match.group(1).strip()
            current = [match.group(2).strip()]
            continue
        if current is not None and line.startswith("        "):
            current.append(line.strip())
    if current is not None:
        entries.append((current_name, current))
    return [(name, _clean_public_text(" ".join(parts))) for name, parts in entries]


def _returns_summary(obj: Any) -> str | None:
    entries = _google_section(inspect.getdoc(obj) or "", "Returns")
    if not entries:
        return None
    name, description = entries[0]
    label = name.strip("()")
    return f"`{label}` — {description}" if label else description


def _raises_summary(obj: Any) -> str | None:
    entries = _google_section(inspect.getdoc(obj) or "", "Raises")
    if not entries:
        return None
    names = ", ".join(f"`{name}`" for name, _ in entries)
    return names


def _member_kind(cls: type[Any], name: str) -> str:
    try:
        raw = inspect.getattr_static(cls, name)
    except AttributeError:
        return "attribute"
    if isinstance(raw, property):
        return "attribute"
    value = getattr(cls, name, None)
    return "operation" if callable(value) else "attribute"


def _member_signature(cls: type[Any], name: str) -> str:
    value = getattr(cls, name)
    text = " ".join(_signature_text(name, value, drop_first=True).split())
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r",\s*\)", ")", text)
    return text


def _escape_markdown_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _guide_links(guides: tuple[tuple[str, str], ...]) -> str:
    return "; ".join(f"[{label}]({path})" for label, path in guides)


def _render_related_guides(
    guides: tuple[tuple[str, str], ...],
    *,
    label: str = "Related workflow",
) -> list[str]:
    return [f"**{label}:** {_guide_links(guides)}", ""]


def _attribute_descriptions(obj: Any) -> dict[str, str]:
    descriptions: dict[str, str] = {}
    for raw_name, description in _google_section(inspect.getdoc(obj) or "", "Attributes"):
        name = raw_name.split(" ", 1)[0].strip()
        descriptions[name] = description
    return descriptions


def _render_setting_fields(obj: Any) -> list[str]:
    signature = inspect.signature(obj)
    descriptions = _attribute_descriptions(obj)
    parameters = [
        parameter
        for parameter in signature.parameters.values()
        if parameter.name not in {"self", "cls"}
        and parameter.kind
        not in {inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD}
    ]
    if not parameters:
        return []

    missing = [parameter.name for parameter in parameters if parameter.name not in descriptions]
    if missing:
        raise ValueError(
            f"{getattr(obj, '__name__', obj)!s} is missing public field descriptions: {missing}"
        )

    lines = [
        "**Fields**",
        "",
        "| Field | Meaning |",
        "| --- | --- |",
    ]
    for parameter in parameters:
        lines.append(
            f"| `{parameter.name}` | "
            f"{_escape_markdown_cell(descriptions[parameter.name])} |"
        )
    lines.append("")
    return lines


def _render_operation_details(obj: Any) -> list[str]:
    lines: list[str] = []
    returns = _returns_summary(obj)
    raises = _raises_summary(obj)
    if returns:
        lines.extend((f"**Returns:** {returns}", ""))
    if raises:
        lines.extend((f"**May raise:** {raises}", ""))
    return lines


def render_project(payload: dict[str, Any]) -> str:
    project_row = next(row for row in payload["exports"] if row["name"] == "Project")
    project_cls = _load_symbol(project_row["implementation"])

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in payload["project_methods"]:
        grouped[row["group"]].append(row)

    lines = [
        "# Snapshot project operations",
        "",
        "## `open_project` { #open-project }",
        "",
        "Import: `calm.open_project`. Create a local study or reopen its saved calculations.",
        "",
        _signature_block("calm.open_project", _load_symbol("calm.open_project")),
        "",
        "`calm.open_project(path)` returns a `calm.Project` for optional snapshot persistence.",
        "A new project is permanently geometry-only unless created with",
        "`calm.open_project(path, potential=potential)`. Reopening by path preserves",
        "the original `project.potential`. Save changed content under a new name.",
        "Use `calm.open_project(path, read_only=True)` to inspect an existing project",
        "without creating files or allowing writes. Opening a project is passive.",
        "Standalone scientific operations do not require a project. CALM rejects incompatible",
        "project files without migrating or modifying them.",
        "",
        "A missing read-only project raises `FileNotFoundError`. A conflicting",
        "potential or a write through a read-only project raises `calm.ProjectPersistenceError`.",
        "For [an exact round trip](../../use/projects.md#recover-the-match-used-in-a-build),",
        "compare the loaded build’s candidate with its saved search by `occurrence_id`.",
        "",
        "Searches share identical recipes and surface evidence. Each returned",
        "candidate retains its original search, position, rank and buildability.",
        "The name and all required data are saved together. This example uses",
        "the [two selected slabs](../../learn/first-interface.md#choose-which-planes-touch) from the first lesson.",
        "",
        "```python",
        "import calm",
        "",
        "search = calm.search_interfaces(surface_a, surface_b)",
        'with calm.open_project("study.calm") as project:',
        '    project.save(search, name="surface-pair-search")',
        'with calm.open_project("study.calm", read_only=True) as reader:',
        '    reopened = reader.load("surface-pair-search")',
        "```",
        "",
        "Use [Projects](../../use/projects.md) to organize saved results and selections.",
        "",
        "## Exploring a saved project",
        "",
        "Start with `project.summary()`. The domain inventories return a live",
        "`Inventory`. Use `count()` for its size or `page(offset=0, limit=20)` for",
        "a detached page of 1 to 200 requested rows. A page supports indexing,",
        "`has_more`, `to_rows()` and optional `to_dataframe()`. Each `InventoryEntry`",
        "has a descriptive label, names, a variant count and scientific details.",
        "Use `project.load(entry)` on an exact row. For several variants, first",
        "use `inventory.expand(entry).page()` to choose one.",
        "",
        "Visibility is `all`, `named` or `unnamed`.",
        "Use the open project to request pages. A stale inventory raises",
        "`ProjectPersistenceError`. Request a fresh inventory after a write.",
        "",
        "### Scientific queries",
        "",
        "Chain these methods on a live inventory. Each returns a new inventory.",
        "See [Query a study](../../use/projects.md#query-a-study) for fields, units,",
        "Boolean conditions and provenance examples.",
        "",
        "| Method | Meaning |",
        "| --- | --- |",
        "| `where(field, operator, value=None, *, unit=None)` | Require a condition or pass one nested Boolean tuple. Ranges include both endpoints. |",
        "| `aggregate(field, function)` | Use one candidate minimum or maximum across matching occurrences. Choose `min` or `max` before filtering or sorting contextual fields. |",
        "| `order_by(field, *, descending=False, across_groups=False)` | Append a stable sort key. Energy values stay in compatible groups by default. |",
        "| `group_by(*fields)` | Keep individual rows together with group keys and sizes. |",
        "| `limit(count)` | Apply one positive cap across the ordered population. |",
        "| `refresh()` | Start a fresh view with the same criteria. |",
        "",
        "Use `project.save(inventory, name=...)` in its originating project to",
        "retain the versioned criteria and explicit scope. Saving does not copy",
        "matches. `project.load(name)` returns a new inventory, evaluated on its",
        "first count or page. See [Save and reopen a query](../../use/projects.md#save-and-reopen-a-query).",
        "",
        "### Saved membership",
        "",
        "Use `project.create_selection(name, source)` to save a fixed selection.",
        "Pass an inventory or a nonempty ordered iterable of exact entries from",
        "one inventory family in this project. An inventory includes every row",
        "up to its query limit. Pass `dynamic=True` with an inventory to allow",
        "explicit refresh. See [Save a fixed or dynamic selection](../../use/projects.md#save-a-fixed-or-dynamic-selection).",
        "",
        "For a dynamic selection, `selection.refresh(name=...)` evaluates the",
        "query in the open, writable project and returns a saved selection.",
        "Changed membership requires a new name. Unchanged membership reuses",
        "the same snapshot. A fixed selection raises `ValueError` on refresh.",
        "",
        "Loading a named selection returns the saved positions, including repeats.",
        "Use `selection.count()` and `selection.page(offset=0, limit=20)` to inspect",
        "them. Load an exact row with `project.load(row)`. The zero-based",
        "`selection_position` in its details is independent of the search ordinal.",
        "Use `selection.history()` for the snapshots leading to this membership.",
        "`selection.diff(earlier)` reports added positions in the new snapshot,",
        "removed positions in the earlier one and moves as pairs of old and new",
        "positions. Repeated entries are matched in their original order.",
        "",
        "### Project cleanup",
        "",
        "Use [a read-only preview](../../use/projects.md#review-and-reclaim-project-space)",
        "to inspect `space`, `affected`, `protected` and `blocked` before confirming.",
        "An empty name list requests compaction only. Retirement is permanent.",
        "Check the result's `reclaimed_bytes` and `compaction_error` after confirmation.",
        "",
        "## Project operations",
        "",
    ]

    for group in PROJECT_GROUPS:
        rows = grouped.get(group, [])
        if not rows:
            continue
        guides = PROJECT_GROUP_GUIDES[group]
        lines.extend(
            (
                f"### {PROJECT_GROUP_TITLES[group]}",
                "",
                f"Workflow guidance: {_guide_links(guides)}.",
                "",
                "| Operation | Purpose |",
                "| --- | --- |",
            )
        )
        for row in rows:
            lines.append(
                f"| [`{row['name']}`](#project-{row['name'].replace('_', '-')}) "
                f"| {_escape_markdown_cell(_project_purpose(row))} |"
            )
        lines.append("")

    lines.extend(("## Exact signatures", ""))
    for group in PROJECT_GROUPS:
        rows = grouped.get(group, [])
        if not rows:
            continue
        guides = PROJECT_GROUP_GUIDES[group]
        lines.extend(
            (
                f"### {PROJECT_GROUP_TITLES[group]}",
                "",
                f"See {_guide_links(guides)} for normal workflow sequencing and",
                "scientific interpretation.",
                "",
            )
        )
        for row in rows:
            method = getattr(project_cls, row["name"])
            anchor = row["name"].replace("_", "-")
            lines.extend(
                (
                    f"#### `{row['name']}` {{ #project-{anchor} }}",
                    "",
                    _project_purpose(row),
                    "",
                    _signature_block(f"project.{row['name']}", method, drop_first=True),
                    "",
                )
            )
            lines.extend(_render_operation_details(method))
    return "\n".join(lines).rstrip() + "\n"


def _render_member_list(cls: type[Any], members: tuple[str, ...]) -> list[str]:
    attributes = [name for name in members if _member_kind(cls, name) == "attribute"]
    operations = [name for name in members if _member_kind(cls, name) == "operation"]
    lines: list[str] = []
    if attributes:
        lines.extend(("**Key attributes:** " + ", ".join(f"`{name}`" for name in attributes), ""))
    if operations:
        lines.extend(("**Public operations**", ""))
        lines.extend(f"- `{_member_signature(cls, name)}`" for name in operations)
        lines.append("")
    return lines


_SCIENTIFIC_NOTES = {
    "SurfaceCollection": """`one` returns the unique matching slab. No match raises `LookupError`.
Multiple matches raise `calm.AmbiguousSelectionError`. Check both faces and the shift.""",
    "OrientationSweep": """Pass one ordered pair of Miller triples, a list of pairs or omit the
selector for all pairs. `plot()` marks the front among retained matches.
`pareto()` requires complete, untruncated results for every selected pair.
Save completed searches individually through `searches`.""",
    "InterfaceSearchResult": """`n_admitted` counts distinct matches within the bounds. `n_retained`
counts the ranked matches returned. A retention cap can set `truncated`
while `complete` remains true. `best` is `None` if nothing was retained.
`pareto` returns retained members of the full admitted front.""",
    "CandidateCollection": """`pareto(scope="search")` keeps members of the original admitted
front and requires evidence from one search. `scope="collection"`
recomputes dominance on just the supplied matches. A filter on
`max_principal_strain` here applies only to the current collection.
An invalid scope or missing search evidence for a nonempty search-scope
selection raises `ValueError`.""",
    "EnergyConvention": """See [ReferenceCapability](returned-objects.md#types-referencecapability)\nfor the result of `reference_capability()`.""",
    "InterfaceCandidate": """`n_atoms` is the exact count for the prepared slabs and integer repeats.
The alias `n_atoms_estimate` remains the default table and dictionary key.

`build` returns an unrelaxed periodic `Interface` for this exact
`occurrence_id`. Supply [BuildSettings](inputs-settings.md#buildsettings)
or individual controls. Mixing them raises `TypeError`. An unbuildable
candidate raises `calm.UnsupportedOperationError`.""",
    "Interface": """`to_ase()` returns an ASE `Atoms` copy with cell vectors as rows.
`area_A2` measures one contact. `gap` and `periodic_gap` are initial
normal separations in Å. Inspect the coordinates for relaxed distances.""",
    "IncompleteSearchError": """Read `settings` and `diagnostic` on the exception.
No partial candidate set is returned.""",
    "export": """Returns absolute paths in output order, followed by companions.
Existing destinations raise `FileExistsError`. Use `metadata="json"` to
[verify file checksums and atom order](../../use/projects.md#check-a-poscar-against-its-saved-build).""",
    "relax_interface": """Check `converged` before using `interface`. A nonconverged result
keeps `terminal_interface` and `termination_reason` for diagnosis.
[Check the stopping criterion](../../use/relax-evaluate.md#relax-at-fixed-cell).""",
    "evaluate_energy": """The raw total is in eV for the whole cell. A failed calculator
evaluation can raise `calm.CalculationError`.""",
    "derive_interfacial_energy": """Use compatible energies and references for the same target.
Inspect `value_eV_per_A2` and `value_J_per_m2`. Inconsistent reference
evidence can raise `calm.IncompatibleReferenceError`.""",
    "set_verbosity": """Choose `"quiet"` (default), `"summary"` (outer outcomes) or
`"progress"` (starts and updates). Feedback uses stderr. Invalid modes raise
`ValueError`. Python logging and warnings remain independent.""",
    "verbosity": """`with calm.verbosity("progress"):` overrides the mode locally.
Nested blocks restore it on exit, including exceptions. See `set_verbosity` for valid modes.""",
    "preview_thickness": """Return one detached dictionary per registered cut, in generation order.
Use a positive minimum atom span in Å and signed Miller indices in the
standardized conventional frame. Each row identifies the shift, faces and
cut fraction. Compare `minimum` for that cut, `exact` for whole parent
repeats and `generation` for the current shared count. Each reports
`layers`, `thickness_A`, `overshoot_A`, `n_atoms`, `parent_phase_steps`,
`parent_bulk_closes` and `within_layer_limit`. Counts exclude in-plane
replication. A shared count exceeding `max_n_layers` predicts rejection.
The exact `parent_normal_repeat_order` can greatly exceed the approximate
`stacking_translation_order`. No surface is selected or saved. Invalid
inputs and exhausted classification raise as in `generate_surfaces`.
See [Preview thickness before building](../../use/surfaces.md#preview-thickness-before-building).""",
    "generate_surfaces": """Supplying both or neither sizing option raises `ValueError`.
Supply either `layers` for an exact stacking count or `thickness`
for a minimum atom span in Å. Omit `vacuum` for an interface. A positive
value pads each side of an isolated slab in Å. Use `build(gap=...)` for
the two initial contacts and `reference_vacuum` for isolated energy
references. Inspect the selected cut in `surface.generation["construction"]`.""",
    "search_orientations": """Pass ordered lists of signed Miller triples and one shared layer count
or minimum thickness in Å. Select nonunique terminations with the shift maps.
Inspect each pair in `to_rows()` before pooling.""",
    "search_interfaces": """Pass `settings` or standalone keyword controls. Mixing them raises `TypeError`.
The inclusive strain cutoff tests the maximum absolute principal log
mismatch of each unstrained pair. See the [Mg/ZnO comparison](../../use/searches.md#compare-search-limits-on-mg-and-zno).
Returns a completed search even if no candidates are admitted or retained.
A computational bound that prevents completion raises `calm.IncompleteSearchError`.
`max_candidates` limits retention, not the population used to determine the Pareto front.""",
    "evaluate_reference_energies": """For separation and adhesion, `reference_vacuum` sets positive finite
padding in Å on each side of each isolated slab at cleavage. Omitting it
or passing `None` uses 10 Å per side independently of the original surface
padding. Strained-bulk references reject a vacuum value.""",
    "Material": """`single_point` evaluates only the requested properties on a detached copy.
Request `properties=("energy",)` for an energy-only calculator. Values in
`result["properties"]` are finite. Energy is a scalar in eV, forces are
N×3 in eV/Å with fixed sites zeroed, and stress is a six-vector in eV/Å³
in ASE order xx, yy, zz, yz, xz, xy. ASE accepts either this form or a 3×3
stress tensor. Missing, malformed or nonfinite requested outputs raise
`calm.CalculationError`. CALM checks forces before applying `FixAtoms`.""",
    "Potential": """`quiet=True` requests quieter construction for GRACE, MACE and CHGNet when
the installed loader or constructor accepts a `quiet` or `verbose` keyword
with a Boolean default. Explicit options for that call take precedence.
Imports, native libraries and providers without a local control can still
emit output. CALM leaves application streams, logging settings and
environment variables alone.""",
    "StrainedBulkReference": """`total_energy_eV` is the energy of the reference cell in `atoms`. It equals
`reference_formula_units * energy_eV_per_formula_unit`. The contribution
subtracted for the target slab is `n_formula_units * energy_eV_per_formula_unit`.
The two-contact normalization applies to the resulting excess. A saved manual
record that substitutes the slab contribution for the reference-cell total
fails validation. Recreate it from the original typed declaration under a
fresh name. Loading never rewrites the stored evidence.""",
}


def rendered_pages() -> dict[Path, str]:
    payload = _contract()
    exports = payload["exports"]

    def inventory(title, rows, intro=()):
        lines = [f"# {title}", ""]
        lines.extend(intro)
        for row in rows:
            path = row["import_path"]
            anchor = path.removeprefix("calm.").lower().replace(".", "-").replace("_", "-")
            lines.extend((f"## `{row['name']}` {{ #{anchor} }}", "",
                          f"Import: `{path}`. {_clean_public_text(row['purpose'])}", ""))
            if row["kind"] in {"function", "class"}:
                obj = _load_symbol(path)
                if row["kind"] == "function" or (row["group"] == "inputs" and row["name"] != "Material"):
                    lines.extend((_signature_block(path, obj), ""))
                if row["kind"] == "class" and row["group"] == "inputs" and _attribute_descriptions(obj):
                    lines.extend(_render_setting_fields(obj))
                if row["kind"] == "function":
                    lines.extend(_render_operation_details(obj))
                guides = UTILITY_GUIDES.get(row["name"])
                if guides:
                    lines.extend(_render_related_guides(guides))
                lines.extend(_render_member_list(obj, tuple(row.get("members", ()))))
            if row["name"] in _SCIENTIFIC_NOTES:
                lines.extend((_SCIENTIFIC_NOTES[row["name"]], ""))
            if row.get("field_contract"):
                lines.extend(("| Fields or access paths | Meaning and availability |", "| --- | --- |"))
                for fields, meaning in row["field_contract"].items():
                    lines.append(f"| `{fields}` | {_escape_markdown_cell(meaning)} |")
                lines.append("")
            if row.get("limitations"):
                lines.extend((row["limitations"], ""))
        return "\n".join(lines).rstrip() + "\n"

    recovery = ["| Exception | Meaning | Recovery guidance | Direct bases |", "| --- | --- | --- | --- |"]
    for row in exports:
        if row["group"] == "errors":
            cls = _load_symbol(row["import_path"])
            guides = _guide_links(EXCEPTION_GUIDES[row["name"]])
            bases = ", ".join(f"`{base.__name__}`" for base in cls.__bases__)
            recovery.append(f"| `{row['import_path']}` | {_escape_markdown_cell(row['purpose'])} | {guides} | {bases} |")
    recovery.append("")
    pages = {
        OUTPUT_ROOT / "project.md": render_project(payload),
        OUTPUT_ROOT / "inputs-settings.md": inventory("Inputs, settings, and scientific operations", (
            row for row in exports if row["group"] in {"inputs", "science"}), (
                "See [surface generation](../../use/surfaces.md) and [construction and refinement](../../use/build-refine.md).",
                "For reference settings and units see [energy conventions](../../understand/energetics.md).", "",
                "Where a call accepts `settings` and `**controls`, pass either the named settings",
                "object or its fields as keywords. Supplying both raises `TypeError`.",
                "For example, `settings=calm.SearchSettings(max_atoms=200)` and `max_atoms=200`",
                "are alternative ways to set the same bound. Explicit parameters such as",
                "`potential` remain separate. A signature default of `<factory>` creates a fresh",
                "value on each call.", "")),
        OUTPUT_ROOT / "returned-objects.md": inventory("Returned objects and supporting types", (
            *[row for row in exports if row["group"] == "results"], *payload["supporting_types"]), (
                "Scientific results come from their owning operations; their constructors are not part of the normal workflow.",
                "Use `to_rows()`",
                "for detached values and `write_table()` where supported.", "")),
        OUTPUT_ROOT / "exceptions-utilities.md": inventory("Exceptions and utilities", (
            row for row in exports if row["group"] in {"errors", "utilities", "metadata"}), recovery),
    }
    combined = "\n".join(pages.values())
    leaks = [term for term in _FORBIDDEN_VISIBLE_TERMS if term.lower() in combined.lower()]
    if leaks:
        raise ValueError(f"Internal terminology leaked into API reference: {leaks}")
    return pages
