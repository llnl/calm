"""Prepare CALM's Markdown and assets in a new directory without a site renderer."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from .api_reference_manifest import rendered_pages
from .tutorial_snippets import CONTRACT, ROOT, render_page


def _page_paths(rows: list[dict]) -> set[Path]:
    paths = set()
    for row in rows:
        if row.get("children"):
            paths.update(_page_paths(row["children"]))
        else:
            paths.add(Path(row["path"]))
    return paths


def prepared_pages() -> dict[Path, str]:
    """Reconstruct the historical Markdown fixtures, ignoring stored API snapshots."""
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    expected = _page_paths(contract["navigation"])
    pages = rendered_pages()
    api = {Path(path) for path in contract["api_reference"]["generated_pages"]}
    if pages.keys() != api:
        raise ValueError(f"Unexpected API page inventory: {pages.keys() ^ api}")

    docs = ROOT / "docs"
    for source in docs.rglob("*.md"):
        path = source.relative_to(docs)
        if path not in api:
            pages[path] = render_page(
                path.as_posix(), source.read_text(encoding="utf-8")
            )
    if pages.keys() != expected:
        raise ValueError(
            f"Documentation differs from navigation: {pages.keys() ^ expected}"
        )
    for path, text in pages.items():
        if not text.strip() or "--8<--" in text:
            raise ValueError(f"{path}: empty page or unresolved tutorial excerpt")
    return pages


def prepare(destination: Path) -> None:
    """Write a complete tree once. Never update the authored manual in place."""
    docs = ROOT / "docs"
    destination = destination.resolve()
    if destination.is_relative_to(docs.resolve()):
        raise ValueError("Choose an output directory outside docs/")
    if destination.exists():
        raise FileExistsError(f"Choose a new output directory: {destination}")

    pages = prepared_pages()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        tree = Path(tmp) / "docs"
        shutil.copytree(docs, tree, ignore=shutil.ignore_patterns("*.md", ".*"))
        for path, text in pages.items():
            target = tree / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        tree.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path, help="new directory outside docs/")
    args = parser.parse_args()
    try:
        prepare(args.destination)
    except (OSError, ValueError, SyntaxError) as exc:
        parser.error(str(exc))
