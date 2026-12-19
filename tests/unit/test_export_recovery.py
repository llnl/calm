"""Abrupt death during public file publication must leave no success record."""

from hashlib import sha256
import json
import subprocess
import sys

import pytest

import calm

pytest.importorskip("sqlalchemy")


_CHILD = """
from pathlib import Path
import os
import sys
import calm
from calm.operations import files

root = Path(sys.argv[1])
count = int(sys.argv[2])
links = 0

def interrupt(frame, event, arg):
    global links
    if event == "c_return" and arg is os.link and frame.f_code.co_filename == files.__file__:
        links += 1
        if links == count:
            os._exit(78)

with calm.open_project(root / "project") as project:
    material = project.load("copper")
    calm.set_verbosity("progress")
    sys.setprofile(interrupt)
    if count == 1:
        calm.export(material, root / "out" / "POSCAR", metadata="json", track_in=project)
    else:
        calm.export([material] * 3, root / "out", metadata="json", track_in=project)
"""


@pytest.mark.parametrize("count", [1, 2])
def test_interrupted_publication_and_safe_retry(tmp_path, count):
    directory = tmp_path / "project"
    material = calm.Material.from_ase(calm.tutorial_structure("cu"))
    with calm.open_project(directory) as project:
        project.save(material, name="copper")
        before = project.history()

    out = tmp_path / "out"
    out.mkdir()
    unrelated = out / "notes.txt"
    unrelated.write_bytes(b"keep")
    process = subprocess.run(
        [sys.executable, "-c", _CHILD, str(tmp_path), str(count)],
        capture_output=True, text=True, timeout=45,
    )
    assert process.returncode == 78, process.stderr
    assert "Wrote" not in process.stderr
    visible = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
    expected = {"POSCAR"} if count == 1 else {"000000.POSCAR", "000001.POSCAR"}
    assert set(visible) == expected | {"notes.txt"}
    assert visible["notes.txt"] == b"keep"
    with calm.open_project(directory) as project:
        assert project.history() == before
        recovered = project.load("copper")
        assert recovered.scientific_id == material.scientific_id
        value = recovered if count == 1 else [recovered] * 3
        suffix = "POSCAR" if count == 1 else ""
        with pytest.raises(FileExistsError):
            calm.export(value, out / suffix, metadata="json", track_in=project)
        assert project.history() == before
        paths = calm.export(value, tmp_path / "retry" / suffix, metadata="json", track_in=project)
        assert len(project.history()) == len(before) + 1
    assert {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()} == visible
    members = json.loads(paths[-1].read_text())["members"]
    assert len(members) == (1 if count == 1 else 3)
    for item, path in zip(members, paths[:-1], strict=True):
        assert (item["path"], item["sha256"]) == (path.name, sha256(path.read_bytes()).hexdigest())
    with calm.open_project(directory, read_only=True) as reader:
        assert [entry["operation"] for entry in reader.history()] == ["export"]


def test_handled_interrupt_after_link_rolls_back(tmp_path, capsys):
    import os
    from calm.operations import files

    def stop(frame, event, arg):
        if event == "c_return" and arg is os.link and frame.f_code.co_filename == files.__file__:
            raise KeyboardInterrupt

    out = tmp_path / "out"
    out.mkdir()
    note = out / "notes"
    note.write_bytes(b"original")
    with calm.open_project(tmp_path / "project") as project:
        material = calm.Material.from_ase(calm.tutorial_structure("cu"))
        previous = sys.getprofile()
        try:
            with calm.verbosity("progress"), pytest.raises(KeyboardInterrupt):
                sys.setprofile(stop)
                calm.export(material, out / "POSCAR", metadata="json", track_in=project)
        finally:
            sys.setprofile(previous)
        assert not project.history()
    output = capsys.readouterr().err
    assert output.count("Export stopped") == 1 and "Wrote" not in output
    assert list(out.iterdir()) == [note]
    assert note.read_bytes() == b"original"
