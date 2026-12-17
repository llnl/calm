"""Regression cases for the disposable P01 comparisons."""

from __future__ import annotations

from contextlib import closing
from hashlib import sha256
from itertools import islice
import json
import sqlite3
from unittest.mock import Mock, patch
import zlib

import pytest

import calm
from benchmarks.project_storage import evidence as chunks
from benchmarks.project_storage.candidates import qualify_blocks
from benchmarks.project_storage.layouts import (
    LAYOUTS,
    Reader,
    Writer,
    connect_readonly,
    flat_reference,
    initialize,
    membership_digest,
)
from benchmarks.project_storage.measure import (
    audit,
    footprint,
    queries,
    replay,
    stream_graph,
)
from benchmarks.project_storage.populations import generate, seed_project, verify
from benchmarks.project_storage.studies import check_replay, probe
from benchmarks.project_storage.workload import (
    evidence,
    expected,
    geometry,
    prepare,
    searches,
)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    pytest.importorskip("sqlalchemy")
    root = tmp_path_factory.mktemp("p01")
    results = dict(islice(searches(), 2))
    with calm.open_project(root / "production.calm") as project:
        for name, search in results.items():
            project.save(search, name=name)
        flat_reference(project, root)
    for layout in LAYOUTS:
        replay(root, layout, batch_size=7)
    return root, results


def different_ranks(results):
    base = {
        candidate.scientific_id: (i, candidate)
        for i, candidate in enumerate(results["tutorial-12"].candidates)
    }
    for j, other in enumerate(results["reranked-12"].candidates):
        i, original = base[other.scientific_id]
        if original.rank != other.rank and not original.is_pareto:
            assert original.occurrence_id != other.occurrence_id
            return (i, original), (j, other)
    pytest.fail("Expected a reranked, non-Pareto match")


@pytest.mark.parametrize("layout", LAYOUTS)
def test_search_membership_and_detached_build(study, layout):
    root, results = study
    original, reranked = different_ranks(results)
    oracle = {name: expected(search) for name, search in results.items()}
    assert oracle["reranked-12"]["truncated"]
    with patch(
        "calm.interface.search.find_prototypes",
        side_effect=AssertionError("Repeated search"),
    ):
        with closing(connect_readonly(root / f"{layout}.sqlite")) as db:
            reader = Reader(db, layout)
            a = reader.member("tutorial-12", original[0])
            b = reader.member("reranked-12", reranked[0])
            assert reader.candidates == 2
            assert reader.nodes == 10
            assert (reader.decompressed > 0) == (layout == "blocks")
            if layout != "snapshot":
                assert db.execute(
                    "SELECT count(DISTINCT recipe) FROM occurrences"
                ).fetchone() == (60,)
            assert queries(db, layout, oracle, 1)["all_projections"]["count"] == 84
            audit(db, root / "control.calm" / "calm.sqlite", reader, oracle)
        for candidate, (_, reference) in ((a, original), (b, reranked)):
            assert evidence(candidate) == evidence(reference)
            assert geometry(candidate) == geometry(reference)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_wrong_search_edge_is_detected_even_for_same_intrinsic_id(study, layout):
    root, results = study
    (i, _), (j, _) = different_ranks(results)
    with (
        closing(connect_readonly(root / f"{layout}.sqlite")) as source,
        closing(sqlite3.connect(":memory:")) as db,
    ):
        source.backup(db)

        def collection(name):
            return db.execute(
                "SELECT dependency_id FROM snapshot_edges JOIN names ON owner_id=content_id "
                "WHERE name=? AND role='candidate_collection'",
                (name,),
            ).fetchone()[0]

        db.execute(
            "UPDATE snapshot_edges SET dependency_id=(SELECT dependency_id FROM snapshot_edges "
            "WHERE owner_id=? AND role='candidate' AND ordinal=?) "
            "WHERE owner_id=? AND role='candidate' AND ordinal=?",
            (collection("reranked-12"), j, collection("tutorial-12"), i),
        )
        reader = Reader(db, layout)
        with pytest.raises(ValueError, match="another search"):
            reader.member("tutorial-12", i)
        with pytest.raises(ValueError, match="fingerprint"):
            reader.decode(collection("tutorial-12"))


