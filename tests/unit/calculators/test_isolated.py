"""Native subprocess checks using only the host science dependencies."""

from dataclasses import replace
import os
import sys

import numpy as np
import pytest
from ase import Atoms
from ase.calculators.emt import EMT
from ase.constraints import Hookean

import calm
from calm.calculators import isolated
from calm.calculators.exceptions import CalculatorBuildError, CalculatorExecutionError


@pytest.fixture
def potential():
    return calm.Potential.isolated("ase", prefix=sys.prefix)


def crystal():
    return Atoms(
        "CuNiCu",
        scaled_positions=[[0.09, 0.21, 0.37], [0.68, 0.53, 0.74], [0.36, 0.31, 0.59]],
        cell=[[4.7, 0.2, 0.4], [0.4, 5.2, -0.3], [-0.7, 0.1, 5.6]],
        pbc=True,
        tags=[1, 3, 2],
    )


@pytest.mark.parametrize("pbc", [True, (True, False, True)])
def test_triclinic_order_constraints_and_lifetime(potential, pbc):
    atoms = crystal()
    atoms.pbc = pbc
    atoms.set_constraint(Hookean(0, 1, k=1.3, rt=1.0))
    worker = potential.calculator()
    try:
        process = worker.channel.process
        for displacement in [0, 0.021]:
            atoms.positions[1, 2] += displacement
            atoms.calc = EMT()
            expected = (
                atoms.get_potential_energy(),
                atoms.get_forces(),
                atoms.get_stress(),
            )
            atoms.calc = worker
            assert atoms.get_potential_energy() == pytest.approx(expected[0], abs=1e-12)
            np.testing.assert_allclose(
                atoms.get_forces(), expected[1], atol=1e-12, rtol=0
            )
            np.testing.assert_allclose(
                atoms.get_stress(), expected[2], atol=1e-12, rtol=0
            )
            assert process is worker.channel.process and process.poll() is None
    finally:
        worker.close()
    assert process.poll() is not None


def test_runtime_stress_and_metadata_errors(potential):
    atoms = Atoms("Cu2", positions=[[0, 0, 0], [2.5, 0, 0]])
    worker = potential.calculator()
    try:
        assert "stress" in worker.implemented_properties
        atoms.calc = worker
        assert np.isfinite(atoms.get_potential_energy())
        with pytest.raises(
            CalculatorExecutionError, match="PropertyNotImplementedError"
        ):
            atoms.get_stress()
        atoms.set_initial_charges([1.0, -1.0])
        with pytest.raises(CalculatorExecutionError, match="initial_charges"):
            atoms.get_forces()
    finally:
        worker.close()


def test_deadline_reaps_worker(potential):
    worker = potential.calculator()
    worker.channel.timeout = 1e-12
    with pytest.raises(CalculatorExecutionError, match="TimeoutError"):
        worker.get_forces(crystal())
    assert worker.channel.process.poll() is not None
    worker.close()


def test_registration_identity_and_trust(potential, monkeypatch, tmp_path):
    assert sys.prefix not in str(potential.to_spec())
    assert (
        potential.fingerprint()
        == calm.Potential.isolated("ase", prefix=sys.prefix, timeout=12).fingerprint()
    )
    altered = potential.to_spec()["options"]
    altered["worker"]["runtime"]["python"] = "different"
    assert replace(potential, options=altered).fingerprint() != potential.fingerprint()
    assert potential.fingerprint() != calm.Potential("ase", "EMT").fingerprint()
    with pytest.raises(ValueError, match="cpu"):
        calm.Potential.isolated("ase", prefix=sys.prefix, device="mps")
    with pytest.raises(CalculatorBuildError, match="launch"):
        calm.Potential.isolated("ase", prefix=tmp_path)
    worker = potential.calculator()
    try:
        assert worker.channel.timeout == 120
    finally:
        worker.close()
    monkeypatch.setattr(isolated, "_bindings", {})
    with pytest.raises(CalculatorBuildError, match="Register"):
        replace(potential).calculator()


