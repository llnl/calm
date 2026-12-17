"""Portable evidence includes immutable sources and distinguishes unverifiable data."""

from dataclasses import replace
import gzip
import json

import pytest

pytest.importorskip("sqlalchemy")

import calm

EMT = calm.Potential("ase", "EMT")


@pytest.fixture(scope="module")
def studies(tmp_path_factory):
    root = tmp_path_factory.mktemp("manifest")
    path = root / "study"
    with calm.open_project(path, potential=EMT) as p:
        with p._record():
            a, b = [
                calm.generate_surfaces(
                    calm.tutorial_structure(el), miller=(1, 0, 0), layers=2
                ).one()
                for el in ("cu", "ni")
            ]
            search = calm.search_interfaces(
                a, b, max_supercell_index=2, max_principal_strain=0.1, max_candidates=3
            )
            p.save(search, name="search")
            picked = p.create_selection(
                "picked", [p.candidates(search="search").page()[-1]]
            )
            item = p.load(picked.page()[0])
            built = item.build(gap=1.8)
            p.save(built, name="built")
            energy = calm.evaluate_energy(built, potential=EMT)
            p.save(energy, name="energy")
        p.save(calm.Material.from_ase(calm.tutorial_structure("lif")), name="unrelated")
        p.save(p.results().where("unit", "==", "eV"), name="totals")
        case = calm.CampaignCase("cu-ni", a, b, initial_interfaces=(built,))
        campaign = p.create_campaign(
            name="runs",
            cases=(
                case,
                calm.CampaignCase(
                    "other", a, b, initial_interfaces=(item.build(gap=2.2),)
                ),
            ),
            settings=calm.CampaignSettings(
                ("relax",),
                potential=EMT,
                relax_settings=calm.RelaxSettings(fmax=0.1, steps=2),
            ),
        )
        trial = campaign.run().cases[0].stages[0].results[0]
        p.save(trial, name="trial")
    return path, item.occurrence_id


