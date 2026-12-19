"""Repository contracts for documentation hosting and build-only Pages review."""

from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MKDOCS = ROOT / "mkdocs.yml"
GITLAB_CI = ROOT / ".gitlab-ci.yml"
GITHUB_PAGES = ROOT / ".github" / "workflows" / "docs-pages.yml"
DOCS = ROOT / "docs"


def test_mkdocs_urls_are_host_configurable() -> None:
    text = MKDOCS.read_text(encoding="utf-8")
    required = (
        "site_url: !ENV CALM_SITE_URL",
        "repo_url: !ENV CALM_REPO_URL",
        "repo_name: !ENV CALM_REPO_NAME",
        "edit_uri: !ENV CALM_EDIT_URI",
    )
    missing = [entry for entry in required if entry not in text]
    assert missing == [], f"Missing host-configurable MkDocs settings: {missing}"
    assert "czgitlab.llnl.gov" not in text


def test_active_documentation_has_no_repository_host_lock_in() -> None:
    offenders: list[str] = []
    for path in DOCS.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        if "czgitlab.llnl.gov" in text:
            offenders.append(path.relative_to(ROOT).as_posix())
    assert offenders == [], f"Host-locked active documentation: {offenders}"


def test_docs_builds_opt_out_of_migration_notices_and_keep_strict_checks() -> None:
    notices = {"NO_MKDOCS_2_WARNING": "1", "DISABLE_MKDOCS_2_WARNING": "true"}
    matrix = ROOT / "engineering" / "qualification" / "qualification-matrix.json"
    checks = json.loads(matrix.read_text(encoding="utf-8"))["profiles"]["docs"]["checks"]
    build = next(check for check in checks if check["id"] == "mkdocs-strict")
    assert "--strict" in build["command"]
    assert build["env"] == notices
    assert {"mkdocs", "ase", "spglib", "scipy"} <= set(build["requires_modules"])
    install = 'python -m pip install -e ".[docs,science]"'
    assert install in (ROOT / "docs/install.md").read_text(encoding="utf-8")
    assert install in (ROOT / "environments/README.md").read_text(encoding="utf-8")
    requirements = ROOT / "engineering/ci/requirements-docs-py311.txt"
    assert "-e .[docs,science]" in requirements.read_text(encoding="utf-8").splitlines()

    gitlab = GITLAB_CI.read_text(encoding="utf-8")
    jobs = [
        gitlab.split("\ndocs:mkdocs:\n", 1)[1].split("\n\n", 1)[0],
        gitlab.split("\npages:\n", 1)[1].split("\n\n", 1)[0],
    ]
    for job in jobs:
        assert "-m mkdocs build --strict" in job
        for key, value in notices.items():
            assert f'{key}: "{value}"' in job


def test_github_pages_workflow_reuses_strict_sphinx_review_build() -> None:
    pages = GITHUB_PAGES.read_text(encoding="utf-8")
    sphinx = GITHUB_PAGES.with_name("sphinx-check.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch:" in pages
    assert "uses: ./.github/workflows/sphinx-check.yml" in pages
    assert "workflow_call:" in sphinx
    for workflow in (pages, sphinx):
        assert "contents: read" in workflow
        assert "actions/deploy-pages" not in workflow
        assert "pages: write" not in workflow
        assert "id-token: write" not in workflow
    for step in (
        "sphinx -j 1 -n -W --keep-going",
        "add_sphinx_redirects.py",
        "check_sphinx_links.py",
        "check_sphinx_examples.py",
        "actions/upload-artifact",
    ):
        assert step in sphinx
    assert "path: ${{ runner.temp }}/calm-review/calm/" in sphinx


def test_gitlab_pages_job_supplies_host_metadata_and_public_directory() -> None:
    text = GITLAB_CI.read_text(encoding="utf-8")
    pages_job = re.search(r"(?ms)^pages:\n(?P<body>.*?)(?=^[^ #\n][^\n]*:\n|\Z)", text)
    assert pages_job is not None
    body = pages_job.group("body")

    assert "pages: true" in body
    assert 'test -n "${CI_PAGES_URL:-}"' in body
    assert "CI_PAGES_URL" in body
    assert "$CALM_CI_PYTHON -m mkdocs build --strict --site-dir public" in body
    assert "- public" in body
    assert 'if: \'$CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH\'' in body

    for variable in ("CALM_REPO_URL", "CALM_REPO_NAME", "CALM_EDIT_URI"):
        assert f"{variable}:" in text