def test_fixed_cell_adhesion_project(tmp_path, potential_candidate, potential):
    pytest.importorskip("sqlalchemy")
    candidate, direct = potential_candidate
    from engineering.qualification.mlip_adhesion import adhesion

    with pytest.raises(ValueError, match="incompatible"):
        calm.relax_interface(candidate.build(gap=1.5), potential=potential)
    value = adhesion(potential)
    assert value.value_eV_per_A2 == pytest.approx(
        adhesion(direct).value_eV_per_A2, abs=1e-12, rel=0
    )
    with calm.open_project(tmp_path, potential=potential) as project:
        project.save(value, name="adhesion")
    with calm.open_project(tmp_path, read_only=True) as reader:
        assert reader.load("adhesion").value_eV_per_A2 == value.value_eV_per_A2


def test_interrupted_exchange_cannot_replay_previous_structure(potential, monkeypatch):
    worker = potential.calculator()
    channel = worker.channel

    def interrupt(*args):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(isolated.socket.socket, "recv", interrupt)
        with pytest.raises(KeyboardInterrupt):
            worker.get_forces(crystal())
    assert channel.process.poll() is not None
    other = crystal()
    other.positions[0, 1] += 0.2
    with pytest.raises(CalculatorExecutionError):
        worker.get_forces(other)
    worker.close()


def test_changed_runtime_fails_before_loading(potential, monkeypatch):
    spec = potential.to_spec()
    spec["options"]["worker"]["runtime"]["python"] = "unexpected"
    closed = []
    close = isolated._Channel.close

    def record(channel):
        close(channel)
        closed.append(channel.process.poll())

    monkeypatch.setattr(isolated._Channel, "close", record)
    with pytest.raises(CalculatorExecutionError, match="runtime changed"):
        isolated.create(isolated.CalculatorSpec.from_dict(spec), potential._binding)
    assert closed and None not in closed


def test_checkpoint_location_and_mutation(tmp_path, monkeypatch):
    from calm.calculators.identity import resolved_spec_identity_evidence

    first = tmp_path / "first"
    other = tmp_path / "alias"
    first.write_bytes(b"identity fixture only")
    other.write_bytes(first.read_bytes())
    probe = isolated._Channel.request

    def fake_metadata(channel, **request):
        response = probe(channel, **request)
        if not request:
            response["packages"]["mace-torch"] = "test"
        return response

    monkeypatch.setattr(isolated._Channel, "request", fake_metadata)

    def register(path, **kwargs):
        return calm.Potential.isolated(
            "mace", prefix=sys.prefix, checkpoint=path, **kwargs
        )

    potential = register(first)
    assert register(other).fingerprint() == potential.fingerprint()
    spec = isolated.CalculatorSpec.from_dict(potential.to_spec())
    assert resolved_spec_identity_evidence(spec)["resource_sha256"] == {
        spec.model: spec.model
    }
    for settings in [
        dict(head="another"),
        dict(dtype="float32"),
        dict(device="mps", dtype="float32"),
    ]:
        assert register(other, **settings).fingerprint() != potential.fingerprint()
    first.write_bytes(b"changed")
    assert register(first).fingerprint() != potential.fingerprint()
    with pytest.raises(ValueError, match="checkpoint changed"):
        isolated._worker.build(spec.to_dict(), str(first))
    with pytest.raises(ValueError, match="existing"):
        register("medium-mpa-0")


def test_grace_directory_identity_and_device(tmp_path):
    model = tmp_path / "saved_model.pb"
    model.write_bytes(b"test manifest")
    variables = tmp_path / "variables"
    variables.mkdir()
    weights = variables / "variables.index"
    weights.write_bytes(b"one")
    before = isolated._worker.digest(tmp_path)
    weights.write_bytes(b"two")
    assert isolated._worker.digest(tmp_path) != before
    with pytest.raises(ValueError, match="cpu"):
        calm.Potential.isolated(
            "grace", prefix=sys.prefix, device="mps", checkpoint=tmp_path
        )
    (tmp_path / "alias").symlink_to(weights)
    with pytest.raises(ValueError, match="symlinks"):
        isolated._worker.digest(tmp_path)


