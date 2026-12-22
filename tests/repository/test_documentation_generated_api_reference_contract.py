"""Contracts for CALM's generated user-facing API reference."""

from __future__ import annotations

import ast
import dataclasses
import io
import importlib
import inspect
import json
from pathlib import Path
import re
import runpy
import sys
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
DOCUMENTATION_BUILD = ROOT / "engineering" / "documentation"
CONTRACT = ROOT / "engineering" / "architecture" / "current-public-contract.json"
if str(DOCUMENTATION_BUILD) not in sys.path:
    sys.path.insert(0, str(DOCUMENTATION_BUILD))
import api_reference_manifest as manifest  # noqa: E402


EXPECTED_PAGES = {
    Path("reference/api/project.md"),
    Path("reference/api/inputs-settings.md"),
    Path("reference/api/returned-objects.md"),
    Path("reference/api/exceptions-utilities.md"),
}


def _payload() -> dict:
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def _documentable_members(target: str) -> set[str]:
    module_name, object_name = target.rsplit(".", 1)
    obj = getattr(importlib.import_module(module_name), object_name)
    members = set(dir(obj))
    for cls in getattr(obj, "__mro__", (obj,)):
        members.update(getattr(cls, "__annotations__", {}))
        members.update(getattr(cls, "__dataclass_fields__", {}))
    return members


def test_generated_pages_are_deterministic_and_cover_the_public_contract() -> None:
    payload = _payload()
    pages = manifest.rendered_pages()
    assert pages == manifest.rendered_pages()
    assert set(pages) == EXPECTED_PAGES
    for relative, text in pages.items():
        assert (DOCS / relative).read_text(encoding="utf-8") == text
        anchors = re.findall(r"\{ #([\w-]+) \}", text) + re.findall(r'<a id="([\w-]+)">', text)
        assert len(anchors) == len(set(anchors)), relative

    project = pages[Path("reference/api/project.md")]
    inputs = pages[Path("reference/api/inputs-settings.md")]
    returned = pages[Path("reference/api/returned-objects.md")]
    utilities = pages[Path("reference/api/exceptions-utilities.md")]

    assert "ASE order xx, yy, zz, yz, xz, xy" in inputs
    assert "`reference_formula_units * energy_eV_per_formula_unit`" in returned
    assert "`n_formula_units * energy_eV_per_formula_unit`" in returned
    assert "calm.open_project" in project
    assert "optional snapshot persistence" in project
    for row in payload["project_methods"]:
        assert row["name"] in project

    for row in payload["exports"]:
        if row["group"] in {"inputs", "settings", "science"}:
            assert f"calm.{row['name']}" in inputs
        elif row["group"] in {"metadata", "errors", "utilities"}:
            assert f"calm.{row['name']}" in utilities
    assert "`calm.Project`" in project
    assert "calm.open_project" in project

    for row in payload["workflow_objects"]:
        assert f"`{row['name']}`" in returned
    for row in payload["supporting_types"]:
        assert f"`{row['import_path']}`" in returned

    combined = "\n".join(pages.values())
    assert "::: " not in combined
    for phrase in ("beginner api", "basic api", "advanced api", "frozen beta"):
        assert phrase not in combined.lower()


def test_generated_signatures_cover_the_live_public_namespace() -> None:
    import calm

    pages = "\n".join(manifest.rendered_pages().values())
    rows = _payload()["exports"]
    assert {row["name"] for row in rows} == {*calm.__all__, "__version__"}
    for row in rows:
        path = row["import_path"]
        obj = getattr(calm, row["name"])
        assert f"`{path}`" in pages
        if row["kind"] == "function":
            # Parse the published declaration independently of the signature formatter.
            signature, = re.findall(rf"^```text\n({re.escape(path)}\(.*?)\n```$", pages, re.M | re.S)
            declaration = signature.replace(path, "operation", 1)
            definition = ast.parse(f"def {declaration}: pass").body[0]
            args = definition.args
            names = [a.arg for a in (*args.posonlyargs, *args.args, *args.kwonlyargs)]
            if args.kwarg:
                names.append(args.kwarg.arg)
            assert names == list(inspect.signature(obj).parameters)
            assert definition.returns is not None
            if path == "calm.open_project":
                assert "read_only: bool = False" in signature
                assert "retention: str = 'final'" in signature
    assert "SnapshotProject" not in pages and "ReferenceEnergyCapability" not in pages
    assert ") -> Project" in pages
    assert "reference_capability() -> ReferenceCapability" in pages


def test_signature_keeps_quoted_literal_values_in_generated_pages() -> None:
    returned = manifest.rendered_pages()[Path("reference/api/returned-objects.md")]
    assert (
        "`pareto(*, scope: Literal['search', 'collection']) -> CandidateCollection`"
        in returned
    )


