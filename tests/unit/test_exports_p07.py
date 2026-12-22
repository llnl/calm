"""Ordering, portability and rollback of optional user exports."""

import csv
from hashlib import sha256
import json

import numpy as np
import pytest
from ase.io import read

import calm


def _read_json_companion(path):
    text = path.read_text(encoding="utf-8")
    document = json.loads(text)
    assert text == json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    return document["members"]


@pytest.fixture(scope="module")
def pair():
    a, b = [
        calm.generate_surfaces(
            calm.tutorial_structure(el), miller=(1, 0, 0), layers=2
        ).one()
        for el in ("cu", "ni")
    ]
    candidate = calm.search_interfaces(
        a, b, max_supercell_index=1, max_principal_strain=0.1
    )[0]
    return (
        candidate.build(gap=1.6),
        candidate.build(gap=2.0, periodic_gap=1.7, translation=(0.1, 0.2)),
    )


@pytest.mark.parametrize("tracking", [False, True])
def test_poscar_mapping_and_batch_order(tmp_path, pair, tracking):
    pytest.importorskip("sqlalchemy")
    a, b = pair
    path = tmp_path / "project"
    with calm.open_project(path) as p:
        p.save(a, name="one")
        track = p if tracking else None
        single = tmp_path / "POSCAR"
        assert calm.export(a, single, track_in=track) == (single,)
        out = tmp_path / "out"
        paths = calm.export([b, a, b], out, metadata="json", track_in=track)
        assert paths == tuple(
            out / name
            for name in (
                "000000.POSCAR",
                "000001.POSCAR",
                "000002.POSCAR",
                "metadata.json",
            )
        )
        assert set(paths) == set(out.iterdir())
        entries = _read_json_companion(paths[-1])
        for index, (record, member, file) in enumerate(
            zip(entries, (b, a, b), paths[:-1], strict=True)
        ):
            assert (
                record["index"] == index
                and record["scientific_id"] == member.scientific_id
            )
            assert record["occurrence_id"] == member.candidate.occurrence_id
            assert record["settings"]["gap"] == member.gap
            assert record["sha256"] == sha256(file.read_bytes()).hexdigest()
            source = member.to_ase()
            atoms = read(file, format="vasp")
            order = record["output_to_source"]
            assert sorted(order) == list(range(len(source)))
            assert (
                [source[i].symbol for i in order]
                == sorted(source.get_chemical_symbols())
                == atoms.get_chemical_symbols()
            )
            np.testing.assert_allclose(
                source.positions[order], atoms.positions, atol=1e-13, rtol=0
            )
            np.testing.assert_allclose(source.cell, atoms.cell, atol=1e-13, rtol=0)
        assert p.summary()["structures"] == 1
        assert p.names() == ("one",)
    assert {f.name for f in path.iterdir()} == {"calm.sqlite"}
    with calm.open_project(path, read_only=True) as p:
        assert len(p.history("one")) == (2 if tracking else 0)
        if tracking:
            event = p.history()[-1]
            assert event["operation"] == "export"
            assert event["inputs"][0]["ordinal"] == 1
            assert [f["path"] for f in event["files"]] == [f.name for f in paths[:-1]]
            assert "output_to_source" not in event["files"][0]
            assert (
                event["companions"][0]["sha256"]
                == sha256(paths[-1].read_bytes()).hexdigest()
            )
        with pytest.raises(calm.ProjectPersistenceError, match="read-only"):
            calm.export(a, tmp_path / "blocked", track_in=p)
        assert not (tmp_path / "blocked").exists()


@pytest.mark.parametrize("fmt", ["json", "yaml"])
@pytest.mark.parametrize("per_member", [False, True])
def test_companions_are_opt_in_and_preserve_order(tmp_path, fmt, per_member):
    faces = calm.generate_surfaces(
        calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
    )
    original = [surface.to_ase() for surface in faces]
    paths = calm.export(
        faces[::-1], tmp_path / "batch", metadata=fmt, per_member=per_member
    )
    assert len(paths) == (4 if per_member else 3)
    rows = []
    for i, path in enumerate(paths[2:]):
        assert path.suffix == "." + fmt
        if per_member:
            assert path.name == paths[i].name + "." + fmt
        if fmt == "json":
            rows.extend(_read_json_companion(path))
        else:
            doc = path.read_text().splitlines()
            assert doc[:3] == ["---", 'schema: "calm.export.v1"', "members:"]
            rows.extend(json.loads(line.removeprefix("  - ")) for line in doc[3:])
    assert [r["termination_top"] for r in rows] == ["Li₂", "O"]
    assert [r["index"] for r in rows] == [0, 1]
    for surface, source in zip(faces, original, strict=True):
        assert source == surface.to_ase()
        assert not source.has("calm:export_order")
    plain = tmp_path / "plain"
    assert len(calm.export(faces, plain)) == len(list(plain.iterdir())) == 2