def test_uma_offline_registration_and_cached_inputs(tmp_path, monkeypatch):
    checkpoint = tmp_path / "local.pt"
    checkpoint.write_bytes(b"fixture only")
    monkeypatch.setattr(isolated, "_bindings", {})
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    launch = isolated.subprocess.Popen
    probe = isolated._Channel.request
    environments = []

    def record(*args, **kwargs):
        environments.append(kwargs["env"]["HF_HUB_OFFLINE"])
        return launch(*args, **kwargs)

    def fake_metadata(channel, **request):
        if "spec" in request:
            assert request["checkpoint"] == str(checkpoint.resolve())
            return {"units": isolated._worker.UNITS, "properties": ["energy", "stress"]}
        if "atoms" in request:
            return {"energy": 1.0}
        runtime = probe(channel)
        runtime["packages"]["fairchem-core"] = "2.27.0"
        return runtime

    def register(**kwargs):
        return calm.Potential.isolated(
            "uma", prefix=sys.prefix, checkpoint=checkpoint, dtype="float32", **kwargs
        )

    with pytest.raises(ValueError, match="local"):
        calm.Potential.isolated(
            "uma", prefix=sys.prefix, checkpoint="uma-s-1p2p1", dtype="float32"
        )
    with pytest.raises(ValueError, match="cpu"):
        register(device="mps")
    with pytest.raises(ValueError, match="head"):
        register(head="oc20")
    with pytest.raises(ValueError, match="float32"):
        calm.Potential.isolated("uma", prefix=sys.prefix, checkpoint=checkpoint)
    monkeypatch.setattr(isolated.subprocess, "Popen", record)
    monkeypatch.setattr(isolated._Channel, "request", fake_metadata)
    p = register()
    spec = p.to_spec()
    settings = spec["options"]["worker"]
    assert settings["task"] == "omat"
    assert settings["inference_settings"] == "single_point"
    assert settings["external_references"] is False
    assert spec["model"] == isolated._worker.digest(checkpoint)
    assert str(tmp_path) not in str(spec)
    calc = p.calculator()
    try:
        a = crystal()
        for key in ("spin", "charge"):
            assert calc.get_potential_energy(a) == 1.0
            a.info[key] = 1
            with pytest.raises(CalculatorExecutionError, match=key):
                calc.get_potential_energy(a)
            with pytest.raises(CalculatorExecutionError, match=key):
                calc.calculate(a)
            with pytest.raises(CalculatorExecutionError, match=key):
                calm.Material.from_ase(a).single_point(potential=p)
            del a.info[key]
        with pytest.raises(
            CalculatorExecutionError, match="did not return requested stress"
        ):
            calc.get_stress(a)
        a.cell[2] = 0
        with pytest.raises(CalculatorExecutionError, match="periodic"):
            calc.get_potential_energy(a)
        a = crystal()
        a.pbc[2] = False
        with pytest.raises(CalculatorExecutionError, match="periodic"):
            calc.get_potential_energy(a)
    finally:
        calc.close()
    assert environments == ["1"] * 4
    assert os.environ["HF_HUB_OFFLINE"] == "0"
    checkpoint.write_bytes(b"changed")
    assert register().fingerprint() != p.fingerprint()