@pytest.mark.parametrize("layout", ["shared", "blocks"])
def test_corrupt_projection_rejected(study, layout):
    root, _ = study
    with (
        closing(connect_readonly(root / f"{layout}.sqlite")) as source,
        closing(sqlite3.connect(":memory:")) as db,
    ):
        source.backup(db)
        db.execute("UPDATE occurrences SET strain=2.0")
        with pytest.raises(ValueError, match="projection"):
            Reader(db, layout).member("tutorial-12", 0)


@pytest.fixture
def synthetic(tmp_path, study):
    root, _ = study
    return generate(tmp_path, root / "control.calm" / "calm.sqlite", 8, 4, 2, 42)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_failed_publish_leaves_no_records(tmp_path, synthetic, layout):
    path = tmp_path / "attempt.sqlite"
    with (
        closing(connect_readonly(tmp_path / "control.calm" / "calm.sqlite")) as source,
        closing(sqlite3.connect(path)) as db,
    ):
        initialize(db, source, layout)
        db.execute("""
            CREATE TRIGGER interrupt BEFORE INSERT ON names
            WHEN (SELECT count(*) FROM names)=1
            BEGIN SELECT RAISE(ABORT, 'second name failed'); END
        """)
        with pytest.raises(sqlite3.IntegrityError, match="second name failed"):
            with db:
                try:
                    stream_graph(source, Writer(db, layout), 1)
                except sqlite3.IntegrityError:
                    assert db.execute("SELECT count(*) FROM names").fetchone() == (1,)
                    if layout != "snapshot":
                        assert db.execute(
                            "SELECT count(*) FROM occurrences"
                        ).fetchone() == (8,)
                        assert db.execute(
                            "SELECT count(*) FROM parts WHERE kind='recipe'"
                        ).fetchone() == (6,)
                    raise
    with closing(connect_readonly(path)) as db:
        tables = ["names", "snapshots", "snapshot_edges", "population_chunks"]
        if layout != "snapshot":
            tables.extend(["parts", "occurrences"])
        for table in tables:
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_streamed_replay_reuses_only_exact_parts_across_batches(
    tmp_path, synthetic, layout
):
    assert synthetic["unique_recipes"] == 6
    with patch("benchmarks.project_storage.layouts.sha256") as digest:
        # Force unrelated recipes, surfaces and witnesses into one digest bucket.
        digest.return_value.digest.return_value = b"x" * 32
        stats = replay(tmp_path, layout, batch_size=1)
    assert stats["max_batch_rows"] == 1
    assert stats["batches"] == 16
    assert stats["memberships"] == 8
    if layout != "snapshot":
        assert stats["parts"] == dict(recipe=6, surfaces=1)
    assert stats["population_chunks"] == (8 if layout == "snapshot" else 6)
    assert verify(tmp_path, layout, synthetic)["equal_payloads"]


def test_oversized_records_are_written_alone(tmp_path, synthetic):
    with patch("benchmarks.project_storage.measure.BATCH_BYTES", 1):
        stats = replay(tmp_path, "shared", batch_size=128)
    assert stats["max_batch_rows"] == 1
    assert stats["max_batch_payload_bytes"] > 1
    assert verify(tmp_path, "shared", synthetic)["candidates"] == 8


def test_stress_verification_detects_late_corruption(tmp_path, synthetic):
    replay(tmp_path, "blocks", batch_size=2)
    with closing(sqlite3.connect(tmp_path / "blocks.sqlite")) as db, db:
        db.execute(
            "UPDATE occurrences SET rank=999 WHERE rowid=(SELECT max(rowid) FROM occurrences)"
        )
    with pytest.raises(ValueError, match="projection"):
        verify(tmp_path, "blocks", synthetic)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_streamed_size_report_matches_sqlite_accounting(study, layout):
    root, _ = study
    path = root / f"{layout}.sqlite"
    stats = footprint(path)
    with closing(connect_readonly(path)) as db:
        assert stats["pages_by_object_bytes"] == dict(
            db.execute("SELECT name,sum(pgsize) FROM dbstat GROUP BY name")
        )
        expected_bytes = dict(
            db.execute(
                "SELECT kind,sum(length(CAST(payload AS BLOB))) FROM snapshots GROUP BY kind"
            )
        )
        expected_bytes["population_chunks"] = db.execute(
            "SELECT sum(length(data)) FROM population_chunks"
        ).fetchone()[0]
        if layout != "snapshot":
            expected_bytes.update(
                db.execute("SELECT kind,sum(length(data)) FROM parts GROUP BY kind")
            )
            assert stats["parts"] == dict(
                db.execute("SELECT kind,count(*) FROM parts GROUP BY kind")
            )
        assert stats["payload_bytes"] == expected_bytes
        (page_size,) = db.execute("PRAGMA page_size").fetchone()
        assert (
            sum(stats["pages_by_object_bytes"].values())
            + page_size * stats["free_pages"]
            == stats["file_bytes"]
        )


