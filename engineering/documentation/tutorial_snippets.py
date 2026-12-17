"""Expand named Learn excerpts from the executable lessons without running them.

Each pair names the first and last statement (inclusive) in run(), or the
module-level CALM import. Only the boundaries use the AST. Copy the original
lines so readers see the same comments, spacing and multiline calls as in Python.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re
from textwrap import dedent
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mkdocs.structure.pages import Page


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "engineering/architecture/current-documentation-site.json"
TUTORIALS = json.loads(CONTRACT.read_text(encoding="utf-8"))["tutorial_product"]
LESSONS = {
    Path(path).relative_to("docs").as_posix(): name
    for name, path in TUTORIALS["learn_pages"].items()
}
SECTIONS = {
    "first-interface": {
        "first-interface-imports": ("from calm", "from calm"),
        "first-interface-materials-surfaces": ("lif", "b"),
        "first-interface-search": ("search", "if not search.candidates"),
        "first-interface-build-export": ("selected", "with open_project"),
    },
    "compare-candidates": {
        "compare-candidates-search": ("search", "with open_project"),
        "compare-candidates-select": ("candidates", "shortlist"),
        "compare-candidates-export": ("candidates.write_table", "if plot"),
    },
    "refine-relax-evaluate": {
        "refine-configure-materials": ("potential", "for name"),
        "refine-build": ("search", "interface"),
        "refine-strain-registry": ("strain", "registry.write_table"),
        "refine-relaxation": ("fixed_cell", "if not relaxation.converged"),
        "refine-energies": ("convention", "energy"),
    },
}
DIRECTIVE = re.compile(r'^```python\n--8<-- "([^":\n]+):([\w-]+)"\n```$', re.MULTILINE)


def _anchor(statement: ast.stmt) -> str | None:
    match statement:
        case (
            ast.Assign(targets=[ast.Name(id=name)])
            | ast.AnnAssign(target=ast.Name(id=name))
        ):
            return name
        case ast.Expr(value=ast.Call(func=func)):
            return ast.unparse(func)
        case ast.If(test=test):
            return f"if {ast.unparse(test)}"
        case ast.With(items=[ast.withitem(context_expr=ast.Call(func=func))]):
            return f"with {ast.unparse(func)}"
        case ast.For(target=ast.Name(id=name)):
            return f"for {name}"
    return None


def excerpts(lesson: str, source: str) -> dict[str, str]:
    """Require unique, ordered boundaries and keep nested statements together."""
    path = TUTORIALS["canonical_sources"][lesson]
    module = ast.parse(source, filename=path)
    runs = [
        s for s in module.body if isinstance(s, ast.FunctionDef) and s.name == "run"
    ]
    if len(runs) != 1:
        raise ValueError(f"{path}: expected one top-level run(), found {len(runs)}")
    imports = [
        s
        for s in module.body
        if isinstance(s, ast.ImportFrom) and s.level == 0 and s.module == "calm"
    ]
    statements = [*imports, *runs[0].body]
    labels = ["from calm"] * len(imports) + [_anchor(s) for s in runs[0].body]
    lines = source.splitlines()
    result = {}
    previous_end = 0
    for section, bounds in SECTIONS[lesson].items():
        for label in bounds:
            if labels.count(label) != 1:
                raise ValueError(
                    f"{path}:{section}: expected one {label!r}, found {labels.count(label)}"
                )
        first, last = (labels.index(label) for label in bounds)
        start = statements[first].lineno - 1
        end = statements[last].end_lineno
        if first > last or start < previous_end or end is None:
            raise ValueError(f"{path}:{section}: reversed or overlapping statements")
        indent = " " * statements[first].col_offset
        while start and lines[start - 1].startswith(indent + "#"):
            start -= 1
        code = dedent("\n".join(lines[start:end]))
        expected = ast.Module(body=statements[first : last + 1], type_ignores=[])
        if ast.dump(ast.parse(code)) != ast.dump(expected):
            raise ValueError(f"{path}:{section}: cannot copy statements unchanged")
        result[section] = code
        previous_end = end
    return result


def render_page(uri: str, markdown: str) -> str:
    """Read only the canonical source registered for this Learn page."""
    if uri not in LESSONS:
        if "--8<--" in markdown:
            raise ValueError(f"{uri}: unexpected tutorial excerpt")
        return markdown

    lesson = LESSONS[uri]
    path = TUTORIALS["canonical_sources"][lesson]
    expected = [(path, section) for section in SECTIONS[lesson]]
    found = DIRECTIVE.findall(markdown)
    if found != expected or markdown.count("--8<--") != len(expected):
        raise ValueError(f"{uri}: expected tutorial excerpts {expected}, found {found}")

    source = (ROOT / path).resolve()
    source.relative_to(ROOT / "examples")
    snippets = excerpts(lesson, source.read_text(encoding="utf-8"))
    return DIRECTIVE.sub(lambda m: f"```python\n{snippets[m[2]]}\n```", markdown)


def on_page_markdown(markdown: str, *, page: Page, **kwargs: object) -> str:
    return render_page(page.file.src_uri, markdown)
