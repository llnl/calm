"""Render Sphinx signatures from the same runtime declarations as MkDocs."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
from typing import Any

from docutils import nodes
from docutils.parsers.rst import Directive
from sphinx.domains.python import PyFunction

import calm
from calm import types
from engineering.documentation.api_reference_manifest import (
    CONTRACT,
    _signature_parts,
    _signature_text,
)

_PUBLIC = json.loads(CONTRACT.read_text(encoding="utf-8"))
_MEMBERS = {
    row["name"]: set(row["members"])
    for group in ("exports", "supporting_types")
    for row in _PUBLIC[group]
}
_MEMBERS["Project"].update(row["name"] for row in _PUBLIC["project_methods"])


def resolve(name: str, env) -> tuple[Any, bool]:
    """Resolve a supported top-level callable or public class method."""
    owner, _, member = name.removeprefix("calm.").partition(".")
    if owner == "project":
        owner = "Project"
    if owner not in _MEMBERS or (member and member not in _MEMBERS[owner]):
        raise ValueError(f"Unsupported public API target: {name}")
    obj = getattr(calm if owner in calm.__all__ else types, owner)
    if member:
        obj = getattr(obj, member)
    for source in (
        CONTRACT,
        Path(__file__),
        Path(CONTRACT.parents[1]) / "documentation/api_reference_manifest.py",
    ):
        env.note_dependency(str(source))
    if source := inspect.getsourcefile(inspect.unwrap(obj)):
        env.note_dependency(source)
    return obj, bool(member)


class Signature(Directive):
    required_arguments = 1
    has_content = False

    def run(self) -> list[nodes.Node]:
        name = self.arguments[0]
        obj, drop_first = resolve(name, self.state.document.settings.env)
        _signature_parts(obj, drop_first=drop_first)
        text = _signature_text(name, obj, drop_first=drop_first)
        return [nodes.literal_block(text, text, language="text")]


class Function(PyFunction):
    def handle_signature(self, sig, signode):
        obj, _ = resolve(sig, self.env)
        # Keep the domain entry compact. Typed signatures are in the API chapter.
        raw = inspect.signature(obj)
        signature = sig + str(
            raw.replace(
                parameters=[
                    p.replace(annotation=inspect.Parameter.empty)
                    for p in raw.parameters.values()
                ],
                return_annotation=inspect.Signature.empty,
            )
        )
        return super().handle_signature(signature, signode)


def member_role(name, rawtext, text, lineno, inliner, options=None, content=None):
    _, member = text.split(".", 1)
    obj, drop_first = resolve(text, inliner.document.settings.env)
    parts, returns = _signature_parts(obj, drop_first=drop_first)
    signature = f"{member}({', '.join(parts)})"
    if returns:
        signature += f" -> {returns}"
    return [nodes.literal(rawtext, signature)], []


def setup(app):
    app.add_directive("calm-signature", Signature)
    app.add_directive_to_domain("py", "calm-function", Function)
    app.add_role("calm-signature", member_role)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