def test_pilot_refuses_existing_studies(tmp_path):
    existing = tmp_path / "control.calm"
    existing.mkdir()
    marker = existing / "calm.sqlite"
    marker.write_bytes(b"leave intact")
    with pytest.raises(FileExistsError):
        prepare(tmp_path, reduced=True)
    assert marker.read_bytes() == b"leave intact"
    with pytest.raises(ValueError):
        replay(tmp_path, "unknown")
    with pytest.raises(ValueError):
        replay(tmp_path, "shared", batch_size=0)
    assert list(tmp_path.iterdir()) == [existing]


def test_changed_binary_rotation_rejected_even_with_valid_compression(study):
    root, _ = study
    with (
        closing(connect_readonly(root / "blocks.sqlite")) as source,
        closing(sqlite3.connect(":memory:")) as db,
    ):
        source.backup(db)
        key, blob = db.execute(
            "SELECT id,data FROM parts WHERE kind='recipe' LIMIT 1"
        ).fetchone()
        raw = bytearray(zlib.decompress(blob))
        raw[6] ^= 1
        db.execute("UPDATE parts SET data=? WHERE id=?", (zlib.compress(raw), key))
        (cid,) = db.execute(
            "SELECT content_id FROM occurrences WHERE recipe=? LIMIT 1", (key,)
        ).fetchone()
        with pytest.raises(ValueError, match="fingerprint"):
            Reader(db, "blocks").decode(cid)


@pytest.fixture(params=LAYOUTS)
def sliced(tmp_path, study, request):
    root, _ = study
    layout = request.param
    fixture = generate(
        tmp_path, root / "control.calm" / "calm.sqlite", 258, 129, 17, 42
    )
    replay(tmp_path, layout, batch_size=4)
    assert verify(tmp_path, layout, fixture)["candidates"] == 258
    with closing(sqlite3.connect(tmp_path / f"{layout}.sqlite")) as db:
        reader = Reader(db, layout)
        owners = [
            cid for (cid,) in db.execute("SELECT content_id FROM names ORDER BY name")
        ]
        yield reader, owners


def read_header(reader, cid):
    (raw,) = reader.db.execute(
        "SELECT payload FROM snapshots WHERE content_id=?", (cid,)
    ).fetchone()
    return json.loads(reader.unpack(raw))


def replace_header(reader, cid, header):
    data = json.dumps(header, separators=(",", ":"), sort_keys=True)
    if reader.layout == "blocks":
        data = zlib.compress(data.encode())
    reader.db.execute("UPDATE snapshots SET payload=? WHERE content_id=?", (data, cid))


def test_rewritten_manifest_with_consistent_local_checksums(study):
    root, results = study
    name = "tutorial-12"
    with (
        closing(connect_readonly(root / "blocks.sqlite")) as source,
        closing(sqlite3.connect(":memory:")) as db,
    ):
        source.backup(db)
        reader = Reader(db, "blocks")
        with pytest.raises(ValueError, match="read transaction"):
            membership_digest(db, name, 0)
        db.execute("BEGIN")
        trusted = membership_digest(db, name, 0)
        original = reader.member(name, 0, trusted_digest=trusted)
        assert evidence(original) == evidence(results[name].candidates[0])
        assert reader.candidates == 1
        (cid,) = db.execute(
            "SELECT content_id FROM names WHERE name=?", (name,)
        ).fetchone()
        header = read_header(reader, cid)
        manifest = header["identity_payload"]["retained_candidate_ids"][chunks.TUPLE]
        ids = reader.read_population_chunk(cid, "retained", 0)
        ids[-1] = ids[0]
        data = zlib.compress(json.dumps(ids, separators=(",", ":")).encode())
        digest = sha256(data).digest()
        part = chunks.store_chunk(db, "blocks", data, digest)
        manifest["chunks"][0] = [
            part,
            chunks.checksum(cid, "retained", 0, len(ids), digest),
        ]
        replace_header(reader, cid, header)
        # The selected ID still agrees with the rewritten page and its checksum.
        assert reader.member_reference(name, 0)[2] == original.scientific_id
        with pytest.raises(ValueError, match="Changed search"):
            reader.member(name, 0, trusted_digest=trusted)
        assert reader.candidates == 1


