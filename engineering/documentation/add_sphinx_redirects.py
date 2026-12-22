"""Add redirects from the former MkDocs page routes to the Sphinx manual."""

from __future__ import annotations

import argparse
import json
import os
from html import escape
from pathlib import Path


def add_redirects(site: Path) -> None:
    routes = json.loads(
        Path(__file__).with_name("sphinx_redirects.json").read_text(encoding="utf-8")
    )
    fragments = json.loads(
        Path(__file__).with_name("sphinx_fragments.json").read_text(encoding="utf-8")
    )
    if fragments.keys() - routes.keys():
        raise ValueError("Fragment map contains unknown routes")
    for route, name in routes.items():
        anchors = json.dumps(fragments.get(route, {})).replace("<", r"\u003c")
        target = site / f"{name}.html"
        if not target.is_file():
            raise FileNotFoundError(target)
        page = site / route / "index.html"
        if page.exists():
            raise FileExistsError(page)
        link = escape(os.path.relpath(target, page.parent), quote=True)
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(
            '<!doctype html>\n<html lang="en"><meta charset="utf-8">\n'
            '<title>CALM documentation moved</title>\n'
            f'<link rel="canonical" href="{link}">\n'
            f'<noscript><meta http-equiv="refresh" content="0; url={link}"></noscript>\n'
            f'<p><a id="destination" href="{link}">Continue to the CALM manual</a></p>\n'
            f'<script id="fragments" type="application/json">{anchors}</script>'
            '<script>const target = new URL(document.querySelector("#destination").href);'
            'const anchors = JSON.parse(document.getElementById("fragments").textContent);'
            'const key = location.hash.slice(1);'
            'if (Object.hasOwn(anchors, key)) {'
            'const [page, id] = anchors[key].split("#");'
            'target.pathname = new URL(page + ".html", target).pathname;'
            'target.hash = id || "";'
            '} else { target.hash = location.hash; }'
            'target.search = location.search;'
            'location.replace(target.href);</script>\n</html>\n',
            encoding="utf-8",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    add_redirects(parser.parse_args().site)
