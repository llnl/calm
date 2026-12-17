"""P02 exact search occurrence, including the detached construction boundary."""

from __future__ import annotations

from contextlib import closing
from copy import deepcopy
import json
import shutil
import sqlite3
import subprocess
import sys
import zlib

import numpy as np

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.exceptions import ProjectPersistenceError, UnsupportedOperationError
from calm.project.storage import codecs, compact


@pytest.fixture(scope="module")
def searches():
    a = calm.generate_surfaces(
        calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    b = calm.generate_surfaces(
        calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_bottom="O", termination_shift=1)
    return tuple(
        calm.search_interfaces(
            a,
            b,
            max_principal_strain=0.15,
            max_supercell_index=12,
            max_atoms=1000,
            max_candidates=cap,
            mismatch_weight=weight,
        )
        for cap, weight in ((500, 0.5), (24, 0.8))
    )


def test_decode_preserves_explicit_build_prohibition(searches):
    # Current enumeration yields only buildable members. Exercise the stored
    # negative state without introducing a new rule into the search algorithm.
    original = searches[0][-1]
    record = codecs.encode_candidate(
        original,
        surface_a_content_id="snapshot:v1:" + "a" * 64,
        surface_b_content_id="snapshot:v1:" + "b" * 64,
    )
    recipe = record.payload["recipe"]
    recipe.update(buildable=False, buildability_reason="Unavailable termination")
    surfaces = original.surface_a, original.surface_b
    restored = codecs.decode_candidate(record, surfaces)
    assert restored.occurrence_id == original.occurrence_id
    assert not restored.buildable
    with pytest.raises(UnsupportedOperationError, match="Unavailable termination"):
        restored.build()
    malformed = deepcopy(record)
    malformed.payload["recipe"]["buildable"] = 1
    with pytest.raises(ValueError, match="buildability"):
        codecs.decode_candidate(malformed, surfaces)


@pytest.fixture(scope="module")
def study(tmp_path_factory, searches):
    root = tmp_path_factory.mktemp("compact")
    with calm.open_project(root) as project:
        for name, result in zip(("full", "capped"), searches, strict=True):
            project.save(result, name=name)
        project.save(searches[0].surface_a, name="source")
    return root


def test_shared_content_keeps_distinct_ranks_and_occurrences(study, searches):
    full, capped = searches
    assert capped.truncated and capped.n_admitted == len(full) == 60
    by_id = {c.scientific_id: i for i, c in enumerate(full)}
    i, j = next(
        (by_id[c.scientific_id], j)
        for j, c in enumerate(capped)
        if full[by_id[c.scientific_id]].rank != c.rank
    )
    with calm.open_project(study) as project:
        project._store.check_integrity()
        first = project._load_candidate("full", ordinal=i)
        second = project._load_candidate("capped", ordinal=j)
        for name, result in zip(("full", "capped"), searches, strict=True):
            loaded = project.load(name)
            assert loaded.verify_identity()
            assert loaded.truncated == result.truncated
            assert loaded.n_admitted == result.n_admitted
            assert [(c.scientific_id, c.occurrence_id, c.origin) for c in loaded] == [
                (c.scientific_id, c.occurrence_id, c.origin) for c in result
            ]
        with pytest.raises(IndexError, match="24 retained"):
            project._load_candidate("capped", ordinal=24)
        for invalid in (-1, True, 0.5):
            with pytest.raises(ValueError, match="ordinal"):
                project._load_candidate("full", ordinal=invalid)
        with pytest.raises(TypeError, match="not an interface search"):
            project._load_candidate("source", ordinal=0)
        with pytest.raises(KeyError):
            project._load_candidate("missing", ordinal=0)
    assert first.scientific_id == second.scientific_id
    assert first.occurrence_id != second.occurrence_id
    assert first.rank != second.rank
    assert first.to_dict() == full[i].to_dict()
    assert second.to_dict() == capped[j].to_dict()
    with closing(sqlite3.connect(study / "calm.sqlite")) as db:
        counts = dict(
            db.execute("SELECT kind,count(*) FROM snapshot_blocks GROUP BY kind")
        )
        assert counts["recipe"] == 60
        assert counts["surfaces"] == 1
        assert db.execute("SELECT count(*) FROM candidate_occurrences").fetchone() == (
            84,
        )
        assert db.execute(
            "SELECT count(*) FROM snapshots WHERE kind='surface'"
        ).fetchone() == (2,)


def test_reopen_one_member_build_after_close(tmp_path, searches):
    wide = calm.search_interfaces(
        searches[0].surface_a,
        searches[0].surface_b,
        max_principal_strain=0.15,
        max_supercell_index=20,
        max_atoms=1500,
        max_candidates=1000,
    )
    assert len(wide) == 429 and not wide[428].is_pareto
    with calm.open_project(tmp_path) as project:
        project.save(searches[1], name="small")
        project.save(wide, name="wide")
    path = tmp_path / "calm.sqlite"
    before = path.read_bytes()
    child = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import json, sys, calm
from unittest.mock import patch
from calm.project.storage import compact, codecs
from ase.calculators.calculator import Calculator
with (
    patch('calm.interface.search.find_prototypes', side_effect=AssertionError('matching')),
    patch.object(Calculator, '__init__', side_effect=AssertionError('calculator')),
    patch.object(codecs, 'decode_candidate', wraps=codecs.decode_candidate) as decode,
    patch.object(compact, '_chunk', wraps=compact._chunk) as chunks,
    patch.object(codecs, 'decode_search_result', side_effect=AssertionError('full load')),
):
    with calm.open_project(sys.argv[1]) as project:
        c = project._load_candidate('wide', ordinal=428)
    assert decode.call_count == 1 and chunks.call_count == 1
    assert chunks.call_args.args[2] == 'retained' and chunks.call_args.args[-1] == 3
    built = c.build(gap=2.4, periodic_gap=2.4, translation=(0.25,0.5))
    atoms = built.to_ase()
    print(json.dumps([c.scientific_id,c.occurrence_id,c.supercell_a.tolist(),c.supercell_b.tolist(),
                      c.rotation_a.tolist(),c.rotation_b.tolist(),atoms.numbers.tolist(),
                      atoms.cell.array.tolist(),atoms.positions.tolist(),atoms.pbc.tolist(),
                      built.translation,built.gap,built.periodic_gap]))
""",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert path.read_bytes() == before
    c = wide[428]
    built = c.build(gap=2.4, periodic_gap=2.4, translation=(0.25, 0.5))
    atoms = built.to_ase()
    assert json.loads(child.stdout) == [
        c.scientific_id,
        c.occurrence_id,
        c.supercell_a.tolist(),
        c.supercell_b.tolist(),
        c.rotation_a.tolist(),
        c.rotation_b.tolist(),
        atoms.numbers.tolist(),
        atoms.cell.array.tolist(),
        atoms.positions.tolist(),
        atoms.pbc.tolist(),
        [0.25, 0.5],
        2.4,
        2.4,
    ]
    normal = np.cross(*atoms.cell.array[:2])
    normal /= np.linalg.norm(normal)
    z = atoms.positions @ normal
    a, b = z[built.side_a_indices], z[built.side_b_indices]
    np.testing.assert_allclose(
        [b.min() - a.max(), atoms.cell.array[2] @ normal - b.max() + a.min()],
        [2.4, 2.4],
        rtol=0,
        atol=1e-10,
    )
    # Full validation must still reject a broken earlier chunk. Local reads
    # of ordinal 428 should only resolve the last retained page.
    with closing(sqlite3.connect(path)) as db, db:
        raw = db.execute(
            "SELECT payload FROM snapshots JOIN names USING(content_id) WHERE name='wide'"
        ).fetchone()[0]
        search = json.loads(zlib.decompress(raw))[1]
        refs = search["identity_payload"]["retained_candidate_ids"][
            "__calm_identity_tuple_v1__"
        ]["chunks"]
        db.execute(
            "UPDATE snapshot_blocks SET data=x'00' WHERE digest=?",
            (bytes.fromhex(refs[0][0]),),
        )
    with calm.open_project(tmp_path) as project:
        assert (
            project._load_candidate("wide", ordinal=428).occurrence_id
            == c.occurrence_id
        )
        with pytest.raises(ProjectPersistenceError):
            project._load_candidate("wide", ordinal=0)
        with pytest.raises(ProjectPersistenceError):
            project.load("wide")


@pytest.mark.parametrize(
    "damage",
    ["edge", "header", "binding", "redirect", "projection", "recipe", "rechecksum"],
)
def test_changed_membership_is_rejected(study, tmp_path, damage):
    path = tmp_path / "calm.sqlite"
    shutil.copyfile(study / "calm.sqlite", path)
    with closing(sqlite3.connect(path)) as db, db:
        root, collection, cid = db.execute(
            """SELECT n.content_id,e.dependency_id,m.dependency_id FROM names n
            JOIN snapshot_edges e ON e.owner_id=n.content_id AND e.role='candidate_collection'
            JOIN snapshot_edges m ON m.owner_id=e.dependency_id AND m.ordinal=0
            WHERE name='full'"""
        ).fetchone()
        if damage == "edge":
            db.execute(
                "UPDATE snapshot_edges SET dependency_id=? WHERE owner_id=? AND ordinal=1",
                (cid, collection),
            )
        elif damage == "header":
            db.execute(
                "UPDATE snapshots SET payload=x'00' WHERE content_id=?", (collection,)
            )
        elif damage == "binding":
            db.execute("DELETE FROM search_bindings WHERE name='full'")
        elif damage == "redirect":
            db.execute("UPDATE names SET content_id=? WHERE name='full'", (cid,))
        elif damage == "projection":
            db.execute(
                "UPDATE candidate_occurrences SET strain=1 WHERE content_id=?", (cid,)
            )
        elif damage == "recipe":
            db.execute("UPDATE snapshot_blocks SET version=999 WHERE kind='recipe'")
        else:
            raw = db.execute(
                "SELECT payload FROM snapshots WHERE content_id=?", (root,)
            ).fetchone()[0]
            header = json.loads(zlib.decompress(raw))
            refs = header[1]["identity_payload"]["retained_candidate_ids"][
                "__calm_identity_tuple_v1__"
            ]["chunks"]
            key = bytes.fromhex(refs[0][0])
            data = db.execute(
                "SELECT data FROM snapshot_blocks WHERE digest=?", (key,)
            ).fetchone()[0]
            ids = json.loads(zlib.decompress(data))
            ids[-1] = ids[0]
            raw = compact._bytes(ids)
            replacement = compact._key("population", raw)
            db.execute(
                "INSERT INTO snapshot_blocks VALUES (?,?,?,?)",
                (replacement, "population", 1, zlib.compress(raw)),
            )
            refs[0] = [
                replacement.hex(),
                compact._bound_key(root, "retained", 0, len(ids), replacement),
            ]
            db.execute(
                "UPDATE snapshots SET payload=? WHERE content_id=?",
                (zlib.compress(compact._bytes(header)), root),
            )
    with calm.open_project(tmp_path) as project:
        with pytest.raises((ProjectPersistenceError, TypeError)):
            project._load_candidate("full", ordinal=0)
        with pytest.raises(ProjectPersistenceError):
            project.load("full")


def test_failed_commit_discards_complete_graph_and_name(tmp_path, searches):
    from sqlalchemy import event

    def reject_commit(conn):
        assert (
            conn.exec_driver_sql("SELECT count(*) FROM search_bindings").scalar_one()
            == 2
        )
        raise RuntimeError("commit interrupted")

    with calm.open_project(tmp_path) as project:
        project.save(searches[0], name="before")
        tables = project._store.tables

        def counts():
            with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db:
                return [
                    db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                    for table in tables
                ]

        original = counts()
        event.listen(project._store._engine, "commit", reject_commit)
        with pytest.raises(ProjectPersistenceError, match="commit interrupted"):
            project.save(searches[1], name="later")
    with calm.open_project(tmp_path) as reopened:
        assert reopened.names() == ("before",)
        assert counts() == original
        assert (
            reopened._load_candidate("before", ordinal=0).occurrence_id
            == searches[0][0].occurrence_id
        )


def test_identical_recompression_can_be_named_again(tmp_path, searches, monkeypatch):
    compress = zlib.compress
    with calm.open_project(tmp_path) as project:
        project.save(searches[1], name="first")
        monkeypatch.setattr(zlib, "compress", lambda data: compress(data, 1))
        project.save(searches[1], name="copy")
        assert (
            project._load_candidate("copy", ordinal=0).occurrence_id
            == searches[1][0].occurrence_id
        )


@pytest.mark.parametrize("schema", ["calm.snapshot_project.v1", "calm.snapshot_project.v2", "unknown.schema"])
def test_incompatible_databases_are_left_intact(tmp_path, schema):
    with calm.open_project(tmp_path):
        pass
    path = tmp_path / "calm.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE schema_info SET schema_id=?", (schema,))
    before = path.read_bytes()
    with pytest.raises(ProjectPersistenceError, match="Unsupported snapshot schema"):
        calm.open_project(tmp_path)
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


def test_unbuildable_occurrence_stays_selected(tmp_path, searches, monkeypatch):
    encode = codecs.encode_candidate

    def retained_status(candidate, **sources):
        record = encode(candidate, **sources)
        if candidate.origin["ordinal"] == 1:
            record.payload["recipe"].update(
                buildable=False, buildability_reason="Unavailable termination"
            )
        return record

    with monkeypatch.context() as context:
        context.setattr(codecs, "encode_candidate", retained_status)
        with calm.open_project(tmp_path) as project:
            project.save(searches[1], name="limited")
    with calm.open_project(tmp_path) as project:
        member = project._load_candidate("limited", ordinal=1)
        assert not project.load("limited")[1].buildable
    assert member.occurrence_id == searches[1][1].occurrence_id
    with pytest.raises(UnsupportedOperationError, match="Unavailable termination"):
        member.build()


def test_competing_writer_cannot_publish_partial_evidence(tmp_path, searches):
    from calm.project.storage.store import open_snapshot_store
    from calm.project.snapshot_project import SnapshotProject

    with calm.open_project(tmp_path) as project:
        project.save(searches[0], name="original")
    path = tmp_path / "calm.sqlite"
    with SnapshotProject(
        open_snapshot_store(path, busy_timeout_ms=25), tmp_path
    ) as other:
        with closing(sqlite3.connect(path)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            with pytest.raises(ProjectPersistenceError, match="locked"):
                other.save(searches[1], name="blocked")
            assert other.names() == ("original",)
            writer.rollback()
        other.save(searches[1], name="after")
    with calm.open_project(tmp_path) as project:
        assert project.names() == ("after", "original")
        assert project.load("after").scientific_id == searches[1].scientific_id


def test_failed_publication_after_first_candidate_batch(
    tmp_path, searches, monkeypatch
):
    from calm.project.storage import compact

    with calm.open_project(tmp_path) as project:
        project.save(searches[0].surface_a, name="before")
        original = project.names()

        def invalid_parent(*args):
            conn = args[0]
            assert (
                conn.exec_driver_sql(
                    "SELECT count(*) FROM candidate_occurrences"
                ).scalar_one()
                == 24
            )
            raise ValueError("invalid population")

        monkeypatch.setattr(compact, "encode_parent", invalid_parent)
        with pytest.raises(ValueError, match="invalid population"):
            project.save(searches[1], name="invalid")
    with calm.open_project(tmp_path) as project:
        assert project.names() == original
        with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db:
            for table in (
                "snapshot_blocks",
                "candidate_occurrences",
                "search_bindings",
            ):
                assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)


@pytest.mark.parametrize("mode", ["empty", "wal"])
def test_reject_unrecognized_file_without_initializing_or_creating_sidecars(
    tmp_path, mode
):
    path = tmp_path / "calm.sqlite"
    path.touch()
    if mode == "wal":
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE foreign_data(value)")
    before = path.read_bytes()
    with pytest.raises(ProjectPersistenceError):
        calm.open_project(tmp_path)
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


def test_signed_layers_survive_build_and_replay(tmp_path):
    from ase import Atoms

    def side(symbols, top, bottom):
        source = Atoms(symbols, pbc=True, cell=[3, 5, 6], scaled_positions=[
            [.17, .41, .09], [.72, .34, .43], [.51, .86, .73],
        ])
        return calm.generate_surfaces(source, miller=(0, 0, 1), layers=2, vacuum=6).one(
            termination_top=top, termination_bottom=bottom,
        )

    a = side("LiON", "Li", "O")
    b = side("MgFC", "Mg", "F")
    search = calm.search_interfaces(a, b, max_supercell_index=1, max_principal_strain=.001)
    selected = search[0]
    built = selected.build(gap=2, translation=(.3, .5))

    def verify(interface):
        atoms = interface.to_ase()
        assert atoms.pbc.all() and len(atoms) == 12
        # Start at .43 and walk toward +z through .73 then 1.09.
        # Each slab spans 1.66 * 6 Å. Both contacts add 2 Å.
        relative = np.array([0., 1.8, 3.96, 6., 7.8, 9.96])
        for indices, labels, base in (
            (interface.side_a_indices, ["O", "N", "Li"], 0.),
            (interface.side_b_indices, ["F", "C", "Mg"], 11.96),
        ):
            slab = atoms[indices]
            order = np.argsort(slab.positions[:, 2])
            assert list(slab.symbols[order]) == labels * 2
            np.testing.assert_allclose(slab.positions[order, 2], base + relative, atol=2e-9, rtol=0)
        assert atoms.cell[2, 2] == pytest.approx(23.92, abs=2e-9, rel=0)

    verify(built)
    with calm.open_project(tmp_path) as project:
        project.save(built, name="ordered")
    with calm.open_project(tmp_path, read_only=True) as project:
        verify(project.load("ordered"))
