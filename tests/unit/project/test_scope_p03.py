"""P03 project boundaries are fixed before a calculation can start."""

from __future__ import annotations

from contextlib import closing
import sqlite3
import subprocess
import sys

import pytest
from ase.calculators.emt import EMT

pytest.importorskip("sqlalchemy")
import calm
from calm.exceptions import ProjectPersistenceError
from tests.unit.project import test_snapshot_codecs_m06b3c

cu_ni_interface = test_snapshot_codecs_m06b3c.cu_ni_interface


def _emt(*, cutoff=False):
    return calm.Potential("ase", "EMT", options={"asap_cutoff": cutoff})


def _search():
    surface = calm.generate_surfaces(
        calm.tutorial_structure("cu"), miller=(1, 0, 0), layers=2
    ).one()
    return calm.search_interfaces(
        surface,
        surface,
        max_supercell_index=1,
        max_candidates=1,
        surface_symmetry_mode="identity_only",
    )


def test_permanent_geometry_only_without_calculator(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("project started a calculator")

    with monkeypatch.context() as patch:
        patch.setattr(EMT, "__init__", forbidden)
        with calm.open_project(tmp_path) as project, project._record():
            assert project.potential is None
            search = _search()
            project.save(search, name="search")
            built = search[0].build()
            project.save(built, name="built")
            with pytest.raises(ProjectPersistenceError, match="geometry-only"):
                calm.evaluate_energy(built, potential=_emt())
        with calm.open_project(tmp_path, read_only=True) as project:
            member = project._load_candidate("search", ordinal=0)
            assert project.load("built").candidate.occurrence_id == member.occurrence_id
            assert [row["operation"] for row in project.history()] == [
                "generate_surfaces",
                "search_interfaces",
                "InterfaceCandidate.build",
            ]
        assert member.build().scientific_id == built.scientific_id
    with calm.open_project(tmp_path) as project:
        # A passive handle places no restrictions on standalone science.
        raw = calm.evaluate_energy(built, calculator=EMT())
        with pytest.raises(ProjectPersistenceError, match="geometry-only"):
            project.save(raw, name="raw")
        with pytest.raises(KeyError):
            project.lineage(raw)
    database = tmp_path / "calm.sqlite"
    before = database.read_bytes()
    for read_only in (True, False):
        with pytest.raises(ProjectPersistenceError, match="geometry-only"):
            calm.open_project(tmp_path, potential=_emt(), read_only=read_only)
    assert database.read_bytes() == before


def test_emt_scope_and_no_conflicting_calculator_execution(
    tmp_path, cu_ni_interface, monkeypatch
):
    raw = calm.evaluate_energy(cu_ni_interface, potential=_emt(cutoff=True))
    other = calm.Potential("ase", "LJ")
    with calm.open_project(tmp_path, potential=_emt()) as project:
        project.save(cu_ni_interface, name="start")
        with project._record():
            accepted = calm.evaluate_energy(cu_ni_interface, calculator=EMT())
        project.save(accepted, name="energy")
        monkeypatch.setattr(
            EMT, "calculate", lambda *a, **k: pytest.fail("calculator executed")
        )
        for policy in ("default", "completed", "comprehensive", "explicit"):
            with project._record(policy=policy):
                with pytest.raises(ProjectPersistenceError, match="potential"):
                    calm.evaluate_energy(cu_ni_interface, potential=_emt(cutoff=True))
                with pytest.raises(ProjectPersistenceError, match="potential"):
                    calm.relax_interface(
                        cu_ni_interface, calculator=EMT(asap_cutoff=True)
                    )
        with pytest.raises(ProjectPersistenceError, match="potential"):
            project.save(raw, name="other")
        with pytest.raises(ProjectPersistenceError, match="potential"):
            project.create_dataset(
                "dataset",
                (accepted, raw),
                settings=calm.DatasetSettings("calm.raw_energy.v1"),
            )
        case = calm.CampaignCase(
            "pair",
            cu_ni_interface.surface_a,
            cu_ni_interface.surface_b,
            initial_interfaces=(cu_ni_interface,),
            potential=other,
        )
        with pytest.raises(ProjectPersistenceError, match="potential"):
            project.create_campaign(
                name="wrong",
                cases=(case,),
                settings=calm.CampaignSettings(("energy",), potential=_emt()),
            )
        assert len(project.history()) == 1
        assert project.names() == ("energy", "start")
        with pytest.raises(KeyError):
            project.lineage(raw)
    for conflict in (_emt(cutoff=True), other):
        with pytest.raises(ProjectPersistenceError, match="potential"):
            calm.open_project(tmp_path, potential=conflict)
    with calm.open_project(
        tmp_path, potential=calm.Potential("ase", "EMT")
    ) as reopened:
        assert reopened.potential.to_spec() == _emt().to_spec()
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys, calm
from ase.calculators.emt import EMT
def reject(*args, **kwargs):
    raise AssertionError('initialized a calculator')
EMT.__init__ = reject
with calm.open_project(sys.argv[1], read_only=True) as p:
    assert p.potential.model == 'EMT'
    assert p.load('energy').total_energy_eV == float(sys.argv[2])
    assert p.history('start', direction='downstream') == p.history('energy', direction='upstream')
    assert len(p.history()) == 1
""",
            str(tmp_path),
            str(accepted.total_energy_eV),
        ],
        check=True,
        timeout=30,
    )


def test_repeated_relaxation_history_and_lineage(tmp_path, cu_ni_interface):
    with calm.open_project(tmp_path, potential=_emt()) as project:
        project.save(cu_ni_interface, name="input")
        with project._record():
            with pytest.raises(ValueError):
                calm.relax_interface(cu_ni_interface, calculator=EMT(), steps=-1)
            for _ in range(2):
                result = calm.relax_interface(
                    cu_ni_interface, calculator=EMT(), fmax=0.5, steps=100
                )
                project.save(result, name="relaxation")
                project.save(result.interface, name="relaxed")
    with calm.open_project(tmp_path, read_only=True) as project:
        source = project.load("input")
        rows = project.history(source, direction="downstream")
        assert [r["status"] for r in rows] == ["failed", "completed", "completed"]
        assert rows[0]["outputs"] == ()
        assert (
            rows[0]["calculator_evidence"]["calculator_uid"]
            == rows[1]["calculator_evidence"]["calculator_uid"]
        )
        assert project.history("relaxed", direction="upstream") == rows[1:]
        assert len({r["attempt_id"] for r in rows}) == 3
        assert project.history("relaxation", direction="upstream") == rows[1:]
        origin = project.lineage(source, direction="upstream")
        downstream = project.lineage("input", direction="downstream")
        assert "interface_candidate" in {n["kind"] for n in origin.nodes}
        assert "relaxation_result" in {n["kind"] for n in downstream.nodes}
        assert ("relaxed",) in {n["names"] for n in downstream.nodes}
        assert ("input",) in {
            n["names"] for n in project.lineage("relaxed", direction="upstream").nodes
        }
        assert not any(n["kind"] == "operation_attempt" for n in downstream.nodes)
        assert sum(n["kind"] == "relaxation_result" for n in downstream.nodes) == 1
        assert project.lineage("relaxation", direction="upstream").root_content_id in {
            n["content_id"] for n in downstream.nodes
        }
        for method in (project.history, project.lineage):
            with pytest.raises(KeyError):
                method("missing")
            with pytest.raises(ValueError, match="direction"):
                method("input", direction="sideways")


def test_explicit_lj_defaults_are_compatible_for_detached_structures(tmp_path):
    potential = calm.Potential("ase", "LJ", options={"sigma": 1.0})
    relaxed = calm.relax_interface(
        _search()[0].build(), potential=potential, steps=1, fmax=10.0
    )
    with calm.open_project(tmp_path, potential=calm.Potential("ase", "LJ")) as project:
        project.save(relaxed, name="result")
        project.save(relaxed.terminal_interface, name="terminal")
        assert (
            project.load("terminal").scientific_id
            == relaxed.terminal_interface.scientific_id
        )


def test_borrowed_calculator_cannot_claim_current_file_bytes(tmp_path, cu_ni_interface):
    model = tmp_path / "weights.model"
    model.write_bytes(b"old")
    potential = calm.Potential("mace", str(model))

    class Loaded(EMT):
        calm_spec = potential.to_spec()
        weights = model.read_bytes()

        def calculate(self, *args, **kwargs):
            pytest.fail("unverified calculator executed")

    loaded = Loaded()
    model.write_bytes(b"new")
    with (
        calm.open_project(tmp_path / "project", potential=potential) as project,
        project._record(),
    ):
        with pytest.raises(ProjectPersistenceError, match="potential"):
            calm.evaluate_energy(cu_ni_interface, calculator=loaded)
        assert project.history() == ()


def test_local_weight_identity_and_inspection_without_model(tmp_path):
    model = tmp_path / "weights.model"
    model.write_bytes(b"first")
    potential = calm.Potential("mace", str(model))
    directory = tmp_path / "project"
    with calm.open_project(directory, potential=potential) as project:
        model.write_bytes(b"second")
        with (
            project._record(),
            pytest.raises(ProjectPersistenceError, match="resources"),
        ):
            calm.optimize_bulk(calm.tutorial_structure("cu"), potential=potential)
        assert project.history() == ()
    with pytest.raises(ProjectPersistenceError, match="resources"):
        calm.open_project(directory, potential=potential)
    model.rename(tmp_path / "moved.model")
    with pytest.raises(ProjectPersistenceError, match="Missing local potential"):
        calm.open_project(tmp_path / "missing", potential=potential)
    assert not (tmp_path / "missing" / "calm.sqlite").exists()
    with calm.open_project(directory, read_only=True) as project:
        assert project.potential.model == str(model)


def test_damaged_scope_is_rejected_without_repair(tmp_path):
    with calm.open_project(tmp_path, potential=_emt()) as project:
        with closing(sqlite3.connect(tmp_path / "calm.sqlite")) as db, db:
            db.execute("UPDATE schema_info SET project_scope='{}'")
        with pytest.raises(ProjectPersistenceError, match="changed"):
            project.save(
                calm.Material.from_ase(calm.tutorial_structure("cu")), name="rejected"
            )
    before = (tmp_path / "calm.sqlite").read_bytes()
    with pytest.raises(ProjectPersistenceError, match="scope"):
        calm.open_project(tmp_path)
    assert before == (tmp_path / "calm.sqlite").read_bytes()


def test_campaign_history_is_passive_and_tracks_exact_inputs_and_outputs(tmp_path):
    built = _search()[0].build()
    case = calm.CampaignCase(
        "pair", built.surface_a, built.surface_b, initial_interfaces=(built,)
    )
    settings = calm.CampaignSettings(("energy",), potential=_emt())
    with calm.open_project(tmp_path / "geometry") as project:
        with pytest.raises(ProjectPersistenceError, match="geometry-only"):
            project.create_campaign(name="work", cases=(case,), settings=settings)
        assert project.names() == ()
    with calm.open_project(tmp_path / "emt", potential=_emt()) as project:
        campaign = project.create_campaign(
            name="work", cases=(case,), settings=settings
        )
        assert project.history(campaign) == ()
        with project._record():
            result = campaign.run()
        assert result.status == "completed"
        energy = result.cases[0].stages[0].results[0]
        project.save(energy, name="raw")
    with calm.open_project(tmp_path / "emt", read_only=True) as project:
        rows = project.history("work")
        assert project.history() == project.history(project.load("work")) == rows
        assert project.history(built, direction="downstream") == rows
        assert project.history("raw", direction="upstream") == rows
        assert project.history("raw", direction="downstream") == ()
        (row,) = rows
        assert row["operation"] == "campaign.energy"
        assert row["case"] == "pair" and row["status"] == "completed"
        assert row["settings"]["potential"] == _emt().to_spec()


@pytest.mark.parametrize("observed", [True, False])
def test_lineage_selects_only_the_exact_search_occurrence(tmp_path, observed):
    from contextlib import nullcontext

    surface = _search().surface_a
    search = calm.search_interfaces(
        surface,
        surface,
        max_supercell_index=3,
        max_candidates=4,
        surface_symmetry_mode="identity_only",
    )
    assert len(search) >= 2
    with calm.open_project(tmp_path) as project:
        project.save(search, name="search")
        with project._record() if observed else nullcontext():
            selected = project._load_candidate("search", ordinal=1)
            project.save(selected.build(), name="second")
            project.save(project.load("search")[0].build(), name="first")
    with calm.open_project(tmp_path, read_only=True) as reader:
        origin = reader.lineage("second", direction="upstream")
        (member,) = [
            node for node in origin.nodes if node["kind"] == "interface_candidate"
        ]
        assert member["occurrence_id"] == selected.occurrence_id
        assert member["rank"] == selected.rank
        (parent,) = [node for node in origin.nodes if node["names"] == ("search",)]
        assert any(
            edge["owner_id"] == member["content_id"]
            and edge["ordinal"] == 1
            and edge["dependency_id"] == parent["content_id"]
            for edge in origin.edges
        )
        uses = reader.lineage(selected, direction="downstream")
        names = {node["names"] for node in uses.nodes}
        assert ("second",) in names and ("first",) not in names
