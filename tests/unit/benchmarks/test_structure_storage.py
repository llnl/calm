"""P01 Cu/Ni and final-state storage qualification."""

from contextlib import closing
import sqlite3
from unittest.mock import Mock

from ase import Atoms
import numpy as np
import pytest

from benchmarks.project_storage import structure_study as study
from benchmarks.project_storage.emt import prepare_control, verify_control
from benchmarks.project_storage.layouts import connect_readonly
from benchmarks.project_storage.populations import generate
from benchmarks.project_storage.structures import (
    INSERT,
    capture,
    initialize_states,
    pack,
    read_state,
    unpack,
)


@pytest.fixture
def atoms():
    pair = Atoms(
        "CuNi",
        positions=[[0, 0, 0], [0.5, 1, 2]],
        cell=[[2, 0, 0], [0.25, 2, 0], [0, 0, 4]],
        pbc=True,
    )
    pair.calc = Mock(side_effect=AssertionError("storage called calculator"))
    pair.calc.reset_mock()  # ASE calls set_atoms when attaching a calculator.
    return pair


@pytest.mark.parametrize("codec", ["raw", "labels", "zlib"])
@pytest.mark.parametrize(
    "present",
    [
        (),
        ("energy",),
        ("forces",),
        ("energy", "stress"),
        ("energy", "forces", "stress"),
    ],
)
def test_availability_and_exact_ase_conventions(atoms, codec, present):
    values = dict(
        energy=0.0,
        forces=np.array([[0.0, -1.0, 2.0], [3.0, 0.0, -4.0]]),
        stress=np.arange(6.0),
    )
    cache = {k: values[k] for k in present}
    state = capture(0, "test", atoms, [0, 1], results=cache)
    assert not atoms.calc.mock_calls
    atoms.positions[:] = 0
    values["forces"][:] = 0
    with closing(sqlite3.connect(":memory:")) as db:
        initialize_states(db, codec)
        db.execute(INSERT, pack(state, codec))
        actual = read_state(db, 0)
    assert actual == state
    assert actual.energy_eV == (0.0 if "energy" in present else None)
    assert actual.numbers == np.asarray([29, 28], "<u2").tobytes()
    assert actual.side_b == bytes([0, 1]) and actual.pbc == bytes([1, 1, 1])
    np.testing.assert_array_equal(
        np.frombuffer(actual.cell, "<f8").reshape(3, 3), atoms.cell.array
    )
    np.testing.assert_array_equal(
        np.frombuffer(actual.positions, "<f8"), [0, 0, 0, 0.5, 1, 2]
    )
    if "forces" in present:
        np.testing.assert_array_equal(
            np.frombuffer(actual.forces, "<f8"), [0, -1, 2, 3, 0, -4]
        )
    else:
        assert actual.forces is None
    if "stress" in present:
        np.testing.assert_array_equal(np.frombuffer(actual.stress, "<f8"), np.arange(6))
    else:
        assert actual.stress is None


@pytest.mark.parametrize(
    "cache",
    [
        {"energy": np.nan},
        {"forces": np.zeros((3, 2))},
        {"stress": np.zeros((3, 3))},
        {"stress": np.full(6, np.inf)},
    ],
)
def test_bad_property_refused(atoms, cache):
    with pytest.raises(ValueError):
        capture(0, "test", atoms, [0, 1], results=cache)


def test_field_corruption_and_wrong_binding(atoms):
    state = capture(
        0, "test", atoms, [0, 1], results={"energy": -1.5, "forces": np.ones((2, 3))}
    )
    row = list(pack(state, "zlib"))
    row[-2] = row[-3]
    with pytest.raises(ValueError, match="digest"):
        unpack(row, "zlib")
    row[-2] = b"broken"
    with pytest.raises(ValueError, match="Corrupt"):
        unpack(row, "zlib")
    row = list(pack(state, "raw"))
    row[2] = "wrong parent"
    with pytest.raises(ValueError, match="digest"):
        unpack(row, "raw")
    with pytest.raises(ValueError, match="size"):
        unpack(pack(state._replace(cell=b""), "raw"), "raw")


@pytest.fixture(scope="module")
def control(tmp_path_factory):
    pytest.importorskip("sqlalchemy")
    root = tmp_path_factory.mktemp("cu-ni-control")
    data = prepare_control(root)
    return root, data["states"]


def test_real_control_reopens_without_evaluation(control):
    root, states = control
    audit = verify_control(root, states)
    assert audit["admitted"] == 4 and audit["retained"] == 1
    assert states["limited"].status == "nonconverged"
    assert states["relaxed"].termination == "converged"
    single = states["single"]
    larger = states["repeat"]
    assert single.natoms == 20 and larger.natoms == 500
    assert larger.energy_eV / 25 == pytest.approx(single.energy_eV, rel=0, abs=2e-12)
    assert all(
        state.forces is not None and state.stress is not None
        for state in states.values()
    )


@pytest.fixture
def seed(tmp_path, control):
    root, states = control
    population = generate(tmp_path, root / "control.calm" / "calm.sqlite", 40, 4, 1, 42)
    return study.seed_states(tmp_path, states["repeat"], 40, 42), population


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("geometry", [0, 0, 0, 0, 0]),
        ("partial", [30, 20, 10, 0, 2]),
        ("blocks", [40, 40, 40, 0, 4]),
        ("labels", [40, 40, 40, 0, 4]),
        ("raw", [40, 40, 40, 0, 4]),
        ("mixed", [40, 40, 40, 40, 4]),
        ("mixed-labels", [40, 40, 40, 40, 4]),
    ],
)
def test_record_counts_and_candidate_edges(tmp_path, seed, case, expected):
    fixture, population = seed
    write = study.write_case(tmp_path, case, 42)
    audit = study.verify_case(tmp_path, case, fixture, population, 2)
    assert list(audit["counts"]) == [40, *expected]
    assert (
        write["file_bytes"]
        == sum(write["pages_by_object_bytes"].values()) + 4096 * write["free_pages"]
    )
    assert write["rows"] == 40
    if case in ("raw", "labels", "blocks"):
        assert audit["sha256"] == fixture["sha256"]
    if case in study.MIXED:
        assert audit["candidates"]["candidates"] == 40
        with closing(sqlite3.connect(tmp_path / "blocks.sqlite")) as db, db:
            old = read_state(db, 3)
            other = read_state(db, 4)
            db.execute("DELETE FROM final_states WHERE ordinal=3")
            db.execute(
                INSERT, pack(old._replace(parent=other.parent), study.encoding(case))
            )
        with pytest.raises(ValueError, match="State 3 changed"):
            study.verify_case(tmp_path, case, fixture, population, 2)
    with pytest.raises(FileExistsError):
        study.write_case(tmp_path, case, 42)


def test_failed_second_batch_rolls_back_every_final_state(tmp_path, seed, monkeypatch):
    monkeypatch.setattr(study, "DEFAULT_BATCH", 4)

    def interrupt(db, codec):
        initialize_states(db, codec)
        db.execute("""CREATE TRIGGER interrupt BEFORE INSERT ON final_states
            WHEN NEW.ordinal=5 BEGIN SELECT RAISE(ABORT,'late insert'); END""")

    monkeypatch.setattr(study, "initialize_states", interrupt)
    with pytest.raises(sqlite3.IntegrityError, match="late insert"):
        study.write_case(tmp_path, "mixed", 42)
    with closing(connect_readonly(tmp_path / "blocks.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM final_states").fetchone() == (0,)
        assert db.execute("SELECT count(*) FROM occurrences").fetchone() == (40,)
