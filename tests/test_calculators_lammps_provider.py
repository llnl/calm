from __future__ import annotations

import pytest

from calm.calculators.exceptions import CalculatorSpecError
from calm.calculators.providers import (
    LAMMPSProvider,
    _validate_kwargs_for_callable,
)
from calm.calculators.spec import CalculatorSpec


def test_callable_validation_rejects_silently_dropped_options() -> None:
    def constructor(*, supported=None):
        return supported

    with pytest.raises(CalculatorSpecError, match="unsupported"):
        _validate_kwargs_for_callable(
            constructor,
            {"supported": 1, "unsupported": 2},
        )


def test_lammps_rejects_pair_style_owned_by_model_and_parameters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = LAMMPSProvider()
    monkeypatch.setattr(provider, "is_available", lambda: True)
    spec = CalculatorSpec(
        family="lammps",
        model="eam/alloy",
        options={"parameters": {"pair_style": "lj/cut"}},
    )

    with pytest.raises(CalculatorSpecError, match="either by spec.model"):
        provider.create(spec)


def test_lammps_rejects_duplicate_parameter_locations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = LAMMPSProvider()
    monkeypatch.setattr(provider, "is_available", lambda: True)
    spec = CalculatorSpec(
        family="lammps",
        model="custom",
        options={
            "parameters": {"pair_coeff": ["* * potential.eam Al"]},
            "pair_coeff": ["* * other.eam Al"],
        },
    )

    with pytest.raises(CalculatorSpecError, match="specified both"):
        provider.create(spec)


def test_lammps_backend_aliases_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = LAMMPSProvider()
    monkeypatch.setattr(provider, "is_available", lambda: True)

    for retired in ("lammpsrun", "subprocess", "lammpslib", "inprocess"):
        with pytest.raises(CalculatorSpecError, match="Expected exactly 'run' or 'lib'"):
            provider.create(
                CalculatorSpec(
                    family="lammps",
                    model="custom",
                    options={"backend": retired},
                )
            )


@pytest.mark.parametrize("backend", ["run", "lib"])
@pytest.mark.parametrize("nested", [True, False])
def test_lammps_construction_matches_ase(backend, nested, tmp_path):
    import calm
    from ase.calculators.lammpslib import LAMMPSlib
    from ase.calculators.lammpsrun import LAMMPS

    file = tmp_path / "local.table"
    file.write_bytes(b"tracked")
    pair = dict(pair_style="lj/cut 8.0", pair_coeff=["* * 0.4 2.5"])
    commands = ["pair_style lj/cut 8.0", "pair_coeff * * 0.4 2.5"]
    if backend == "run":
        direct = LAMMPS(**pair, files=[str(file)], keep_alive=False)
        config = pair
    else:
        direct = LAMMPSlib(lmpcmds=commands, keep_alive=False)
        config = dict(lmpcmds=commands)
    options = dict(parameters=pair) if nested else config
    pot = calm.Potential("lammps", "custom", options=dict(
        options, backend=backend, keep_alive=False, parameters_file=str(file),
    ))
    assert pot.check() is True
    calc = pot.calculator()
    try:
        assert type(calc) is type(direct)
        for key in (*config, "keep_alive", "files" if backend == "run" else "lammps_header"):
            assert calc.parameters[key] == direct.parameters[key]
        assert "parameters" not in calc.parameters
        evidence = pot.identity()["resource_sha256"]
        file.write_bytes(b"changed")
        assert pot.identity()["resource_sha256"] != evidence
        file.unlink()
        with pytest.raises(FileNotFoundError):
            pot.check()
    finally:
        calc.clean()
        direct.clean()


@pytest.mark.parametrize("options", [
    {"pair_style": 8}, {"pair_coeff": ["* * 1 1", 2]}, {"files": 1},
    {"parameters": {"files": ["untracked"]}}, {"parameters": {"parameters": "path"}},
    {"parameters": {"keep_alive": True}, "keep_alive": False},
    {"lmpcmds": ["run 0"]}, {"backend": "lib", "lmpcmds": [False]},
    {"backend": "lib", "lmpcmds": ["run 0"], "pair_style": "lj/cut 8"},
    {"backend": "lib", "units": "real", "lmpcmds": ["run 0"]},
    {"backend": "lib", "parameters": {"units": "real"}},
])
def test_lammps_rejects_ambiguous_or_malformed_inputs(options):
    with pytest.raises(CalculatorSpecError):
        LAMMPSProvider().create(CalculatorSpec(family="lammps", model="custom", options=options))


