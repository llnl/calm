"""Check a built CALM manual in headless Chrome with a disposable profile."""

from __future__ import annotations

import argparse
from functools import partial
from html import unescape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

from .prepare import prepared_pages


def expectations() -> dict[str, dict]:
    """Derive counts and exact code from the sources, independent of built HTML."""
    checks = {}
    for path, text in prepared_pages().items():
        url = path.parent if path.stem == "index" else path.with_suffix("")
        prose = re.sub(r"^```[^\n]*\n.*?^```$", "", text, flags=re.M | re.S)
        checks[url.as_posix()] = {
            "math": prose.count(r"\(") + prose.count(r"\["),
            "figures": len(
                re.findall(r"<figure\b[^>]*\bcalm-(?:steps|registry)\b", prose)
            ),
            "anchors": re.findall(r"\{ #([\w-]+) \}", prose),
            "imports": [
                line.replace("`", "")
                for line in prose.splitlines()
                if line.startswith("Import: ")
            ],
            "code": re.findall(r"^```(?:python|text)\n(.*?)\n```$", text, re.M | re.S),
        }
    return checks


class _Handler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def check(site: Path, chrome: str) -> str:
    if not (site / "index.html").is_file():
        raise FileNotFoundError(
            f"Build the manual first. Missing {site / 'index.html'}"
        )
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "web"
        shutil.copytree(site, root / "site")
        tests = Path(__file__).with_name("browser_checks.js")
        shutil.copyfile(tests, root / tests.name)
        (root / "checks.json").write_text(json.dumps(expectations()), encoding="utf-8")
        (root / "index.html").write_text(
            '<!doctype html><meta charset="utf-8"><pre id="result">Incomplete</pre>'
            '<script src="browser_checks.js"></script>',
            encoding="utf-8",
        )
        handler = partial(_Handler, directory=root)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                run = subprocess.run(
                    [
                        chrome,
                        "--headless",
                        "--no-first-run",
                        "--disable-background-networking",
                        f"--user-data-dir={tmp}/profile",
                        "--virtual-time-budget=60000",
                        "--dump-dom",
                        f"http://127.0.0.1:{server.server_port}/",
                    ],
                    text=True,
                    capture_output=True,
                    timeout=90,
                )
            finally:
                server.shutdown()
                thread.join()
        result = re.search(r'<pre id="result">(.*?)</pre>', run.stdout, re.S)
        if run.returncode or not result:
            raise RuntimeError(
                f"Chrome exited with {run.returncode}. {run.stderr[-1000:]}"
            )
        report = unescape(result[1])
        if not report.startswith("Passed "):
            raise RuntimeError(report)
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path, help="strict build output directory")
    parser.add_argument(
        "--chrome", default="google-chrome", help="Chrome or Chromium executable"
    )
    args = parser.parse_args()
    try:
        print(check(args.site, args.chrome))
    except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"Browser regression failed. {exc}\n")