def test_mock_uma_loads_local_omat_without_external_references(monkeypatch):
    from types import SimpleNamespace as NS
    from unittest.mock import Mock

    parameter = NS(device=NS(type="cpu"), dtype="float32")
    predictor = NS(
        device="cpu",
        inference_settings=NS(base_precision_dtype="float32"),
        atom_refs={},
        form_elem_refs={},
        model=NS(parameters=lambda: iter([parameter])),
    )
    loader = Mock(return_value=predictor)
    calculator = Mock()
    monkeypatch.setitem(
        sys.modules, "torch", NS(device=lambda name: NS(type=name), float32="float32")
    )
    monkeypatch.setitem(sys.modules, "fairchem.core", NS(FAIRChemCalculator=calculator))
    monkeypatch.setitem(
        sys.modules, "fairchem.core.units.mlip_unit", NS(load_predict_unit=loader)
    )
    settings = dict(
        task="omat",
        dtype="float32",
        inference_settings="single_point",
        workers=1,
        seed=41,
    )
    spec = dict(family="uma", device="cpu", options={"worker": settings})
    result = isolated._worker.torch_calculator(spec, "/local.pt")
    assert result is calculator.return_value
    loader.assert_called_once_with(
        "/local.pt",
        device="cpu",
        inference_settings="single_point",
        atom_refs=None,
        form_elem_refs=None,
        workers=1,
        seed=41,
    )
    calculator.assert_called_once_with(predictor, task_name="omat")
    predictor.form_elem_refs = {"omat": {}}
    with pytest.raises(ValueError, match="references"):
        isolated._worker.torch_calculator(spec, "/local.pt")
    predictor.form_elem_refs = {}
    predictor.device = "cuda"
    with pytest.raises(ValueError, match="CPU float32"):
        isolated._worker.torch_calculator(spec, "/local.pt")


def test_grace_selects_legacy_keras_only_in_child(tmp_path, monkeypatch):
    (tmp_path / "saved_model.pb").write_bytes(b"test manifest")
    monkeypatch.setattr(isolated, "_bindings", {})
    monkeypatch.setenv("TF_USE_LEGACY_KERAS", "0")
    launch = isolated.subprocess.Popen
    values = []

    def record(*args, **kwargs):
        values.append(kwargs["env"].get("TF_USE_LEGACY_KERAS"))
        return launch(*args, **kwargs)

    probe = isolated._Channel.request

    def fake_metadata(channel, **request):
        if request:
            return {"units": isolated._worker.UNITS, "properties": ["energy"]}
        runtime = probe(channel)
        runtime["packages"]["tensorpotential"] = "test"
        return runtime

    monkeypatch.setattr(isolated.subprocess, "Popen", record)
    monkeypatch.setattr(isolated._Channel, "request", fake_metadata)
    potential = calm.Potential.isolated("grace", prefix=sys.prefix, checkpoint=tmp_path)
    potential.calculator().close()
    calm.Potential.isolated("ase", prefix=sys.prefix)
    assert values == ["1", "1", "0"]
    assert os.environ["TF_USE_LEGACY_KERAS"] == "0"
    options = potential.to_spec()["options"]
    assert options["worker"].pop("tf_use_legacy_keras") is True
    previous = replace(potential, options=options)
    assert previous.fingerprint() != potential.fingerprint()
    with pytest.raises(CalculatorBuildError, match="Register"):
        previous.calculator()


def test_mock_grace_uses_local_savedmodel_cpu(monkeypatch):
    from types import SimpleNamespace as NS
    from unittest.mock import Mock

    monkeypatch.setitem(
        sys.modules,
        "tensorpotential",
        NS(
            constants=NS(
                PREDICT_TOTAL_ENERGY="e", PREDICT_FORCES="f", PREDICT_VIRIAL="v"
            )
        ),
    )
    config = Mock()
    config.get_visible_devices.return_value = []
    monkeypatch.setitem(sys.modules, "tensorflow", NS(config=config))
    tensor = NS(dtype=NS(is_floating=True, name="float64"))
    sig = NS(structured_input_signature=((), {"vectors": tensor}))
    calc = NS(models=[NS(signatures={"compute": sig})], dense_reshape=False)
    loader = Mock(return_value=calc)
    monkeypatch.setitem(
        sys.modules, "tensorpotential.calculator", NS(TPCalculator=loader)
    )
    assert isolated._worker.grace_calculator("/local") is calc
    config.set_visible_devices.assert_called_once_with([], "GPU")
    loader.assert_called_once_with(
        model="/local", enable_uq_if_available=False, mode="diverse"
    )
    tensor.dtype.name = "float32"
    with pytest.raises(ValueError, match="float64"):
        isolated._worker.grace_calculator("/local")