def _potential_files(first, second=None, work=None):
    import calm

    options = {"files": [str(first)], "pair_coeff": ["* * alloy.eam Al Ag"]}
    if second is not None:
        options["parameters_file"] = str(second)
    if work is not None:
        options["tmp_dir"] = str(work)
    return calm.Potential("lammps", "eam/alloy", options=options)


@pytest.mark.parametrize("action", ["check", "calculator"])
@pytest.mark.parametrize("collision", ["existing", "same", "source", "hardlink", "symlink", "dangling"])
def test_lammps_never_overwrites_a_staging_target(tmp_path, collision, action):
    from calm.calculators.exceptions import CalculatorError

    first = tmp_path / "first.table"
    second = tmp_path / "alloy.eam"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    work = tmp_path / "run"
    work.mkdir()
    dest = work / second.name
    if collision == "source":
        work = tmp_path
    elif collision == "hardlink":
        dest.hardlink_to(first)
    elif collision in {"symlink", "dangling"}:
        dest.symlink_to(first if collision == "symlink" else tmp_path / "missing")
    else:
        dest.write_bytes(b"second" if collision == "same" else b"existing")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    with pytest.raises(CalculatorError, match="staging|destination"):
        getattr(_potential_files(first, second, work), action)()
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert dest.is_symlink() == (collision in {"symlink", "dangling"})


@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_lammps_rejects_duplicate_staged_names_before_copying(tmp_path, explicit, reverse):
    files = [tmp_path / folder / "alloy.eam" for folder in ("one", "two")]
    for file in files:
        file.parent.mkdir()
        file.write_text(file.parent.name)
    work = tmp_path / "work" if explicit else None
    if reverse:
        files.reverse()
    pot = _potential_files(*files, work)
    for create in (pot.check, pot.calculator):
        with pytest.raises(CalculatorSpecError, match="alloy.eam"):
            create()
    assert not (tmp_path / "work").exists()
    assert all(file.read_text() == file.parent.name for file in files)


@pytest.mark.parametrize("explicit", [False, True])
def test_lammps_concurrent_private_staging(tmp_path, explicit):
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path

    work = tmp_path / "run" if explicit else None
    files = [tmp_path / folder / "alloy.eam" for folder in ("one", "two")]
    for file in files:
        file.parent.mkdir()
        file.write_text(file.parent.name)
    pots = [_potential_files(file, work=work) for file in files]
    with ThreadPoolExecutor(2) as pool:
        assert all(pool.map(lambda p: p.check(), pots))
        calcs = list(pool.map(lambda p: p.calculator(), pots))
    paths = [Path(calc.parameters["tmp_dir"]) for calc in calcs]
    try:
        assert paths[0] != paths[1]
        for folder, file, pot in zip(paths, files, pots, strict=True):
            assert (folder / file.name).read_bytes() == file.read_bytes()
            assert set(pot.identity()["resource_sha256"]) == {str(file)}
            if explicit:
                assert folder.parent == work.resolve()
    finally:
        for calc in calcs:
            calc.clean()
    assert all(not path.exists() for path in paths)
    assert all(file.read_text() == file.parent.name for file in files)
    if explicit:
        assert not list(work.iterdir())


def test_lammps_staging_failure_cleans_only_owned_files(tmp_path, monkeypatch):
    from calm.calculators.exceptions import CalculatorBuildError

    first = tmp_path / "alloy.eam"
    first.write_bytes(b"source")
    other = tmp_path / "late.table"
    other.write_bytes(b"second")
    work = tmp_path / "run"
    work.mkdir()
    existing = work / "keep"
    existing.write_bytes(b"preserved")
    import shutil

    copy = shutil.copyfileobj

    def fail_second(source, target, *args, **kwargs):
        if source.name == str(other):
            raise OSError("injected copy failure")
        return copy(source, target, *args, **kwargs)

    monkeypatch.setattr(shutil, "copyfileobj", fail_second)
    with pytest.raises(CalculatorBuildError, match="injected"):
        _potential_files(first, other, work).check()
    assert list(work.iterdir()) == [existing]
    assert existing.read_bytes() == b"preserved"
    assert first.read_bytes() == b"source" and other.read_bytes() == b"second"


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("command", [
    "pair_modify shift yes", "pair_modify mix arithmetic", "special_bonds lj 0 0 0.5",
])
def test_run_refuses_unwritten_commands_but_lib_preserves_them(nested, command, tmp_path):
    import calm

    key, value = command.split(" ", 1)
    settings = {key: value}
    pair = ["pair_style lj/cut 8.0", "pair_coeff * * 0.4 2.5"]
    work = tmp_path / "work"
    request = calm.Potential("lammps", "lj/cut 8.0", options={
        "pair_coeff": ["* * 0.4 2.5"], "tmp_dir": str(work),
        **({"parameters": settings} if nested else settings),
    })
    for create in (request.check, request.calculator):
        with pytest.raises(CalculatorSpecError, match=f"{key}.*lmpcmds"):
            create()
    assert not work.exists()
    library = calm.Potential("lammps", "custom", options={
        "backend": "lib", "lmpcmds": [*pair, command],
    })
    assert library.check()
    calc = library.calculator()
    try:
        assert calc.parameters["lmpcmds"] == [*pair, command]
    finally:
        calc.clean()


