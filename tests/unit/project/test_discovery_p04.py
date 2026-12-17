"""P04 discovery through public inventories after closing and reopening."""

from __future__ import annotations

from contextlib import closing
import sqlite3
import subprocess
import sys

import pytest

pytest.importorskip("sqlalchemy")
import calm
from calm.exceptions import ProjectPersistenceError
from calm.project.storage import codecs, compact


def surface(element="cu"):
    return calm.generate_surfaces(
        calm.tutorial_structure(element), miller=(1, 0, 0), layers=2
    ).one()


def search(a, b, limit=4):
    return calm.search_interfaces(
        a,
        b,
        max_supercell_index=2,
        max_candidates=limit,
        max_principal_strain=0.1,
        surface_symmetry_mode="identity_only",
    )


@pytest.fixture(scope="module")
def pair():
    a, b = surface(), surface("ni")
    short, full = search(a, b, 3), search(a, b, 4)
    assert len(short) == 3 and len(full) == 4
    return short, full


def test_empty_lazy_and_errors(tmp_path, monkeypatch):
    with calm.open_project(tmp_path) as p:
        summary = p.summary()
        assert summary["attempts"] == summary["campaign_runs"] == {}
        for kind in (
            "materials",
            "surfaces",
            "searches",
            "candidates",
            "structures",
            "results",
            "datasets",
            "campaigns",
        ):
            assert summary[kind] == 0
            view = getattr(p, kind)()
            assert view.count() == 0 and not view.page().has_more
        with pytest.raises(ValueError, match="visibility"):
            p.materials(visibility="missing")
        with pytest.raises(ValueError, match="miller"):
            p.surfaces(miller=(1, 2))
        with pytest.raises(ValueError, match="stage"):
            p.structures(stage="missing")
        for invalid in ({"limit": False}, {"limit": 0}, {"limit": 201}, {"offset": -1}):
            with pytest.raises(ValueError):
                view.page(**invalid)
        with pytest.raises(KeyError):
            p.searches(study="absent").count()
        with monkeypatch.context() as patch:
            patch.setattr(p._store, "_reader", lambda: pytest.fail("eager read"))
            lazy = p.materials()
            assert "materials" in repr(lazy)
    for operation in (lazy.count, lazy.page, p.summary):
        with pytest.raises(ProjectPersistenceError, match="closed"):
            operation()


def test_reopen_discover_unnamed_inputs_and_detach_without_replay(
    tmp_path, pair, monkeypatch
):
    _, full = pair
    with calm.open_project(tmp_path) as p:
        p.save(full, name="Cu-Ni")
        p.save(full, name="alias")
        p.save(full[1].build(), name="interface")
    before = (tmp_path / "calm.sqlite").read_bytes()

    def forbidden(*args, **kwargs):
        pytest.fail("reconstructed a population while browsing")

    with calm.open_project(tmp_path, read_only=True) as p:
        with monkeypatch.context() as patch:
            patch.setattr(codecs, "decode_stored_record", forbidden)
            patch.setattr(compact, "restore", forbidden)
            summary = p.summary()
            assert summary["materials"] == summary["surfaces"] == 2
            assert (
                summary["names"] == 3
                and summary["searches"] == summary["structures"] == 1
            )
            assert summary["candidate_occurrences"] == 4
            assert p.materials(visibility="named").count() == 0
            materials = p.materials(visibility="unnamed").page()
            (copper,) = [m for m in materials if m.details["formula"] == "Cu"]
            (face,) = p.surfaces(
                material=copper,
                miller=(1, 0, 0),
                termination_top="Cu",
                termination_bottom="Cu",
            ).page()
            assert face.details["termination_shift"] == full.surface_a.termination_shift
            assert p.surfaces(material=copper, miller=(0, 0, 1)).count() == 0
            (matched,) = p.searches(surface=face, visibility="named").page()
            assert matched.names == ("Cu-Ni", "alias")
            assert (
                matched.details["formula_a"] == "Cu"
                and matched.details["formula_b"] == "Ni"
            )
            assert matched.details["n_retained"] == 4
            assert matched.details["n_admitted"] == full.n_admitted
            (built,) = p.structures(surface=face, stage="built").page()
            assert built.names == ("interface",)
            assert p.structures(stage="relaxed").count() == 0
            view = p.candidates(search=matched)
            page = view.page(offset=1, limit=2)
            assert page.has_more and [r.ordinal for r in page] == [1, 2]
            assert not view.page(offset=3).has_more
            assert view.page(offset=20).to_rows() == ()
        assert p.history(page[0]) == ()
        assert (
            p.lineage(built).root_content_id == p.lineage("interface").root_content_id
        )
        selected = p.load(page[0])
        saved = p.load(built)
        unnamed = p.load(face)
    assert selected.occurrence_id == full[1].occurrence_id
    assert selected.build().scientific_id == saved.scientific_id
    assert unnamed.scientific_id == full.surface_a.scientific_id
    assert "Cu" in repr(materials) and page.to_rows()[0]["ordinal"] == 1
    assert (tmp_path / "calm.sqlite").read_bytes() == before