@pytest.mark.parametrize(
    ("family", "message"), [("chgnet", "packaged CHGNet"), ("sevennet", "SevenNet-0")]
)
def test_packaged_models_reject_unknown_checkpoint(tmp_path, family, message):
    file = tmp_path / "0.3.0.pth.tar"
    file.write_bytes(b"misleading name")
    with pytest.raises(ValueError, match=message):
        calm.Potential.isolated(
            family, prefix=sys.prefix, checkpoint=file, dtype="float32"
        )


@pytest.mark.parametrize("name", ["stress", "forces", "energy"])
def test_zero_filled_missing_grace_property_not_cached(name):
    from types import SimpleNamespace

    calc = SimpleNamespace(
        _calm_output_keys={"stress": "v", "energy": "e", "forces": "f"}
    )

    def fake_get_property(requested, atoms):
        calc.results = {
            "energy": 0.0,
            "forces": np.zeros((len(atoms), 3)),
            "stress": np.zeros(6),
        }
        calc.outputs = [{"v": 1, "e": 1, "f": 1, calc._calm_output_keys[name]: None}]
        return calc.results[requested]

    calc.get_property = fake_get_property
    request = dict(
        atoms=dict(symbols="Cu", cell=[3, 3, 3], pbc=True), properties=[name]
    )
    with pytest.raises(ValueError, match=f"Missing raw GRACE {name}"):
        isolated._worker.evaluate(calc, request)
    request["properties"] = ["energy" if name != "energy" else "forces"]
    assert name not in isolated._worker.evaluate(calc, request)


def test_reply_missing_requested_stress_is_rejected(potential, monkeypatch):
    worker = potential.calculator()
    try:
        monkeypatch.setattr(worker.channel, "request", lambda **kwargs: {"energy": 0.0})
        with pytest.raises(CalculatorExecutionError, match="requested stress"):
            worker.get_stress(crystal())
    finally:
        worker.close()


def test_nequip_compiled_type_and_precision_contract(tmp_path):
    from zipfile import ZipFile

    path = tmp_path / "example.nequip.pth"
    with ZipFile(path, "w") as archive:
        archive.writestr("example/extra/model_dtype", "float32")
        archive.writestr("example/extra/type_names", "Cu Ni_Cu")
    with pytest.raises(ValueError, match="model_dtype"):
        calm.Potential.isolated("nequip", prefix=sys.prefix, checkpoint=path)
    with pytest.raises(ValueError, match="element symbols"):
        calm.Potential.isolated(
            "nequip", prefix=sys.prefix, checkpoint=path, dtype="float32"
        )
    with pytest.raises(ValueError, match="cpu"):
        calm.Potential.isolated(
            "nequip", prefix=sys.prefix, checkpoint=path, device="mps"
        )


@pytest.mark.parametrize("family", ["host", "worker"])
def test_single_point_uses_the_same_spec_for_construction_and_evidence(family):
    from ase.calculators.lj import LennardJones

    class Override(calm.Potential):
        def calculator(self):
            return LennardJones()

    source = (
        calm.Potential.isolated("ase", prefix=sys.prefix)
        if family == "worker"
        else calm.Potential("ase", "EMT")
    )
    declared = Override("ase", "EMT", options=source.options)
    atoms = crystal()
    result = calm.Material.from_ase(atoms).single_point(potential=declared)
    assert result["calculator"]["spec"] == source.to_spec()
    assert result["properties"]["energy"] == pytest.approx(
        EMT().get_potential_energy(atoms), abs=1e-12, rel=0
    )


def test_worker_spec_cannot_be_relabelled(potential):
    worker = potential.calculator()
    try:
        with pytest.raises(AttributeError):
            worker.calm_spec = isolated.CalculatorSpec("ase", "LJ")
        evidence = calm.Material.from_ase(crystal()).single_point(calculator=worker)[
            "calculator"
        ]
        assert evidence["spec"] == potential.to_spec()
    finally:
        worker.close()