def test_csv_and_headless_plot_with_tracking(tmp_path, pair):
    pytest.importorskip("sqlalchemy")
    Figure = pytest.importorskip("matplotlib.figure").Figure
    fig = Figure()
    axis = fig.subplots()
    axis.scatter([item.gap for item in pair], [item.area_A2 for item in pair])
    axis.set(xlabel="Gap (Å)", ylabel="Area (Å²)")
    with calm.open_project(tmp_path / "p") as p:
        for tracking in (False, True):
            track = p if tracking else None
            filename = tmp_path / f"plot-{tracking}.png"
            out, doc = calm.export(fig, filename, metadata="json", track_in=track)
            assert out == filename and out.read_bytes().startswith(b"\x89PNG")
            assert _read_json_companion(doc)[0]["axes"][0]["x"] == "Gap (Å)"
            table = tmp_path / f"table-{tracking}.csv"
            (out,) = calm.export(
                [item.characterize() for item in pair], table, track_in=track
            )
            with out.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            assert [float(r["gap_A"]) for r in rows] == [1.6, 2.0]
            assert (
                json.loads(rows[0]["composition"])
                == pair[0].characterize()["composition"]
            )
        assert [row["files"][0]["format"] for row in p.history()] == ["png", "csv"]
        assert p.summary()["structures"] == 0


def test_csv_companion_preserves_escaped_text(tmp_path):
    column = 'Gap "A"\n(Å)'
    _, doc = calm.export([{column: 1.5}], tmp_path / "gaps.csv", metadata="json")
    (member,) = _read_json_companion(doc)
    assert member["columns"] == [column]
    assert member["rows"] == 1


def test_no_partial_members_or_overwrites(tmp_path, pair, monkeypatch):
    pytest.importorskip("sqlalchemy")
    out = tmp_path / "batch"
    out.mkdir()
    existing = out / "000001.POSCAR"
    existing.write_bytes(b"preserve")
    with pytest.raises(FileExistsError):
        calm.export(pair, out, metadata="yaml")
    assert existing.read_bytes() == b"preserve" and list(out.iterdir()) == [existing]
    with pytest.raises(TypeError):
        calm.export([pair[0], pair[0].candidate], tmp_path / "invalid")
    assert not list((tmp_path / "invalid").iterdir())
    with pytest.raises(ValueError, match="different columns"):
        calm.export([{"a": 1}, {"b": 2}], tmp_path / "rows.csv")
    assert not (tmp_path / "rows.csv").exists()
    with calm.open_project(tmp_path / "project") as p:
        with pytest.raises(ValueError, match="outside"):
            calm.export(pair[0], p.path / "POSCAR")

        def fail(*args, **kwargs):
            raise RuntimeError("simulated tracking failure")

        monkeypatch.setattr(p._store, "write_snapshot", fail)
        with pytest.raises(RuntimeError, match="tracking"):
            calm.export(pair, tmp_path / "failed", metadata="json", track_in=p)
        assert not list((tmp_path / "failed").iterdir())
        assert not p.history()


def test_original_array_and_lightweight_tracking(tmp_path, monkeypatch):
    pytest.importorskip("sqlalchemy")
    source = calm.tutorial_structure("cu")
    source.new_array("calm:export_order", np.arange(len(source)) + 100)
    material = calm.Material.from_ase(source)
    _, doc = calm.export(material, tmp_path / "first", metadata="json")
    assert _read_json_companion(doc)[0]["output_to_source"] == list(range(len(source)))
    assert material.to_ase().arrays["calm:export_order"][0] == 100
    with calm.open_project(tmp_path / "p") as p:
        p.save(material, name="cu")
        original = type(source).new_array

        def reject_order(self, name, *args, **kwargs):
            if name.startswith("calm:export_order") and name != "calm:export_order":
                pytest.fail("tracking created a per-atom permutation")
            return original(self, name, *args, **kwargs)

        monkeypatch.setattr(type(source), "new_array", reject_order)
        calm.export([material, material], tmp_path / "batch", track_in=p)
        files = p.history("cu")[0]["files"]
        assert len(files) == 2 and all(
            "sha256" in row and "species" not in row for row in files
        )


