"""Scientific controls for the v3 result comparison projections."""

from __future__ import annotations

from collections import Counter
import json

import numpy as np
import pytest
from ase.calculators.emt import EMT

pytest.importorskip("sqlalchemy")

import calm
from calm.interface.energy.standalone import (
    derive_interfacial_energy,
    evaluate_reference_energies,
)
from calm.interface.settings import EnergyConvention
from calm.project.storage.comparisons import result_fields, result_source
from tests.unit.project import test_snapshot_codecs_m06b3c

cu_ni_interface = test_snapshot_codecs_m06b3c.cu_ni_interface


def _rows(path):
    fields = ", ".join(f"{expr} AS {key}" for key, expr in result_fields().items())
    with (
        calm.open_project(path, read_only=True) as project,
        project._store._reader() as conn,
    ):
        rows = (
            conn.exec_driver_sql(
                f"SELECT n.name, {fields} FROM snapshots s {result_source()} "
                "JOIN names n ON n.content_id=s.content_id"
            )
            .mappings()
            .all()
        )
    assert len(rows) == len({row["name"] for row in rows})
    return {row["name"]: row for row in rows}


def test_raw_and_derived_projections(tmp_path, cu_ni_interface):
    target = cu_ni_interface
    atoms = target.to_ase()
    atoms.calc = EMT()
    total = atoms.get_potential_energy()
    raw = calm.evaluate_energy(target, calculator=EMT())
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    refs = evaluate_reference_energies(target, convention=convention, calculator=EMT())
    excess = derive_interfacial_energy(raw, refs, convention=convention)
    with calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as project:
        project.save(raw, name="raw")
        project.save(refs, name="references")
        project.save(excess, name="excess")

    rows = _rows(tmp_path)
    assert all(rows["references"][key] is None for key in result_fields())
    a, b = rows["raw"], rows["excess"]
    assert (a["quantity"], a["unit"]) == ("total_energy", "eV")
    assert a["total_energy_eV"] == pytest.approx(total)
    assert a["value_J_per_m2"] is None and b["total_energy_eV"] is None
    area = np.linalg.norm(np.cross(atoms.cell[0], atoms.cell[1]))
    reference = sum(
        r.energy_eV_per_formula_unit * r.n_formula_units for r in refs.references
    )
    assert (b["quantity"], b["unit"]) == (excess.quantity, "J/m²")
    assert b["value_J_per_m2"] == pytest.approx(
        (total - reference) / (2 * area) * 16.02176634
    )
    first, second = (json.loads(row["comparison_group"]) for row in (a, b))
    assert first["calculator"] == second["calculator"]
    assert first["calculator"]["model"] == "EMT"
    assert first["composition"] == {
        str(z): n for z, n in Counter(atoms.numbers).items()
    }
    assert first["reference_a"] is None and first["convention"] is None
    assert second["reference_a"] != second["reference_b"]
    assert second["convention"] == convention.to_dict()
    assert second["n_interfaces"] == 2
    assert second["denominator_A2"] == pytest.approx(2 * area)


def test_relaxation_protocol_separates_raw_totals(tmp_path, cu_ni_interface):
    with calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as project:
        for fmax in (10.0, 12.0):
            relaxed = calm.relax_interface(
                cu_ni_interface, calculator=EMT(), fmax=fmax, steps=2
            )
            assert relaxed.converged
            raw = calm.evaluate_energy(relaxed.interface, calculator=EMT())
            project.save(raw, name=str(fmax))
    rows = _rows(tmp_path)
    for limit, row in rows.items():
        group = json.loads(row["comparison_group"])
        assert group["stage"] == "relaxed"
        assert group["relaxation_protocol"]
        assert group["relaxation_settings"]["fmax"] == float(limit)
    assert rows["10.0"]["comparison_group"] != rows["12.0"]["comparison_group"]


def test_labelled_groups_and_explicit_cross_group_sort(tmp_path, cu_ni_interface):
    with calm.open_project(tmp_path, potential=calm.Potential("ase", "EMT")) as p:
        raw = calm.evaluate_energy(cu_ni_interface, calculator=EMT())
        p.save(raw, name="total")
        values = {}
        for formula in (
            "interface_excess_strained_bulk",
            "work_of_separation_unrelaxed_surfaces",
        ):
            convention = EnergyConvention(formula, n_interfaces=2)
            refs = evaluate_reference_energies(
                cu_ni_interface, convention=convention, calculator=EMT()
            )
            derived = derive_interfacial_energy(raw, refs, convention=convention)
            p.save(derived, name=formula)
            values[derived.quantity] = derived.value_J_per_m2
        results = p.results()
        with pytest.raises(ValueError, match="Unsupported"):
            results.order_by("energy")
        with pytest.raises(ValueError, match="unit"):
            results.where("total_energy_eV", "<", 1, unit="J/m²")
        with pytest.raises(ValueError, match="unit"):
            results.where("value_J_per_m2", "<", 1, unit="eV")
        grouped = results.where("unit", "==", "J/m²").order_by("value_J_per_m2")
        rows = [grouped.page(offset=i, limit=1)[0] for i in range(2)]
        assert {r.details["quantity"] for r in rows} == set(values)
        assert len({r.details["comparison_label"] for r in rows}) == 2
        for r in rows:
            assert r.details["group_size"] == 1
            assert r.details["comparison_label"] in r.label
            assert r.details["comparison_group"]["calculator"]["model"] == "EMT"
            with pytest.raises(TypeError):
                r.details["comparison_group"]["calculator"]["model"] = "other"
            r.to_dict()["comparison_group"]["calculator"]["model"] = "other"
            assert r.details["comparison_group"]["calculator"]["model"] == "EMT"
        across = results.order_by("value_J_per_m2", across_groups=True).page()
        assert [r.details["value_J_per_m2"] for r in across[:2]] == sorted(
            values.values()
        )
        assert all(r.details["value_J_per_m2"] is None for r in across[2:])
        assert results.where("total_energy_eV", "is_present").count() == 1
        assert (
            results.where("total_energy_eV", "is_missing").count()
            == results.count() - 1
        )
        assert (
            results.where(
                "value_J_per_m2", ">=", min(values.values()), unit="J/m²"
            ).count()
            == 2
        )
