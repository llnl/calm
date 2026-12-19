"""Public project paths must identify exactly one local database."""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest

import calm

pytest.importorskip("sqlalchemy")


@pytest.mark.parametrize("prefix", ["ordinary", "Cu Ω # + %3F", "Cu?"])
def test_distinct_project_paths_round_trip(tmp_path, prefix):
    paths = [tmp_path / f"{prefix}{suffix}" for suffix in ("trial", "replicate")]
    materials = [calm.Material.from_ase(calm.tutorial_structure(symbol)) for symbol in ("cu", "ni")]
    for directory, material in zip(paths, materials):
        with calm.open_project(directory) as project:
            project.save(material, name="bulk")
        assert (directory / "calm.sqlite").is_file()
    assert set(tmp_path.iterdir()) == set(paths)

    for directory, material in zip(paths, materials):
        for read_only in (True, False):
            with calm.open_project(directory, read_only=read_only) as project:
                assert project.names() == ("bulk",)
                assert project.load("bulk").scientific_id == material.scientific_id
        with closing(sqlite3.connect(directory / "calm.sqlite")) as connection:
            assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
            assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize("invalid", ["a\0b", "a\udcffb"])
def test_unrepresentable_project_name_creates_nothing(tmp_path, invalid):
    with pytest.raises(ValueError):
        calm.open_project(tmp_path / "new" / invalid)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("link", ["symbolic", "hard"])
def test_linked_database_cannot_alias_another_project(tmp_path, link):
    original = tmp_path / "original"
    with calm.open_project(original) as project:
        project.save(calm.Material.from_ase(calm.tutorial_structure("cu")), name="bulk")
    source = original / "calm.sqlite"
    before = source.read_bytes()
    alias = tmp_path / "alias"
    alias.mkdir()
    database = alias / "calm.sqlite"
    if link == "symbolic":
        database.symlink_to(source)
    else:
        database.hardlink_to(source)
    for read_only in (False, True):
        with pytest.raises(calm.ProjectPersistenceError, match="linked"):
            with calm.open_project(alias, read_only=read_only):
                pass
    assert source.read_bytes() == before


@pytest.mark.parametrize("relative", ["child", "new/group/child"])
def test_nested_creation_does_not_change_parent(tmp_path, relative):
    directory = tmp_path / "parent"
    material = calm.Material.from_ase(calm.tutorial_structure("cu"))
    with calm.open_project(directory) as parent:
        parent.save(material, name="bulk")
        history = parent.history()
    database = directory / "calm.sqlite"
    before = database.read_bytes()
    contents = set(directory.iterdir())
    with pytest.raises(ValueError, match="outside the CALM project"):
        with calm.open_project(directory / relative):
            pass
    assert set(directory.iterdir()) == contents
    assert database.read_bytes() == before
    with calm.open_project(tmp_path / "parent-sibling") as sibling:
        assert sibling.names() == ()
    for read_only in (True, False):
        with calm.open_project(directory, read_only=read_only) as parent:
            assert parent.history() == history
            assert parent.load("bulk").scientific_id == material.scientific_id