def test_annotation_simplifies_type_names_without_changing_literal_values() -> None:
    from typing import Literal, Union

    expected = "Literal['calm.foo.Bar', 'typing.X', '_CampaignCaseVariant', 'é', False, 1]"
    assert manifest._format_annotation(
        Literal["calm.foo.Bar", "typing.X", "_CampaignCaseVariant", "é", False, 1],
    ) == expected
    assert manifest._format_annotation(
        Union[int, Literal["typing.X", "calm.foo.Bar"]],
    ) == "Union[int, Literal['typing.X', 'calm.foo.Bar']]"
    assert manifest._format_annotation(
        list[Literal["typing.X"]] | None,
    ) == "list[Literal['typing.X']] | None"
    assert manifest._format_annotation(
        "dict['Surface',\n typing.Literal['calm.foo.Bar', 'typing.X', '_CampaignCaseVariant', 'é', False, 1]]"
        " | calm.interface.model.Interface",
    ) == f"dict[Surface,\n {expected}] | Interface"
    literal = r"Literal['value with a bracket ]', 'a\'b']"
    quoted = '"' + literal + " | 'Interface'" + '"'
    assert manifest._format_annotation(quoted) == f"{literal} | Interface"
    assert manifest._format_annotation("'Surface' | 'Interface'") == "Surface | Interface"
    assert manifest._format_annotation("'CandidateCollection'") == "CandidateCollection"


def test_generated_reference_uses_only_user_facing_names_and_language() -> None:
    payload = _payload()
    combined = "\n".join(manifest.rendered_pages().values())

    for namespace in payload["internal_namespaces"]:
        assert f"from {namespace}" not in combined
        assert f"import {namespace}" not in combined
        assert f"### `{namespace}" not in combined
    for phrase in (
        "current-schema",
        "durable query view",
        "public Material facade",
        "project projection",
        "persisted payload",
        "serializer",
        "database table",
        "internal workspace state",
        "project-bound dataset record",
        "project-bound campaign record",
        "campaign-run record",
        "saved interface and energy records",
    ):
        assert phrase not in combined

    assert re.search(r"\bauthority\b", combined, flags=re.IGNORECASE) is None

    # This string is an exact, user-selectable EnergyConvention value. It may
    # appear in the signature and field explanation, but no prose use of the
    # implementation-oriented adjective is allowed.
    authoritative_tokens = re.findall(r"authoritative[A-Za-z0-9_]*", combined)
    assert authoritative_tokens
    assert set(authoritative_tokens) == {"authoritative_interface_area"}


def test_curated_members_exist_and_hide_low_level_record_fields() -> None:
    payload = _payload()
    rows = {row["name"]: row for row in payload["workflow_objects"]}
    returned = manifest.rendered_pages()[Path("reference/api/returned-objects.md")]

    for name, row in rows.items():
        members = row["members"]
        available = _documentable_members(row["implementation"])
        missing = sorted(set(members) - available)
        assert missing == [], f"{name} has unknown curated members: {missing}"

    for hidden in ("payload", "authority", "spec", "progress", "metadata"):
        assert f"`{hidden}`" not in returned

    assert "Do not construct" not in returned
    assert "their constructors are not part of the normal workflow" in " ".join(
        returned.split()
    )


def test_generated_table_reference_matches_scientific_and_snapshot_interfaces() -> None:
    page = manifest.rendered_pages()[Path("reference/api/returned-objects.md")]
    for name, methods in {
        "InterfaceSearchResult": ("to_rows", "write_table"),
        "CandidateCollection": ("to_rows", "write_table"),
        "RegistrySearchResult": ("to_rows", "write_table"),
    }.items():
        owner = manifest._load_symbol(f"calm.{name}")
        section = page.split(f"## `{name}` {{", 1)[1].split("\n## ", 1)[0]
        for method in methods:
            assert f"`{manifest._member_signature(owner, method)}`" in section
    assert "available_views()" not in page


def test_settings_reference_uses_live_constructor_signatures() -> None:
    payload = _payload()
    page = manifest.rendered_pages()[Path("reference/api/inputs-settings.md")]
    for row in payload["exports"]:
        if not row["name"].endswith("Settings") and row["name"] != "EnergyConvention":
            continue
        cls = manifest._load_symbol(row["implementation"])
        assert dataclasses.is_dataclass(cls), row["implementation"]
        assert manifest._signature_text(f"calm.{row['name']}", cls) in page
        for field in dataclasses.fields(cls):
            assert field.name in page

    material = next(row for row in payload["exports"] if row["name"] == "Material")
    potential = next(row for row in payload["exports"] if row["name"] == "Potential")
    assert "calm.Material(" not in page
    assert manifest._signature_text("calm.Potential", manifest._load_symbol("calm.Potential")) in page
    for row in (material, potential):
        for member in row["members"]:
            assert re.search(rf"`{re.escape(member)}(?:`|\()", page), member
    assert "_calculator" not in page
    assert "_external_calculator" not in page
    assert "authority:" not in page


