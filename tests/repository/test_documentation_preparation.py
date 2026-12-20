"""The manual can be prepared without importing a renderer or running examples."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from engineering.documentation import api_reference_manifest, prepare, tutorial_snippets


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"


def test_prepared_manual_preserves_assets_and_expands_only_the_lessons(tmp_path):
    output = tmp_path / "manual"
    subprocess.run(
        [sys.executable, "-m", "engineering.documentation.prepare", str(output)],
        cwd=ROOT,
        check=True,
        timeout=60,
    )
    source_files = {
        p.relative_to(DOCS)
        for p in DOCS.rglob("*")
        if p.is_file()
        and not any(part.startswith(".") for part in p.relative_to(DOCS).parts)
    }
    assert {
        p.relative_to(output) for p in output.rglob("*") if p.is_file()
    } == source_files
    for path in source_files:
        if path.as_posix() in tutorial_snippets.LESSONS:
            continue
        if path.suffix == ".md":
            assert (output / path).read_text(encoding="utf-8") == (
                DOCS / path
            ).read_text(encoding="utf-8"), path
        else:
            assert (output / path).read_bytes() == (DOCS / path).read_bytes(), path

    for uri, lesson in tutorial_snippets.LESSONS.items():
        source = ROOT / tutorial_snippets.TUTORIALS["canonical_sources"][lesson]
        page = (output / uri).read_text(encoding="utf-8")
        assert "--8<--" not in page
        for code in tutorial_snippets.excerpts(
            lesson, source.read_text(encoding="utf-8")
        ).values():
            assert page.count(f"```python\n{code}\n```") == 1


@pytest.fixture
def sources(tmp_path, monkeypatch):
    shutil.copytree(DOCS, tmp_path / "docs")
    for path in tutorial_snippets.TUTORIALS["canonical_sources"].values():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, tmp_path / path)
    monkeypatch.setattr(prepare, "ROOT", tmp_path)
    monkeypatch.setattr(tutorial_snippets, "ROOT", tmp_path)
    return tmp_path


def test_missing_snapshots_and_edits_use_live_sources(sources, monkeypatch):
    contract = sources / "api.json"
    data = json.loads(api_reference_manifest.CONTRACT.read_text(encoding="utf-8"))
    entry = next(row for row in data["exports"] if row["name"] == "set_verbosity")
    entry["purpose"] = "Changed in the live contract."
    contract.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(api_reference_manifest, "CONTRACT", contract)
    shutil.rmtree(sources / "docs/reference/api")

    for lesson, path in tutorial_snippets.TUTORIALS["canonical_sources"].items():
        source = sources / path
        edited = source.read_text(encoding="utf-8").replace(
            "search = calm.search_interfaces(",
            f"search = calm.search_interfaces(  # {lesson}",
        )
        source.write_text(
            edited + '\nraise AssertionError("Example executed")\n', encoding="utf-8"
        )

    output = sources / "output"
    prepare.prepare(output)
    assert not (sources / "docs/reference/api").exists()
    assert len(list((output / "reference/api").glob("*.md"))) == 4
    utilities = output / "reference/api/exceptions-utilities.md"
    assert entry["purpose"] in utilities.read_text(encoding="utf-8")
    for uri, lesson in tutorial_snippets.LESSONS.items():
        assert f"  # {lesson}" in (output / uri).read_text(encoding="utf-8")
        assert "--8<--" in (sources / "docs" / uri).read_text(encoding="utf-8")


def test_broken_lesson_cannot_leave_partial_output(sources):
    script = sources / "examples/with_project/01_first_interface.py"
    text = script.read_text(encoding="utf-8").replace("    lif =", "    other =")
    script.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="first-interface-inputs: expected one 'lif'"):
        prepare.prepare(sources / "output")
    assert not (sources / "output").exists()


def test_reject_missing_page_and_unexpected_directive(sources):
    page = sources / "docs/index.md"
    page.write_text('--8<-- "unregistered"', encoding="utf-8")
    with pytest.raises(ValueError, match="index.md: unexpected tutorial excerpt"):
        prepare.prepared_pages()
    page.unlink()
    with pytest.raises(ValueError, match="index.md"):
        prepare.prepared_pages()


def test_preparation_never_overwrites_a_directory_or_nests_in_docs(sources):
    output = sources / "output"
    output.mkdir()
    marker = output / "keep"
    marker.write_text("untouched", encoding="utf-8")
    with pytest.raises(FileExistsError):
        prepare.prepare(output)
    assert marker.read_text(encoding="utf-8") == "untouched"
    with pytest.raises(ValueError, match="outside docs"):
        prepare.prepare(sources / "docs/generated")