def test_heterogeneous_csv_and_exact_selection_provenance(tmp_path, pair):
    pytest.importorskip("sqlalchemy")
    a, b = pair
    with calm.open_project(
        tmp_path / "study", potential=calm.Potential("ase", "EMT")
    ) as p:
        p.save(a, name="a")
        p.save(b, name="b")
        first, second = p.structures().order_by("gap_A").page()
        selection = p.create_selection("export-order", [second, first, second])
        objects = [p.load(r) for r in selection.page()]
        calm.export(objects, tmp_path / "batch", track_in=p)
        p.save(calm.evaluate_energy(a, potential=p.potential), name="energy")
        p.save(
            calm.relax_interface(b, potential=p.potential, steps=1), name="relaxation"
        )
        page = p.results().page()
        (table,) = calm.export(page, tmp_path / "all.csv")
        with table.open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        assert [r["content_id"] for r in rows] == [entry.content_id for entry in page]
        measured = next(r for r in rows if r["kind"] == "energy_result")
        assert measured["comparison_label"] and measured["unit"] == "eV"
        assert (
            next(r for r in rows if r["kind"] == "relaxation_result")[
                "comparison_label"
            ]
            == ""
        )
    with calm.open_project(tmp_path / "study", read_only=True) as p:
        (event,) = p.history("export-order")
        assert [r["selection_position"] for r in event["files"]] == [0, 1, 2]
        assert [r["scientific_id"] for r in event["files"]] == [
            b.scientific_id,
            a.scientific_id,
            b.scientific_id,
        ]
        assert all(r["selection_id"] == selection.content_id for r in event["files"])


def test_post_commit_interrupt_preserves_reported_files(tmp_path, pair, monkeypatch):
    pytest.importorskip("sqlalchemy")
    with calm.open_project(tmp_path / "p") as p:
        write = p._store.write_snapshot

        def interrupt(*args, **kwargs):
            write(*args, **kwargs)
            raise KeyboardInterrupt

        monkeypatch.setattr(p._store, "write_snapshot", interrupt)
        with pytest.raises(KeyboardInterrupt):
            calm.export(pair, tmp_path / "out", metadata="json", track_in=p)
        (event,) = p.history()
        for file in event["files"] + event["companions"]:
            assert (
                sha256((tmp_path / "out" / file["path"]).read_bytes()).hexdigest()
                == file["sha256"]
            )


@pytest.mark.parametrize("metadata", ["json", "yaml"])
@pytest.mark.parametrize("per_member", [False, True])
def test_verify_ordered_batch(tmp_path, pair, metadata, per_member):
    models = [pair[0], pair[1], pair[0]]
    calm.export(models, tmp_path, metadata=metadata, per_member=per_member)
    (tmp_path / "notes").write_text("unrelated")
    assert calm.verify_export(tmp_path, source=models)
    with pytest.raises(ValueError, match=r"index 1 .*000001.POSCAR"):
        calm.verify_export(tmp_path, source=[models[0], models[0], models[1]])
    member = tmp_path / "000001.POSCAR"
    extra = tmp_path / "000003.POSCAR"
    extra.write_bytes(member.read_bytes())
    with pytest.raises(ValueError, match="index 3"):
        calm.verify_export(tmp_path, source=models)
    extra.unlink()
    data = member.read_bytes()
    member.write_bytes(data + b"\n")
    with pytest.raises(ValueError, match="index 1 .*checksum"):
        calm.verify_export(tmp_path, source=models)
    member.unlink()
    with pytest.raises(ValueError, match="index 1 .*Missing"):
        calm.verify_export(tmp_path, source=models)


@pytest.mark.parametrize("field", ["path", "index", "species", "output_to_source", "occurrence_id"])
def test_batch_rejects_changed_evidence(tmp_path, pair, field):
    *_, path = calm.export(pair, tmp_path, metadata="json")
    doc = json.loads(path.read_text())
    doc["members"][1][field] = None
    path.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="index 1 .*000001.POSCAR"):
        calm.verify_export(tmp_path, source=pair)