def test_worker_manifest_verifies_relocated_bytes_without_launch(tmp_path, monkeypatch):
    import subprocess

    pytest.importorskip("sqlalchemy")

    def metadata(channel, **request):
        return {"packages": {"mace-torch": "fixture"}}

    monkeypatch.setattr(isolated._Channel, "request", metadata)
    path = tmp_path / "first"
    path.write_bytes(b"mock model")
    potential = calm.Potential.isolated("mace", prefix=sys.prefix, checkpoint=path)
    with calm.open_project(tmp_path / "study", potential=potential) as study:
        report = study.export_manifest(tmp_path / "study.jsonl")
    moved = path.rename(tmp_path / "elsewhere")
    other = calm.Potential.isolated("mace", prefix=sys.prefix, checkpoint=moved)
    assert str(moved) not in report.read_text()
    assert calm.verify_manifest(report, potential=other)["status"] == "match"
    moved.write_bytes(b"replaced")
    assert calm.verify_manifest(report, potential=other)["status"] == "mismatch"
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
import calm
from unittest.mock import patch
with patch('subprocess.Popen', side_effect=AssertionError('unexpected launch')):
    assert calm.verify_manifest(sys.argv[1])['status'] == 'unverifiable'
    with calm.open_project(sys.argv[2], read_only=True):
        pass