def test_grouped_occurrences_aliases_and_dataframe(tmp_path, pair, monkeypatch):
    short, full = pair
    with calm.open_project(tmp_path) as p:
        for name, result in (("a", short), ("b", full), ("alias", full)):
            p.save(result, name=name)
        summary = p.summary()
        assert summary["candidates"] == 4 and summary["candidate_occurrences"] == 7
        assert p.candidates(occurrences=True).count() == 7
        grouped = p.candidates()
        assert grouped.count() == 4
        entry = next(
            row for row in grouped.page() if row.scientific_id == full[1].scientific_id
        )
        assert entry.variants == 2 and "rank" not in entry.details
        with pytest.raises(ValueError, match="expand"):
            p.load(entry)
        options = grouped.expand(entry).page()
        assert len(options) == 2
        assert {row.details["search_names"] for row in options} == {
            ("a",),
            ("alias", "b"),
        }
        assert {p.load(row).occurrence_id for row in options} == {
            full[1].occurrence_id,
            short[1].occurrence_id,
        }
        with pytest.raises(TypeError):
            p.candidates(rank=1)
        with pytest.raises(TypeError, match="expected"):
            p.candidates(search="a", study="a").count()
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "pandas", None)
        with pytest.raises(ImportError, match="pandas"):
            options.to_dataframe()
    pytest.importorskip("pandas")
    frame = options.to_dataframe()
    assert list(frame.occurrence_id) == [
        row["occurrence_id"] for row in options.to_rows()
    ]


def test_stale_inventory_preserves_selected_snapshot(tmp_path, pair):
    short, full = pair
    with calm.open_project(tmp_path) as writer:
        writer.save(short, name="first")
        with calm.open_project(tmp_path, read_only=True) as reader:
            view = reader.candidates(search="first")
            entry = view.page(limit=1)[0]
            writer.save(full, name="added")
            with pytest.raises(ProjectPersistenceError, match="Stale"):
                view.page(offset=1)
            with pytest.raises(ProjectPersistenceError, match="Stale"):
                view.count()
            assert reader.load(entry).occurrence_id == short[0].occurrence_id
            assert reader.searches().count() == 2


def test_study_uses_only_campaign_closure_and_committed_outputs(tmp_path, pair):
    short, full = pair
    with calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as p:
        for name, source in (("one", short), ("two", full)):
            case = calm.CampaignCase(
                name, source.surface_a, source.surface_b, initial_search=source
            )
            settings = calm.CampaignSettings(
                ("build",),
                build_selection=calm.CampaignBuildSelection("top", n=1, by="score"),
            )
            campaign = p.create_campaign(name=name, cases=(case,), settings=settings)
            assert campaign.run().status == "completed"
        with p._record():
            with pytest.raises(ValueError):
                calm.relax_interface(full[1].build(), potential=p.potential, steps=-1)
            raw = calm.evaluate_energy(full[1].build(), potential=p.potential)
        p.create_dataset(
            "samples", (raw,), settings=calm.DatasetSettings("calm.raw_energy.v1")
        )
    with calm.open_project(tmp_path, read_only=True) as p:
        assert p.summary()["campaign_runs"] == {"completed": 2}
        assert p.summary()["attempts"]["failed"] == 1
        assert {r.names for r in p.campaigns().page()} == {("one",), ("two",)}
        assert p.materials(study="one").count() == 2
        assert p.structures(study="one").count() == 1
        assert p.candidates(study="one").count() == 3
        assert p.candidates(study="two").count() == 4
        assert p.results(study="one").count() == 0
        (result,) = p.results().page()
        assert result.details["status"] == "completed"
        assert p.load(result).total_energy_eV == raw.total_energy_eV
        (dataset,) = p.datasets().page()
        assert dataset.details["members"] == len(p.load(dataset).members) == 1
        (search_entry,) = p.searches(study="one").page()
        assert not search_entry.names
        assert search_entry.details["studies"] == ("one",)
        candidates = p.candidates()
        group = next(
            row
            for row in candidates.page()
            if row.scientific_id == short[1].scientific_id
        )
        expanded = candidates.expand(group).page()
        assert len(expanded) == 2
        assert {r["studies"] for r in expanded.to_rows()} == {("one",), ("two",)}
        for row in expanded:
            (study,) = row.details["studies"]
            assert study in row.label
            result = {"one": short, "two": full}[study]
            assert p.load(row).occurrence_id == result[row.ordinal].occurrence_id
        item = p.candidates(search=search_entry).page(offset=1, limit=1)[0]
        assert p.load(item).occurrence_id == short[1].occurrence_id