@pytest.mark.parametrize("field", ["cell", "positions"])
def test_batch_checks_geometry_even_with_updated_checksum(tmp_path, pair, field):
    from ase.io import write

    _, path, companion = calm.export(pair, tmp_path, metadata="json")
    atoms = read(path, format="vasp")
    getattr(atoms, field)[0, 0] += 1e-7
    write(path, atoms, format="vasp")
    doc = json.loads(companion.read_text())
    doc["members"][1].update(sha256=sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size)
    companion.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match=f"index 1 .*000001.POSCAR.*{field}"):
        calm.verify_export(tmp_path, source=pair)


def test_batch_rejects_ambiguous_companions_and_duplicate_records(tmp_path, pair):
    first, _, shared = calm.export(pair, tmp_path, metadata="json")
    adjacent = tmp_path / f"{first.name}.json"
    adjacent.write_bytes(shared.read_bytes())
    with pytest.raises(ValueError, match="index 0 .*Ambiguous"):
        calm.verify_export(tmp_path, source=pair)
    adjacent.unlink()
    doc = json.loads(shared.read_text())
    doc["members"][1] = doc["members"][0]
    shared.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="index 1 .*000001.POSCAR"):
        calm.verify_export(tmp_path, source=pair)


@pytest.mark.parametrize("layout", ["single", "shared", "per-member"])
@pytest.mark.parametrize("metadata", ["json", "yaml"])
def test_poscar_permutation_requires_integer_sites(tmp_path, layout, metadata):
    from ase import Atoms

    atoms = Atoms("NiCu", cell=3.6 * np.eye(3), pbc=True, scaled_positions=[[0, 0, 0], [.5, .5, .5]])
    material = calm.Material.from_ase(atoms)
    index = 0 if layout == "single" else 1
    source = [material, material] if index else material
    destination = tmp_path if index else tmp_path / "POSCAR"
    paths = calm.export(source, destination, metadata=metadata, per_member=layout == "per-member")
    assert calm.verify_export(destination, source=source)
    companion = paths[-1]
    document = calm.read_export_metadata(companion)
    member = document["members"][-1]
    order = member["output_to_source"]
    assert order == [1, 0] and all(type(i) is int for i in order)
    assert np.asarray(atoms.symbols)[order].tolist() == member["species"] == ["Cu", "Ni"]
    vectors = np.arange(6).reshape(2, 3)
    np.testing.assert_array_equal(vectors[order], [[3, 4, 5], [0, 1, 2]])
    np.testing.assert_allclose(read(paths[index], format="vasp").positions, atoms.positions[order])
    for bad in ([True, False], [1., 0.], [1, False], [1, 1], [1], [0, 1], [1, 2], [1, 0, 2], "10", None):
        if bad is None:
            del member["output_to_source"]
        else:
            member["output_to_source"] = bad
        if metadata == "json":
            companion.write_text(json.dumps(document))
        else:
            companion.write_text('---\nschema: "calm.export.v1"\nmembers:\n' + "".join(
                "  - " + json.dumps(row) + "\n" for row in document["members"]
            ))
        with pytest.raises(ValueError, match="output_to_source") as error:
            calm.verify_export(destination, source=source)
        assert str(paths[index]) in str(error.value)
        assert f"index {index}" in str(error.value)
        if bad == [0, 1]:
            assert "expected site permutation" in str(error.value)


@pytest.mark.parametrize("filename", ["POSCAR@0", "POSCAR@2.vasp", "POSCAR@0.gz"])
@pytest.mark.parametrize("field", ["species", "positions"])
def test_poscar_verifies_literal_path_even_with_sibling(tmp_path, pair, filename, field):
    from ase.io import write

    model, other = pair
    path, meta = calm.export(model, tmp_path / filename, metadata="json")
    assert calm.verify_export(path, source=model)
    sibling, = calm.export(other, tmp_path / "POSCAR")
    assert calm.verify_export(path, source=model)
    sibling.unlink()
    calm.export(model, sibling)
    atoms = read(path, format="vasp", do_not_split_by_at_sign=True)
    if field == "species":
        atoms.numbers[0] = 78
    else:
        atoms.positions[0, 0] += .01
    write(path, atoms, format="vasp")
    with pytest.raises(ValueError, match="checksum"):
        calm.verify_export(path, source=model)
    doc = json.loads(meta.read_text())
    doc["members"][0].update(sha256=sha256(path.read_bytes()).hexdigest(), bytes=path.stat().st_size)
    meta.write_text(json.dumps(doc))
    with pytest.raises(ValueError, match=f"index 0 .*{filename}.*{field}"):
        calm.verify_export(path, source=model)
