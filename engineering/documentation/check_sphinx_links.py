"""Check local pages, anchors, downloads and assets in a built Sphinx site."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "sphinx-manual" / "source"
CONTRACT = ROOT / "engineering" / "architecture" / "current-public-contract.json"


def check_site(root: Path) -> int:
    root = root.resolve()
    pages = {
        page: BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
        for page in root.rglob("*.html")
        if not page.relative_to(root).parts[0].startswith("_")
    }
    if not pages or root / "index.html" not in pages:
        raise ValueError(f"No built Sphinx site at {root}")
    errors = []
    routes = json.loads(Path(__file__).with_name("sphinx_redirects.json").read_text())
    fragments = json.loads(Path(__file__).with_name("sphinx_fragments.json").read_text())
    for route in routes:
        redirect = pages.get(root / route / "index.html")
        if redirect is None or redirect.find(id="fragments") is None:
            errors.append(f"Missing redirect for {route}")
            continue
        if json.loads(redirect.find(id="fragments").string) != fragments.get(route, {}):
            errors.append(f"Stale fragment map for {route}")
        for key, destination in fragments.get(route, {}).items():
            stem, _, anchor = destination.partition("#")
            target_page = pages.get(root / f"{stem}.html")
            if target_page is None or (anchor and not target_page.find(id=anchor)):
                errors.append(f"{route}#{key} → {destination}")
    expected_pages = {f"{page.stem}.html" for page in SOURCE.glob("*.rst")}
    home = pages[root / "index.html"]
    for anchor in ("coherent-solidsolid-interfaces", "using-calm"):
        if not home.find(id=anchor):
            errors.append(f"Missing legacy home anchor: {anchor}")
    nav_pages = {
        urlsplit(link["href"]).path or "index.html"
        for link in home.select("nav[aria-label=Documentation] details a[href]")
    }
    missing_pages = expected_pages - nav_pages
    if missing_pages:
        errors.append(f"Missing from sidebar: {', '.join(sorted(missing_pages))}")

    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    expected_symbols = {row["name"] for row in contract["exports"]}
    expected_symbols.update(
        f"Project.{row['name']}" for row in contract["project_methods"]
    )
    expected_symbols.update(
        row["import_path"]
        for row in contract["supporting_types"]
        if row["name"] not in expected_symbols
    )
    api = pages.get(root / "api.html")
    symbols = (
        {link.get_text(strip=True) for link in api.select("#symbol-index li a")}
        if api is not None
        else set()
    )
    missing_symbols = expected_symbols - symbols
    if missing_symbols:
        errors.append(f"Missing from API index: {', '.join(sorted(missing_symbols))}")
    expected_downloads = {path.name: path for path in SOURCE.with_name("examples").glob("*.py")}
    for track in ("in_memory", "with_project"):
        expected_downloads.update({path.name: path for path in (ROOT / "examples" / track).glob("*.py")})
    linked_downloads = set()
    checked = 0
    for page, soup in pages.items():
        if soup.select_one("span.math:not(:has(img))"):
            errors.append(f"{page.relative_to(root)} contains unrendered math")
        for element in soup.select(
            "a[href], img[src], script[src], link[rel=stylesheet]"
        ):
            target = element.get("href") or element.get("src")
            if not target:
                continue
            url = urlsplit(target)
            if url.scheme or url.netloc:
                continue
            path = (page.parent / unquote(url.path)).resolve() if url.path else page
            if path.is_dir():
                path /= "index.html"
            checked += 1
            if not path.is_relative_to(root) or not path.is_file():
                errors.append(f"{page.relative_to(root)} → {target}")
            elif path.relative_to(root).parts[0] == "_downloads":
                linked_downloads.add(path.name)
                source = expected_downloads.get(path.name)
                if source is not None and source.read_bytes() != path.read_bytes():
                    errors.append(f"Stale example download: {path.name}")
            elif url.fragment and path in pages:
                if not pages[path].find(id=unquote(url.fragment)):
                    errors.append(f"{page.relative_to(root)} → {target}")
    missing_downloads = expected_downloads.keys() - linked_downloads
    if missing_downloads:
        errors.append(f"Missing example download links: {', '.join(sorted(missing_downloads))}")
    if errors:
        raise ValueError("Broken local references:\n" + "\n".join(errors))
    return checked


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    print(f"Verified {check_site(parser.parse_args().site)} local references.")