@pytest.mark.parametrize("damage", ["delete", "swap", "redirect", "wrong_kind"])
def test_damaged_membership_and_redirected_names(tmp_path, pair, damage):
    with calm.open_project(tmp_path) as p:
        p.save(pair[0], name="a")
        p.save(pair[1], name="b")
        entry = p.candidates(search="a").page()[0]
    with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db, db:
        owner = db.execute("""SELECT dependency_id FROM snapshot_edges JOIN names ON owner_id=content_id
                            WHERE name='a' AND role='candidate_collection'""").fetchone()[
            0
        ]
        if damage == "delete":
            db.execute(
                "DELETE FROM snapshot_edges WHERE owner_id=? AND ordinal=0", (owner,)
            )
        elif damage == "wrong_kind":
            db.execute(
                "UPDATE snapshots SET kind='material' WHERE content_id=?",
                (entry.content_id,),
            )
        elif damage == "swap":
            db.execute(
                "UPDATE snapshot_edges SET dependency_id=(SELECT dependency_id FROM snapshot_edges WHERE owner_id=? AND ordinal=1) WHERE owner_id=? AND ordinal=0",
                (owner, owner),
            )
        else:
            db.execute(
                "UPDATE names SET content_id=(SELECT content_id FROM names WHERE name='b') WHERE name='a'"
            )
    with calm.open_project(tmp_path, read_only=True) as reader:
        with pytest.raises(ProjectPersistenceError):
            reader.candidates(search="a").page(limit=1)
        if damage in ("delete", "wrong_kind"):
            with pytest.raises(ProjectPersistenceError):
                reader.candidates(search="a").count()
        for method in (reader.load, reader.history, reader.lineage):
            with pytest.raises(ProjectPersistenceError):
                method(entry)


def test_fresh_process_detaches_exact_nonfirst_member(tmp_path, pair):
    with calm.open_project(tmp_path) as p:
        p.save(pair[1], name="search")
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys, calm
from calm.project.storage import codecs
from ase.calculators.emt import EMT
def forbidden(*a,**kw):
    raise AssertionError('unexpected calculator or population decoding')
EMT.__init__ = codecs.decode_search_result = codecs.decode_candidate_collection = forbidden
with calm.open_project(sys.argv[1],read_only=True) as p:
    selected = p.candidates(search="search").page(offset=2,limit=1)[0]
    candidate = p.load(selected)
assert candidate.occurrence_id==sys.argv[2]
assert candidate.build().scientific_id==sys.argv[3]
""",
            str(tmp_path),
            pair[1][2].occurrence_id,
            pair[1][2].build().scientific_id,
        ],
        check=True,
        timeout=30,
    )


def test_two_terminations_keep_both_contact_labels_and_shift(tmp_path):
    faces = calm.generate_surfaces(
        calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
    )
    with calm.open_project(tmp_path) as p:
        p.save(faces, name="orientations")
        p.save(faces[0].material, name="oxide")
    with calm.open_project(tmp_path, read_only=True) as p:
        entries = p.surfaces(material="oxide", miller=(1, 0, 0)).page()
        assert len(entries) == len({entry.label for entry in entries}) == 2
        assert {entry.details["termination_shift"] for entry in entries} == {0, 1}
        for face in faces:
            (selected,) = p.surfaces(
                material="oxide",
                termination_top=face.termination_top,
                termination_bottom=face.termination_bottom,
            ).page()
            assert p.load(selected).scientific_id == face.scientific_id


def test_other_project_cannot_redirect_selected_ordinal(tmp_path, pair):
    with calm.open_project(tmp_path / "one") as p:
        p.save(pair[0], name="pair")
        entry = p.candidates(search="pair").page(offset=1)[0]
    with calm.open_project(tmp_path / "two") as other:
        other.save(pair[1], name="pair")
        for operation in (other.load, other.lineage, other.history):
            with pytest.raises(ProjectPersistenceError, match="search"):
                operation(entry)
