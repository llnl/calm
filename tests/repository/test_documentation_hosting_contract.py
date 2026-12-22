"""Public Sphinx manual, historical routes and publication boundaries."""

import json
from pathlib import Path

from engineering.documentation.add_sphinx_redirects import add_redirects

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "sphinx-manual/source"
TOOLS = ROOT / "engineering/documentation"
WORKFLOWS = ROOT / ".github/workflows"


def test_public_manual_owns_navigation_and_shared_scientific_figures():
    sections = json.loads((SOURCE / "navigation.json").read_text())
    pages = [name for section in sections.values() for name, _ in section]
    assert sorted(pages) == sorted(p.stem for p in SOURCE.glob("*.rst"))
    for page in pages:
        text = (SOURCE / f"{page}.rst").read_text()
        assert "czgitlab.llnl.gov" not in text
        assert "archive/" not in text
    shared = ROOT / "docs/assets/figures"
    for asset in shared.rglob("*.svg"):
        public = SOURCE / "_static/figures" / asset.relative_to(shared)
        assert public.read_bytes() == asset.read_bytes(), asset


def test_old_routes_preserve_split_topics_and_api_fragments(tmp_path):
    routes = json.loads((TOOLS / "sphinx_redirects.json").read_text())
    fragments = json.loads((TOOLS / "sphinx_fragments.json").read_text())
    historical = {
        path.relative_to(ROOT / "docs").with_suffix("").as_posix().removesuffix("/index")
        for path in (ROOT / "docs").rglob("*.md")
    } - {"index"}
    assert set(fragments) == historical
    assert sum(map(len, fragments.values())) == 363
    assert set(routes) == historical | {"use/datasets-campaigns"}
    assert routes["use/relax-evaluate"] == "relaxation"
    assert routes["understand/strain-registry"] == "partition"
    for route, mapping in fragments.items():
        assert [v for v in mapping.values() if "#" not in v] == [routes[route]]
        for destination in mapping.values():
            assert (SOURCE / (destination.split("#")[0] + ".rst")).is_file()
    assert fragments["use/projects"]["export-files"] == "exports#export-files"
    assert fragments["reference/api/exceptions-utilities"]["--version--"] == "exceptions#version"
    for page in SOURCE.glob("*.rst"):
        (tmp_path / (page.stem + ".html")).touch()
    add_redirects(tmp_path)
    for route, page in routes.items():
        path = tmp_path / route / "index.html"
        text = path.read_text()
        relative = "../" * len(Path(route).parts)
        assert f'href="{relative}{page}.html"' in text
        assert "target.search = location.search" in text
        assert "location.replace(target.href)" in text


def test_qualification_and_ci_use_strict_sphinx():
    matrix = ROOT / "engineering/qualification/qualification-matrix.json"
    checks = json.loads(matrix.read_text())["profiles"]["docs"]["checks"]
    build = checks[0]
    assert build["command"][1:8] == ["-m", "sphinx", "-j", "1", "-n", "-W", "--keep-going"]
    assert {"sphinx", "pydata_sphinx_theme", "bs4", "ase", "spglib", "scipy"} <= set(
        build["requires_modules"]
    )
    workflow = (WORKFLOWS / "sphinx-check.yml").read_text()
    assert "sphinx -j 1 -n -W --keep-going" in workflow
    for check, tool in zip(
        checks[1:], ("add_sphinx_redirects", "check_sphinx_links", "check_sphinx_examples"),
        strict=True,
    ):
        assert check["command"][1] == f"engineering/documentation/{tool}.py"
        assert check["command"][1] in workflow
    assert "https://llnl.github.io/calm/" in workflow
    assert "CALM_SITE_URL" in (SOURCE / "conf.py").read_text()
    assert "mkdocs" not in (ROOT / "pyproject.toml").read_text().lower()
    gitlab = (ROOT / ".gitlab-ci.yml").read_text()
    assert "mkdocs" not in gitlab and "\npages:" not in gitlab
    assert "qualification:linux-py311-contract:" in gitlab


def test_only_manual_default_branch_job_can_publish():
    pages = (WORKFLOWS / "docs-pages.yml").read_text()
    build = (WORKFLOWS / "sphinx-check.yml").read_text()
    assert "on:\n  workflow_dispatch:\n\npermissions:" in pages
    assert "uses: ./.github/workflows/sphinx-check.yml" in pages
    assert "package_pages: true" in pages
    assert "pull_request:" in build and "workflow_call:" in build
    assert "default: false" in build
    assert 'test "$GITHUB_REF" = "refs/heads/$DEFAULT_BRANCH"' in build
    assert "actions/upload-pages-artifact@v4" in build
    assert "path: ${{ runner.temp }}/calm-review/calm/" in build
    before, deploy = pages.split("\n  deploy:\n")
    for scope in (before, build):
        assert "contents: read" in scope
        assert "write" not in scope and "actions/deploy-pages" not in scope
    for scope in (before, deploy):
        assert "github.repository == 'llnl/calm'" in scope
        assert "github.ref == format('refs/heads/{0}', github.event.repository.default_branch)" in scope
    assert "needs: build" in deploy
    assert "name: github-pages" in deploy
    assert "pages: write" in deploy and "id-token: write" in deploy
    assert "actions/deploy-pages@v4" in deploy and "checkout" not in deploy