def test_mkdocs_emits_every_virtual_page_without_mkdocstrings(monkeypatch) -> None:
    mkdocs = (ROOT / "archive/documentation-notes/mkdocs.yml.txt").read_text(encoding="utf-8")
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "engineering/documentation/generate_api_reference.py" in mkdocs
    assert all(relative.as_posix() in mkdocs for relative in EXPECTED_PAGES)
    assert "mkdocstrings" not in mkdocs
    assert "mkdocstrings" not in pyproject

    emitted: dict[Path, str] = {}

    class Capture(io.StringIO):
        def __init__(self, path: str) -> None:
            super().__init__()
            self.path = Path(path)

        def __enter__(self) -> "Capture":
            return self

        def __exit__(self, *args: object) -> None:
            emitted[self.path] = self.getvalue()
            self.close()

    monkeypatch.setitem(
        sys.modules,
        "mkdocs_gen_files",
        SimpleNamespace(open=lambda path, mode: Capture(path)),
    )
    runpy.run_path(
        str(ROOT / "archive/documentation-notes/generate_api_reference.py.txt"),
        run_name="__main__",
    )
    assert emitted == manifest.rendered_pages()


def test_documented_project_operations_have_docstrings() -> None:
    project = manifest._load_symbol("calm.Project")
    missing = [
        row["name"] for row in _payload()["project_methods"] if not inspect.getdoc(getattr(project, row["name"]))
    ]
    assert missing == []


def test_unannotated_project_returns_have_typed_docstring_entries() -> None:
    """Keep return information available to the compact signature generator."""

    project = ast.parse(inspect.getsource(manifest._load_symbol("calm.Project"))).body[0]
    public_operations = {row["name"] for row in _payload()["project_methods"]}

    malformed: list[str] = []
    for node in project.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name not in public_operations or node.returns is not None:
            continue
        docstring = ast.get_docstring(node) or ""
        lines = docstring.splitlines()
        try:
            returns_index = next(
                index for index, line in enumerate(lines) if line.strip() == "Returns:"
            )
        except StopIteration:
            continue
        first_value = next(
            (line.strip() for line in lines[returns_index + 1 :] if line.strip()), ""
        )
        closing = first_value.find("):")
        if not (first_value.startswith("(") and closing > 1):
            malformed.append(node.name)
    assert malformed == []


PRINCIPAL_WORKFLOW_METHODS = {
    "require",
    "orientations",
    "compare_searches",
    "plan_refinement",
    "revise_refinement",
    "progress",
    "record",
    "save",
    "load",
    "names",
    "summary",
    "materials",
    "surfaces",
    "searches",
    "candidates",
    "structures",
    "results",
    "create_selection",
    "preview_cleanup",
    "apply_cleanup",
    "export_manifest",
    "check_reuse",
    "calculate",
    "lineage",
    "history",
    "close",
}


def _google_section_entries(docstring: str, section: str) -> dict[str, str]:
    lines = inspect.cleandoc(docstring).splitlines()
    marker = f"{section}:"
    try:
        start = lines.index(marker) + 1
    except ValueError:
        return {}

    entries: dict[str, list[str]] = {}
    current: str | None = None
    for line in lines[start:]:
        if line and not line.startswith(" ") and line.endswith(":"):
            break
        match = re.match(r"^    ([A-Za-z_][A-Za-z0-9_]*)(?: \([^)]*\))?:\s*(.*)$", line)
        if match:
            current = match.group(1)
            entries[current] = [match.group(2)]
            continue
        typed_return = re.match(r"^    \(([^)]+)\):\s*(.*)$", line)
        if typed_return:
            current = f"({typed_return.group(1)})"
            entries[current] = [typed_return.group(2)]
            continue
        if current is not None and line.startswith("        "):
            entries[current].append(line.strip())
    return {name: " ".join(parts).strip() for name, parts in entries.items()}


def test_public_settings_document_every_field_and_default() -> None:
    failures: list[str] = []
    for row in _payload()["exports"]:
        if not row["name"].endswith("Settings") and row["name"] != "EnergyConvention":
            continue
        module_name, object_name = row["implementation"].rsplit(".", 1)
        cls = getattr(importlib.import_module(module_name), object_name)
        entries = _google_section_entries(inspect.getdoc(cls) or "", "Attributes")
        for field in dataclasses.fields(cls):
            description = entries.get(field.name)
            if not description:
                failures.append(f"{row['name']}.{field.name}: undocumented")
                continue
            has_default = (
                field.default is not dataclasses.MISSING
                or field.default_factory is not dataclasses.MISSING
            )
            if has_default and "default" not in description.lower():
                failures.append(f"{row['name']}.{field.name}: default omitted")
    assert failures == []


def test_principal_workflows_document_arguments_returns_and_exceptions() -> None:
    payload = _payload()
    names = {row["name"] for row in payload["project_methods"]}
    assert names == PRINCIPAL_WORKFLOW_METHODS
    for name in names:
        assert f"`{name}`" in manifest.rendered_pages()[Path("reference/api/project.md")]