def test_membership_digest_binds_collection_and_only_selected_edges(sliced):
    reader, (cid, _) = sliced
    db = reader.db
    db.execute("BEGIN")
    name = "synthetic-000000"
    trusted = membership_digest(db, name, 128)
    assert trusted != membership_digest(db, name, 127)
    (collection,) = db.execute(
        "SELECT dependency_id FROM snapshot_edges WHERE owner_id=? AND role='candidate_collection'",
        (cid,),
    ).fetchone()
    db.execute(
        "DELETE FROM snapshot_edges WHERE owner_id=? AND role='candidate' AND ordinal=127",
        (collection,),
    )
    assert membership_digest(db, name, 128) == trusted
    db.execute(
        "DELETE FROM snapshot_edges WHERE owner_id=? AND role='candidate' AND ordinal=128",
        (collection,),
    )
    with pytest.raises(ValueError, match="Changed search"):
        reader.member(name, 128, trusted_digest=trusted)
    db.rollback()
    db.execute("BEGIN")
    replace_header(reader, collection, {})
    with pytest.raises(ValueError, match="Changed search"):
        reader.member(name, 128, trusted_digest=trusted)
    assert reader.candidates == reader.nodes == 0


def test_independent_chunk_read_and_corruption(sliced):
    reader, (cid, _) = sliced
    header = read_header(reader, cid)
    typed = header["identity_payload"]["admitted_population_witness"][chunks.TUPLE]
    corrupt, _ = typed["chunks"][1]
    reader.db.execute(
        "UPDATE population_chunks SET data=zeroblob(length(data)) WHERE id=?",
        (corrupt,),
    )
    statements = []
    reader.db.set_trace_callback(statements.append)
    batch = reader.read_population_chunk(cid, "typed", 0)
    assert [item["rank"] for item in batch] == list(range(128))
    assert len([q for q in statements if "FROM population_chunks" in q]) == 1
    assert reader.nodes == reader.candidates == 0
    assert reader.read_population_chunk(cid, "admitted", 1)[0]["rank"] == 128
    with pytest.raises(ValueError, match="checksum"):
        reader.read_population_chunk(cid, "typed", 1)
    with pytest.raises(ValueError, match="checksum"):
        reader.decode(cid)
    for invalid in (-1, 2, True):
        with pytest.raises(IndexError):
            reader.read_population_chunk(cid, "typed", invalid)


def test_chunk_checksum_binds_owner_field_and_position(sliced):
    reader, (cid, other) = sliced
    header = read_header(reader, cid)
    admitted = header["population_witness"]
    for replacement in (
        read_header(reader, other)["population_witness"]["chunks"][0],
        header["identity_payload"]["admitted_population_witness"][chunks.TUPLE][
            "chunks"
        ][0],
        admitted["chunks"][1],
    ):
        admitted["chunks"][0] = replacement
        replace_header(reader, cid, header)
        with pytest.raises(ValueError, match="checksum"):
            reader.read_population_chunk(cid, "admitted", 0)


def test_missing_chunk_and_invalid_manifest(sliced):
    reader, (cid, _) = sliced
    header = read_header(reader, cid)
    manifest = header["population_witness"]
    last, _ = manifest["chunks"][-1]
    reader.db.execute("DELETE FROM population_chunks WHERE id=?", (last,))
    with pytest.raises(ValueError, match="Missing population chunk"):
        reader.read_population_chunk(cid, "admitted", 1)
    for key, bad in (
        ("count", 130),
        ("width", 128.0),
        ("version", True),
        ("chunks", []),
    ):
        saved = manifest[key]
        manifest[key] = bad
        replace_header(reader, cid, header)
        with pytest.raises(ValueError, match="manifest"):
            reader.read_population_chunk(cid, "admitted", 0)
        manifest[key] = saved