@pytest.mark.parametrize("nested", [False, True])
def test_lammps_run_writes_requested_interactions(nested):
    from io import StringIO
    from ase import Atoms
    from ase.calculators.lammps import Prism, write_lammps_in
    from ase.calculators.lammpsrun import LAMMPS
    import calm

    atoms = Atoms("Ar2", positions=[(3, 4, 5), (7, 4, 5)], cell=[24] * 3, pbc=True)

    def render(calc):
        try:
            calc.atoms = atoms.copy()
            calc.set_missing_parameters()
            stream = StringIO()
            write_lammps_in(stream, calc.parameters, atoms, Prism(atoms.cell),
                            lammps_data="data", lammps_trj="traj")
            return stream.getvalue()
        finally:
            calc.clean()

    for epsilon in (.4, .8):
        args = dict(pair_style="lj/cut 8.0", pair_coeff=[f"* * {epsilon} 2.5"], neighbor="2.0 bin")
        options = {"parameters": args} if nested else args
        request = calm.Potential("lammps", "custom", options=options)
        assert request.check()
        text = render(request.calculator())
        assert text == render(LAMMPS(**args))
        assert [line.strip() for line in text.splitlines()
                if line.startswith(("pair_", "special_bonds", "neighbor "))] == [
            "neighbor 2.0 bin", "pair_style lj/cut 8.0", f"pair_coeff * * {epsilon} 2.5",
        ]


def test_file_free_run_owns_only_its_private_directory(tmp_path):
    from pathlib import Path
    import calm

    sentinel = tmp_path / "sentinel"
    sentinel.write_text("keep")
    pot = calm.Potential("lammps", "lj/cut 8", options={
        "pair_coeff": ["* * 0.4 2.5"], "tmp_dir": str(tmp_path),
    })
    first, second = pot.calculator(), pot.calculator()
    a, b = (Path(calc.parameters["tmp_dir"]) for calc in (first, second))
    assert a.parent == b.parent == tmp_path.resolve() and a != b
    first.clean()
    assert not a.exists() and b.exists()
    second.clean()
    assert sentinel.read_text() == "keep"


def test_lammps_constructor_failure_after_staging(tmp_path, monkeypatch):
    from pathlib import Path
    from ase.calculators.lammpsrun import LAMMPS
    from calm.calculators.exceptions import CalculatorBuildError

    first, second = tmp_path / "first", tmp_path / "alloy.eam"
    first.write_bytes(b"a")
    second.write_bytes(b"b")
    work = tmp_path / "work"
    work.mkdir()
    keep = work / "sentinel"
    keep.write_bytes(b"keep")

    def fail(self, **kwargs):
        stage = Path(kwargs["tmp_dir"])
        assert (stage / "first").read_bytes() == b"a"
        assert (stage / second.name).read_bytes() == b"b"
        raise OSError("constructor failed")

    monkeypatch.setattr(LAMMPS, "__init__", fail)
    with pytest.raises(CalculatorBuildError, match="constructor failed"):
        _potential_files(first, second, work).calculator()
    assert list(work.iterdir()) == [keep]
    assert keep.read_bytes() == b"keep"
    assert first.read_bytes() == b"a" and second.read_bytes() == b"b"


def test_managed_lammps_staging_rejects_linked_parent(tmp_path):
    import calm

    source = tmp_path / "alloy.eam"
    source.write_bytes(b"unchanged")
    real = tmp_path / "real"
    real.mkdir()
    linked = tmp_path / "link"
    linked.symlink_to(real, target_is_directory=True)
    pot = _potential_files(source, work=linked)
    material = calm.Material.from_ase(calm.tutorial_structure("cu"))
    with pytest.raises(CalculatorSpecError, match="symbolic link"):
        material.single_point(potential=pot, properties=("energy",))
    assert not list(real.iterdir())
    assert source.read_bytes() == b"unchanged"