def records(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt") as stream:
        return [json.loads(line) for line in stream]


def test_selected_and_full_manifest_use_one_snapshot(studies, tmp_path, monkeypatch):
    path, occurrence = studies
    from calm.project.storage import codecs

    def forbidden(*args, **kwargs):
        pytest.fail("manifest rebuilt a scientific object")

    monkeypatch.setattr(codecs, "decode_stored_record", forbidden)
    with calm.open_project(path, read_only=True) as p:
        (exact,) = p.results().where("name", "==", "energy").page()
        single = p.export_manifest(tmp_path / "energy.jsonl", result=exact)
        whole = p.export_manifest(tmp_path / "study.jsonl.gz")
        trial = p.export_manifest(tmp_path / "trial.jsonl", result="trial")
        assert records(single)[0]["root"] == exact.content_id
        with pytest.raises(FileExistsError):
            p.export_manifest(single)
        with pytest.raises(KeyError):
            p.export_manifest(tmp_path / "missing", result="missing")
    selected = records(single)
    full = records(whole)
    assert {r["name"] for r in selected if r["record"] == "name"} == {
        "picked",
        "search",
        "built",
        "energy",
    }
    assert {r["name"] for r in full if r["record"] == "name"} == {
        "unrelated",
        "picked",
        "search",
        "built",
        "energy",
        "runs",
        "trial",
        "totals",
    }
    snapshots = [item for item in selected if item["record"] == "snapshot"]
    assert sum(r["kind"] == "interface_candidate" for r in snapshots) == 1
    context = next(r for r in records(trial) if r.get("kind") == "campaign_declaration")
    assert [idx for idx, _ in context["evidence"]["cases"]] == [0]
    assert any(
        r["kind"] == "interface_candidate"
        and r["payload"]["occurrence_id"] == occurrence
        for r in snapshots
    )
    assert any(
        r["kind"] == "operation_attempt"
        and r["payload"]["operation"] == "evaluate_energy"
        for r in snapshots
    )
    assert any(
        r["kind"] == "interface" and r["payload"]["settings"]["gap"] == 1.8
        for r in snapshots
    )
    assert any(
        r["kind"] == "material" and "structure" in r["payload"] for r in snapshots
    )
    for file in (single, whole, trial):
        report = calm.verify_manifest(file, potential=EMT)
        assert report["status"] == "match"
        if file != single:
            assert report["counts"]["checkpoint"] == (2 if file == whole else 1)
            assert report["counts"]["run"] == 1
        assert (
            calm.verify_manifest(file, potential=calm.Potential("ase", "LJ"))["status"]
            == "mismatch"
        )
        assert calm.verify_manifest(file)["status"] == "unverifiable"


def test_resources_missing_changed_and_opaque_models(tmp_path, monkeypatch):
    from calm.calculators import runtime

    def forbidden(*args, **kwargs):
        pytest.fail("provider construction is forbidden")

    monkeypatch.setattr(runtime, "construct_calculator", forbidden)
    original = tmp_path / "original"
    original.mkdir()
    model = original / "weights.model"
    model.write_bytes(b"fixture")
    potential = calm.Potential("mace", str(model))
    with calm.open_project(tmp_path / "p", potential=potential) as p:
        out = p.export_manifest(tmp_path / "p.jsonl")
    assert calm.verify_manifest(out, potential=potential)["status"] == "match"
    relocated = original.rename(tmp_path / "new")
    assert calm.verify_manifest(out, potential=potential)["status"] == "unverifiable"
    mapping = {original: relocated}
    assert (
        calm.verify_manifest(out, potential=potential, remap=mapping)["status"]
        == "match"
    )
    moved = calm.Potential("mace", str(relocated / model.name))
    assert (
        calm.verify_manifest(out, potential=moved, remap=mapping)["status"] == "match"
    )
    (relocated / model.name).write_bytes(b"other")
    assert (
        calm.verify_manifest(out, potential=potential, remap=mapping)["status"]
        == "mismatch"
    )
    opaque = calm.Potential("mace", "small")
    with calm.open_project(tmp_path / "opaque", potential=opaque) as p:
        file = p.export_manifest(tmp_path / "model.jsonl")
    assert calm.verify_manifest(file, potential=opaque)["status"] == "unverifiable"


def test_external_outputs_and_missing_execution_software(studies, tmp_path):
    path, _ = studies
    with calm.open_project(path, read_only=True) as p:
        energy = p.load("energy")
    with calm.open_project(tmp_path / "p", potential=EMT) as p:
        p.save(replace(energy, total_energy_eV=1.0), name="manual")
        manual = p.export_manifest(tmp_path / "manual", result="manual")
        result = calm.relax_interface(
            energy.interface,
            potential=EMT,
            retention="trajectory",
            trajectory=tmp_path / "r.traj",
            steps=1,
        )
        p.save(result, name="run")
        trajectory = p.export_manifest(tmp_path / "run", result="run")
        (poscar,) = calm.export(
            result.terminal_interface, tmp_path / "POSCAR", track_in=p
        )
        full = p.export_manifest(tmp_path / "full")
    assert calm.verify_manifest(manual, potential=EMT)["status"] == "unverifiable"
    assert calm.verify_manifest(trajectory, potential=EMT)["status"] == "match"
    poscar.write_bytes(b"changed")
    assert calm.verify_manifest(full, potential=EMT)["status"] == "mismatch"
    assert calm.verify_manifest(trajectory, potential=EMT)["status"] == "match"
    (tmp_path / "r.traj").rename(tmp_path / "moved.traj")
    assert calm.verify_manifest(trajectory, potential=EMT)["status"] == "unverifiable"


def test_integrity_before_environment_check(studies, tmp_path, monkeypatch):
    path, _ = studies
    with calm.open_project(path, read_only=True) as p:
        doc = p.export_manifest(tmp_path / "evidence", result="energy")
    rows = doc.read_bytes().splitlines(keepends=True)
    doc.write_bytes(b"".join(rows[:-1]))
    with pytest.raises(ValueError, match="checksum"):
        calm.verify_manifest(doc, potential=EMT)
    doc.write_bytes(
        b"".join(rows).replace(b'"status":"completed"', b'"status":"other"', 1)
    )
    with pytest.raises(ValueError, match="fingerprint"):
        calm.verify_manifest(doc, potential=EMT)
    doc.write_bytes(b"".join(rows))
    from calm.project import manifest

    versions = manifest.software_versions()
    monkeypatch.setattr(
        manifest, "software_versions", lambda: dict(versions, ase="changed")
    )
    assert calm.verify_manifest(doc, potential=EMT)["status"] == "mismatch"


@pytest.mark.parametrize(
    "field,value",
    [
        ("api_key", "private"),
        ("accessToken", "private"),
        ("secret_access_key", "private"),
        ("url", "https://example.invalid/?token=private"),
    ],
)
def test_credential_guard_and_geometry_only(tmp_path, field, value):
    atoms = calm.tutorial_structure("cu")
    with calm.open_project(tmp_path / "project") as p:
        p.save(calm.Material.from_ase(atoms), name="one")
        out = p.export_manifest(tmp_path / "geometry")
        assert calm.verify_manifest(out)["status"] == "match"
        assert calm.verify_manifest(out, potential=EMT)["status"] == "mismatch"
        atoms.info["service"] = {field: value}
        p.save(calm.Material.from_ase(atoms), name="two")
        with pytest.raises(ValueError, match="credential"):
            p.export_manifest(tmp_path / "unsafe")
        assert not (tmp_path / "unsafe").exists()
        assert len(p.names()) == 2


def test_implicit_membership_and_unrecorded_scan(tmp_path):
    a, b = [
        calm.generate_surfaces(
            calm.optimize_bulk(
                calm.tutorial_structure(symbol),
                potential=EMT,
                relax_cell=False,
                fmax=0.2,
                steps=100,
            ).material,
            miller=(1, 0, 0),
            layers=2,
        ).one()
        for symbol in ("cu", "ni")
    ]
    search = calm.search_interfaces(
        a, b, max_supercell_index=2, max_principal_strain=0.1, max_candidates=3
    )
    with calm.open_project(tmp_path / "new", potential=EMT) as p:
        p.save(search, name="original")
        built = search[-1].build(gap=1.65)
        p.save(built, name="built")
        file = p.export_manifest(tmp_path / "one", result="built")
        scan = calm.scan_strain_partition(
            built,
            potential=EMT,
            target_metric="potential_energy_density_eV_per_A2",
            alphas=(0.0, 0.5, 1.0),
        )
        p.save(scan, name="scan")
        scanfile = p.export_manifest(tmp_path / "scan", result="scan")
    rows = records(file)
    assert {r["name"] for r in rows if r["record"] == "name"} == {"original", "built"}
    search_context = next(r["evidence"] for r in rows if r["record"] == "context")
    assert [i for _, i in search_context["members"]] == [len(search) - 1]
    assert calm.verify_manifest(scanfile, potential=EMT)["status"] == "unverifiable"


def test_no_partial_file(studies, tmp_path, monkeypatch):
    from calm.project import manifest

    def interrupted(*args):
        yield {"record": "test"}
        raise OSError("interrupted")

    monkeypatch.setattr(manifest, "records", interrupted)
    destination = tmp_path / "partial.gz"
    with (
        calm.open_project(studies[0], read_only=True) as p,
        pytest.raises(OSError, match="interrupted"),
    ):
        p.export_manifest(destination)
    assert not destination.exists()