@pytest.mark.parametrize("layout", LAYOUTS)
def test_capped_search_preserves_admitted_and_retained_evidence(study, layout):
    root, _ = study
    with (
        closing(connect_readonly(root / "control.calm" / "calm.sqlite")) as source,
        closing(connect_readonly(root / f"{layout}.sqlite")) as db,
    ):
        reader = Reader(db, layout)
        (cid,) = db.execute(
            "SELECT content_id FROM names WHERE name='reranked-12'"
        ).fetchone()
        original = read_header(Reader(source, "snapshot"), cid)
        identity = original["identity_payload"]
        assert original["n_admitted"] == 60 and original["member_count"] == 24
        assert (
            reader.read_population_chunk(cid, "typed", 0)
            == identity["admitted_population_witness"][chunks.TUPLE]
        )
        assert (
            reader.read_population_chunk(cid, "retained", 0)
            == identity["retained_candidate_ids"][chunks.TUPLE]
        )
        (collection,) = db.execute(
            "SELECT dependency_id FROM snapshot_edges WHERE owner_id=? AND role='candidate_collection'",
            (cid,),
        ).fetchone()
        assert (
            reader.read_population_chunk(collection, "collection", 0)
            == original["population_witness"]
        )
        assert reader.candidates == 0


def test_incremental_parser_handles_split_tokens_and_empty_witnesses():
    from io import BytesIO

    values = [{"name": 'A"\\β', "score": -3.5e-10}, {"rank": 0}]
    for witness in ([], values, values * 64, values * 65):
        raw = json.dumps(
            {"nested": {"data": witness}, "number": 2e32},
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode()
        stream = chunks.CanonicalInput(BytesIO(raw).read)
        with patch.object(chunks, "READ_BYTES", 3):
            header = stream.header(
                {("nested", "data"): "items"}, lambda field, batches: list(batches)
            )
        assert header["number"] == 2e32
        assert header["nested"]["data"] == [
            witness[i : i + 128] for i in range(0, len(witness), 128)
        ]


def test_chunk_digest_collision_never_merges_distinct_bytes():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(chunks.SCHEMA)
        digest = b"x" * 32
        a = chunks.store_chunk(db, "shared", b"[1]", digest)
        b = chunks.store_chunk(db, "shared", b"[2]", digest)
        assert a != b
        assert chunks.store_chunk(db, "shared", b"[1]", digest) == a


def test_partial_source_without_blobopen(study):
    root, _ = study
    with closing(connect_readonly(root / "control.calm" / "calm.sqlite")) as db:
        rowid, data = db.execute(
            "SELECT rowid,payload FROM snapshots WHERE kind='interface_search_result' LIMIT 1"
        ).fetchone()

        class LegacyConnection:
            execute = db.execute

        with chunks.source_bytes(LegacyConnection(), rowid) as read:
            assert read(127) + read(len(data)) == data.encode()
            assert read(1) == b""


@pytest.fixture(scope="module")
def mixed_source(tmp_path_factory):
    pytest.importorskip("sqlalchemy")
    return seed_project(tmp_path_factory.mktemp("orientations"), mixed=True)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_mixed_study_checks_memberships_and_rechecks_changed_bytes(
    tmp_path, mixed_source, layout
):
    # A partial third cycle gives the first orientation an extra search.
    fixture = generate(tmp_path, mixed_source, 132, 12, 3, 42)
    assert fixture["materials"] == 2
    assert fixture["surfaces"] == 6
    assert fixture["unique_recipes"] == 114
    assert len({tuple(map(tuple, o["millers"])) for o in fixture["orientations"]}) == 5
    replay(tmp_path, layout, batch_size=7)
    result = probe(tmp_path, layout, fixture, 3)
    assert result["orientation_rows"] == 24
    assert result["reverse_rows"] == 2
    assert result["unique_ids"] == 114
    for key in ("first_page", "last_page", "random_member"):
        assert result[key]["n"] == 3
    first = check_replay(tmp_path, layout, fixture, None)
    assert not first["reused"]
    assert first["audit"] == dict(
        snapshot_edges=435, names=11, candidates=132, equal_payloads=True
    )
    assert check_replay(tmp_path, layout, fixture, first)["reused"]
    with closing(sqlite3.connect(tmp_path / f"{layout}.sqlite")) as db, db:
        db.execute("UPDATE names SET name='changed' WHERE name='synthetic-000000'")
    with pytest.raises(ValueError, match="Changed names row"):
        check_replay(tmp_path, layout, fixture, first)


def test_screening_overlap_spans_multiple_searches(tmp_path, study):
    source = study[0] / "control.calm" / "calm.sqlite"
    fixture = generate(tmp_path, source, 120, 10, 9, 42)
    replay(tmp_path, "shared")
    result = probe(tmp_path, "shared", fixture, 3)
    assert result["reverse_rows"] == 10
    assert result["unique_ids"] == 21
    assert "orientation_rows" not in result


def test_direct_reference_checks_only_selected_retained_chunk(sliced):
    reader, (owner, _) = sliced
    identity = read_header(reader, owner)["identity_payload"]
    retained = identity["retained_candidate_ids"][chunks.TUPLE]
    first_id, _ = retained["chunks"][0]
    reader.db.execute(
        "UPDATE population_chunks SET data=zeroblob(length(data)) WHERE id=?",
        (first_id,),
    )
    statements = []
    reader.db.set_trace_callback(statements.append)
    cid, _, sid = reader.member_reference("synthetic-000000", 128)
    assert sum("FROM population_chunks" in sql for sql in statements) == 1
    assert reader.candidates == reader.nodes == 0
    with pytest.raises(ValueError, match="checksum"):
        reader.member_reference("synthetic-000000", 127)
    reader.db.execute(
        "UPDATE snapshots SET scientific_id=? WHERE content_id=?", (sid + "-wrong", cid)
    )
    with pytest.raises(ValueError, match="retained search membership"):
        reader.member_reference("synthetic-000000", 128)
    for bad in (-1, True, 0.5):
        with pytest.raises(ValueError, match="ordinal"):
            reader.member_reference("synthetic-000000", bad)


@pytest.mark.parametrize("overlap", [0, 9, 10])
def test_block_study_preserves_every_projection_and_rewritten_record(
    tmp_path, mixed_source, overlap
):
    fixture = generate(tmp_path, mixed_source, 110, 10, overlap, 42)
    replay(tmp_path, "blocks", batch_size=11)
    stats = qualify_blocks(tmp_path, fixture, 3)
    assert stats["export"]["rows"] == 110
    counts = stats["rewrite"]["counts"]
    assert counts["occurrences"] == 110 and counts["names"] == 11
    assert counts["snapshot_edges"] == 369
    assert sum(stats["multiplicities"].values()) == 110 - 6 * overlap
    assert sum(k * v for k, v in stats["multiplicities"].items()) == 110
    assert stats["membership"]["n"] == stats["strain"]["n"] == 3
    assert stats["membership"]["decompressed_per_read"] > 0
    assert 0 < stats["strain"]["rows"] <= 110
    assert not list(tmp_path.glob("exports-*"))


def test_export_detects_changed_rank_and_removes_temporary_files(tmp_path, synthetic):
    replay(tmp_path, "blocks")
    with closing(sqlite3.connect(tmp_path / "blocks.sqlite")) as db, db:
        db.execute("UPDATE occurrences SET rank=999 WHERE rowid=1")
    with pytest.raises(ValueError, match="Changed export"):
        qualify_blocks(tmp_path, synthetic, 1)
    assert not list(tmp_path.glob("exports-*"))


def test_trial_log_survives_interruption_and_refuses_overwrite(
    tmp_path, study, monkeypatch
):
    from benchmarks.project_storage import __main__ as cli

    log = tmp_path / "trials.jsonl"
    monkeypatch.setattr(
        "sys.argv",
        [
            "benchmarks.project_storage",
            "--populations",
            "8",
            "--width",
            "4",
            "--overlap",
            "2",
            "--samples",
            "1",
            "--trials",
            "2",
            "--study-checks",
            "--layout",
            "blocks",
            "--trial-log",
            str(log),
        ],
    )
    source = study[0] / "control.calm" / "calm.sqlite"
    monkeypatch.setattr(cli, "seed_project", lambda root, mixed: source)
    monkeypatch.setattr(cli, "subprocess", Mock(check_output=Mock(return_value="test")))

    def run(operation, *args):
        if operation is replay:
            assert args[1] == "blocks"
            if log.stat().st_size:
                raise InterruptedError("second trial")
        return dict(result=operation(*args))

    monkeypatch.setattr(cli, "fresh", run)
    with pytest.raises(InterruptedError, match="second trial"):
        cli.main()
    saved = log.read_bytes()
    record = json.loads(saved)
    assert record["trial"] == 1 and record["layout"] == "blocks"
    assert record["measurements"]["audit"]["result"]["audit"]["equal_payloads"]
    assert record["measurements"]["candidate_checks"]["result"]["export"]["rows"] == 8
    with pytest.raises(FileExistsError):
        cli.main()
    assert log.read_bytes() == saved