""",
            str(report),
            str(tmp_path / "study"),
        ],
        check=True,
        timeout=20,
    )

def test_linux_worker_families_fail_closed(tmp_path, monkeypatch):
    """MatterSim, Orb and MatGL register from a verified local path only."""
    checkpoint = tmp_path / "model.ckpt"
    checkpoint.write_bytes(b"fixture only")
    directory = tmp_path / "matgl-model"
    directory.mkdir()
    (directory / "model.pt").write_bytes(b"fixture only")

    monkeypatch.setattr(isolated, "_bindings", {})
    probe = isolated._Channel.request

    def fake_metadata(channel, **request):
        response = probe(channel, **request)
        if not request:
            response["packages"].update(
                {"mattersim": "test", "orb-models": "test", "matgl": "test"}
            )
        return response

    monkeypatch.setattr(isolated._Channel, "request", fake_metadata)

    def register(family, source, **kwargs):
        return calm.Potential.isolated(
            family, prefix=sys.prefix, checkpoint=source, **kwargs
        )

    # Apple MPS is not qualified for these three; cpu and cuda only.
    for family, source in (
        ("mattersim", checkpoint),
        ("orb", checkpoint),
        ("matgl", directory),
    ):
        with pytest.raises(ValueError, match="cpu or cuda"):
            register(family, source, device="mps", dtype="float32")

    # Orb inference is float32 and names its architecture through head.
    with pytest.raises(ValueError, match="float32"):
        register(
            "orb", checkpoint, dtype="float64", head="orb_v3_conservative_inf_omat"
        )
    with pytest.raises(ValueError, match="architecture"):
        register("orb", checkpoint, dtype="float32", head="not_an_orb_model")

    # MatGL reads a model directory; MatterSim and Orb read a single file.
    with pytest.raises(ValueError, match="directory"):
        register("matgl", checkpoint, dtype="float32")
    with pytest.raises(ValueError, match="file"):
        register("mattersim", directory, dtype="float32")

    # Identity is the content hash, not the path: a copy registers identically.
    head = "orb_v3_conservative_inf_omat"
    orb = register("orb", checkpoint, dtype="float32", head=head)
    copy = tmp_path / "copy.ckpt"
    copy.write_bytes(checkpoint.read_bytes())
    assert register("orb", copy, dtype="float32", head=head).fingerprint() == (
        orb.fingerprint()
    )
    # A different architecture over identical weights is a different potential.
    assert register(
        "orb", checkpoint, dtype="float32", head="orb_v3_direct_inf_omat"
    ).fingerprint() != orb.fingerprint()
    # Editing the bytes changes the identity.
    checkpoint.write_bytes(b"changed")
    assert register(
        "orb", checkpoint, dtype="float32", head=head
    ).fingerprint() != orb.fingerprint()


def test_pet_worker_fails_closed(tmp_path, monkeypatch):
    """PET registers a published checkpoint file by content, and nothing else."""
    checkpoint = tmp_path / "pet-mad-s-v2.0.0.ckpt"
    checkpoint.write_bytes(b"fixture only")
    renamed = tmp_path / "model.ckpt"
    renamed.write_bytes(b"fixture only")

    monkeypatch.setattr(isolated, "_bindings", {})
    probe = isolated._Channel.request

    def fake_metadata(channel, **request):
        response = probe(channel, **request)
        if not request:
            response["packages"]["upet"] = "test"
        return response

    monkeypatch.setattr(isolated._Channel, "request", fake_metadata)

    def register(source, **kwargs):
        return calm.Potential.isolated(
            "pet", prefix=sys.prefix, checkpoint=source, **kwargs
        )

    for device in ("cuda", "mps"):
        with pytest.raises(ValueError, match="requires cpu"):
            register(checkpoint, device=device, dtype="float32")
    with pytest.raises(ValueError, match="float32 or float64"):
        register(checkpoint, dtype="float16")
    with pytest.raises(ValueError, match="no head"):
        register(checkpoint, dtype="float32", head="Default")
    with pytest.raises(ValueError, match="local PET"):
        register(tmp_path / "pet-mad-s-v9.9.9.ckpt", dtype="float32")
    # upet parses the file name, so a renamed file is refused before it is loaded.
    with pytest.raises(ValueError, match="published PET file name"):
        register(renamed, dtype="float32")

    pet = register(checkpoint, dtype="float32")
    assert register(checkpoint, dtype="float64").fingerprint() != pet.fingerprint()
    checkpoint.write_bytes(b"changed")
    assert register(checkpoint, dtype="float32").fingerprint() != pet.fingerprint()


def test_nequix_and_sevennet_files_fail_closed(tmp_path, monkeypatch):
    """Nequix is cpu float32; SevenNet files are known, and Omni names its task."""
    nqx = tmp_path / "nequix-oam-1-pft.nqx"
    nqx.write_bytes(b"fixture only")
    seven = tmp_path / "seven.pth"
    seven.write_bytes(b"fixture only")

    monkeypatch.setattr(isolated, "_bindings", {})
    probe = isolated._Channel.request

    def fake_metadata(channel, **request):
        response = probe(channel, **request)
        if not request:
            response["packages"].update({"nequix": "test", "sevenn": "test"})
        return response

    monkeypatch.setattr(isolated._Channel, "request", fake_metadata)

    def register(family, source, dtype="float32", **kwargs):
        return calm.Potential.isolated(
            family, prefix=sys.prefix, checkpoint=source, dtype=dtype, **kwargs
        )

    for bad in ({"device": "cuda"}, {"dtype": "float64"}, {"head": "mpa"}):
        with pytest.raises(ValueError, match="cpu, float32 and no head"):
            register("nequix", nqx, **bad)
    with pytest.raises(ValueError, match="nqx"):
        register("nequix", seven)
    assert register("nequix", nqx)

    # An unknown SevenNet file is refused whatever its name.
    with pytest.raises(ValueError, match="SevenNet-Omni"):
        register("sevennet", seven)
    digest = isolated._worker.digest(seven)
    monkeypatch.setitem(isolated._SEVENNET, digest, ("omni", ("mpa", "spice")))
    for head in (None, "pbe"):
        with pytest.raises(ValueError, match="training set: mpa, spice"):
            register("sevennet", seven, head=head)
    mpa = register("sevennet", seven, head="mpa")
    assert register("sevennet", seven, head="spice").fingerprint() != mpa.fingerprint()
    monkeypatch.setitem(isolated._SEVENNET, digest, ("single", ()))
    with pytest.raises(ValueError, match="no head"):
        register("sevennet", seven, head="mpa")



def test_isolated_emt_manifest_keeps_registered_settings(tmp_path, potential):
    manifest = tmp_path / "study.jsonl"
    with calm.open_project(tmp_path / "study", potential=potential) as project:
        project.save(calm.Material.from_ase(crystal()), name="sample")
        project.export_manifest(manifest)
    assert calm.verify_manifest(manifest, potential=potential)["status"] == "match"