@pytest.mark.parametrize("backend", ["run", "lib"])
@pytest.mark.parametrize("form", ["bare", "missing-shadow", "absolute", "tilde"])
def test_lammps_binds_pair_coeff_to_verified_private_file(tmp_path, monkeypatch, backend, form):
    import shlex
    from pathlib import Path

    import calm
    from calm.calculators.runtime import resolve_calculator

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    source = tmp_path / "declared" / "model.eam"
    source.parent.mkdir()
    source.write_bytes(b"A")
    if form != "missing-shadow":
        (tmp_path / "model.eam").write_bytes(b"B")
    declaration = str(source)
    if form == "tilde":
        declaration = "~/declared/model.eam"
        shadow = tmp_path / declaration
        shadow.parent.mkdir(parents=True)
        shadow.write_bytes(b"C")
    token = declaration if form == "absolute" else source.name
    coeff = f"* * {token} Cu"
    options = dict(files=[declaration], backend=backend)
    if backend == "lib":
        options["lmpcmds"] = ["pair_style eam/alloy", f"pair_coeff {coeff}", "pair_modify shift no"]
    else:
        options["parameters"] = dict(pair_style="eam/alloy", pair_coeff=[coeff])
    pot = calm.Potential("lammps", "custom", options=options)
    before = pot.to_spec()
    with resolve_calculator(potential=pot) as resolved:
        params = resolved.calculator.parameters
        line = params["pair_coeff"][0] if backend == "run" else params["lmpcmds"][1].removeprefix("pair_coeff ")
        staged = Path(shlex.split(line)[2])
        assert staged.is_absolute() and staged != source and staged.read_bytes() == b"A"
        assert resolved.evidence["resource_sha256"] == pot.identity()["resource_sha256"]
        if backend == "lib":
            assert params["lmpcmds"][-1] == "pair_modify shift no"
        source.write_bytes(b"replaced")
        assert staged.read_bytes() == b"A"
    assert not staged.exists()
    assert pot.to_spec() == before


@pytest.mark.parametrize("backend", ["run", "lib"])
def test_lammps_binds_both_mliap_operands(tmp_path, backend):
    import shlex
    from pathlib import Path

    import calm
    from calm.calculators.runtime import resolve_calculator

    model = tmp_path / "model file"
    descriptor = tmp_path / "descriptor"
    model.write_bytes(b"model")
    descriptor.write_bytes(b"descriptor")
    style = f'mliap descriptor sna "{descriptor}" model nn "{model.name}"'
    potential = calm.Potential("lammps", style, options=dict(
        backend=backend, files=[str(model)], parameters_file=str(descriptor),
        pair_coeff=["* * Cu"],
    ))
    with resolve_calculator(potential=potential) as resolved:
        params = resolved.calculator.parameters
        line = params["pair_style"] if backend == "run" else params["lmpcmds"][0].removeprefix("pair_style ")
        args = shlex.split(line)
        d, m = Path(args[3]), Path(args[6])
        assert d.parent == m.parent != tmp_path
        assert (d.read_bytes(), m.read_bytes()) == (b"descriptor", b"model")
    assert not d.parent.exists()


@pytest.mark.parametrize("timing", ["before-copy", "during-copy"])
def test_lammps_rejects_resource_change_and_cleans_stage(tmp_path, monkeypatch, timing):
    import shutil

    import calm.calculators.providers as providers

    source = tmp_path / "alloy.eam"
    source.write_bytes(b"old")
    work = tmp_path / "work"
    if timing == "before-copy":
        hash_file = providers.resource_sha256

        def replace_before_copy(path):
            if path == source:
                source.write_bytes(b"new")
            return hash_file(path)

        monkeypatch.setattr(providers, "resource_sha256", replace_before_copy)
    else:
        copy_file = shutil.copyfileobj

        def replace_during_copy(stream, target):
            source.write_bytes(b"new")
            copy_file(stream, target)

        monkeypatch.setattr(shutil, "copyfileobj", replace_during_copy)
    with pytest.raises(CalculatorSpecError, match="changed"):
        _potential_files(source, work=work).check()
    assert source.read_bytes() == b"new"
    assert not list(work.iterdir())


@pytest.mark.parametrize(("style", "operand"), [
    ("eam/alloy", "undeclared.eam"),
    ("eam/alloy", "./shadow/alloy.eam"),
    ("eam/alloy", "${potential}"),
    ("hybrid eam/alloy lj/cut 8", "alloy.eam"),
    ("mliap model unknown alloy.eam descriptor sna alloy.eam", "Cu"),
])
def test_lammps_refuses_unbound_commands(tmp_path, style, operand):
    import calm

    source = tmp_path / "alloy.eam"
    source.write_bytes(b"A")
    work = tmp_path / "work"
    potential = calm.Potential("lammps", style, options=dict(
        files=[str(source)], pair_coeff=[f"* * {operand}"], tmp_dir=str(work),
    ))
    with pytest.raises(CalculatorSpecError, match="LAMMPS"):
        potential.check()
    assert not list(work.iterdir())
