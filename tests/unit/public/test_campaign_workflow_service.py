from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from calm.public.inputs.campaigns import (
    CampaignCase,
    CampaignCaseResult,
    CampaignSettings,
    CampaignWorkflowResult,
)
from calm.public.inputs.settings import (
    BuildSettings,
    EnergyConvention,
    RelaxSettings,
    ReferenceEnergySettings,
    SearchSettings,
)


def test_campaign_case_overrides_roundtrip_and_resolve() -> None:
    case = CampaignCase(
        name="case",
        search_name="search",
        build_top=3,
        build_settings=BuildSettings(alpha=0.25),
        relax_settings=RelaxSettings(fmax=0.02, steps=100),
        energy_backend="mace",
        dataset_name="custom_dataset",
        dimensions={"alpha": "0.25"},
    )

    restored = CampaignCase.from_dict(case.to_dict())
    assert restored == case

    resolved = restored.resolved_settings(
        CampaignSettings(stages=("build", "relax", "energy", "dataset"))
    )
    assert resolved.build_top == 3
    assert resolved.build_settings.alpha == 0.25
    assert resolved.relax_settings.fmax == 0.02
    assert resolved.energy_backend == "mace"


def test_campaign_grid_shares_downstream_search_and_records_dimensions() -> None:
    base = CampaignCase(name="base", search_name="persisted_search")
    cases = CampaignCase.grid(
        base,
        axes={
            "backend": (
                CampaignCase.variant("a", energy_backend="backend-a"),
                CampaignCase.variant("b", energy_backend="backend-b"),
            ),
            "build": (
                CampaignCase.variant("one", build_top=1),
                CampaignCase.variant("two", build_top=2),
            ),
        },
    )

    assert len(cases) == 4
    assert {case.search_name for case in cases} == {"persisted_search"}
    assert len({case.name for case in cases}) == 4
    assert {tuple(sorted(case.dimensions.items())) for case in cases} == {
        (("backend", "a"), ("build", "one")),
        (("backend", "a"), ("build", "two")),
        (("backend", "b"), ("build", "one")),
        (("backend", "b"), ("build", "two")),
    }


def test_campaign_grid_search_axis_gets_unique_search_names() -> None:
    base = CampaignCase(
        name="base",
        search_name="search",
        surface_a="surface:a",
        surface_b="surface:b",
    )
    cases = CampaignCase.grid(
        base,
        axes={
            "strain": (
                CampaignCase.variant(
                    "low",
                    search_settings=SearchSettings(max_principal_strain=0.03),
                ),
                CampaignCase.variant(
                    "high",
                    search_settings=SearchSettings(max_principal_strain=0.08),
                ),
            )
        },
    )

    assert [case.search_name for case in cases] == [
        "search__strain-low",
        "search__strain-high",
    ]
    assert [case.search_settings.max_principal_strain for case in cases] == [0.03, 0.08]


def test_mixed_grid_reuses_each_search_across_downstream_variants() -> None:
    base = CampaignCase(
        name="base",
        search_name="search",
        surface_a="surface:a",
        surface_b="surface:b",
    )
    cases = CampaignCase.grid(
        base,
        axes={
            "strain": (
                CampaignCase.variant(
                    "low",
                    search_settings=SearchSettings(max_principal_strain=0.03),
                ),
                CampaignCase.variant(
                    "high",
                    search_settings=SearchSettings(max_principal_strain=0.08),
                ),
            ),
            "backend": (
                CampaignCase.variant("a", energy_backend="backend-a"),
                CampaignCase.variant("b", energy_backend="backend-b"),
            ),
        },
    )

    assert [case.search_name for case in cases] == [
        "search__strain-low",
        "search__strain-low",
        "search__strain-high",
        "search__strain-high",
    ]


def test_campaign_grid_search_axis_requires_exact_surfaces() -> None:
    base = CampaignCase(name="base", search_name="search")
    with pytest.raises(ValueError, match="require exact surface_a and surface_b"):
        CampaignCase.grid(
            base,
            axes={
                "strain": (
                    CampaignCase.variant(
                        "low",
                        search_settings=SearchSettings(max_principal_strain=0.03),
                    ),
                )
            },
        )


def test_campaign_grid_rejects_conflicting_axes() -> None:
    base = CampaignCase(name="base", search_name="search")
    with pytest.raises(ValueError, match="conflict on 'build_settings'"):
        CampaignCase.grid(
            base,
            axes={
                "alpha": (
                    CampaignCase.variant(
                        "low",
                        build_settings=BuildSettings(alpha=0.2),
                    ),
                ),
                "gap": (
                    CampaignCase.variant("wide", build_settings=BuildSettings(gap=3.0)),
                ),
            },
        )


def test_case_convention_override_clears_campaign_scalar_references() -> None:
    global_convention = EnergyConvention(
        formula="interface_excess_strained_bulk",
        n_interfaces=2,
    )
    manual_references = ReferenceEnergySettings(
        bulk_a_eV_per_formula_unit=-1.0,
        bulk_b_eV_per_formula_unit=-2.0,
        n_formula_units_a=1,
        n_formula_units_b=1,
    )
    case_convention = EnergyConvention(
        formula="work_of_separation_unrelaxed_surfaces",
        n_interfaces=2,
    )
    case = CampaignCase(
        name="case",
        search_name="search",
        energy_convention=case_convention,
    )

    resolved = case.resolved_settings(
        CampaignSettings(
            stages=("energy",),
            energy_convention=global_convention,
            energy_references=manual_references,
        )
    )

    assert resolved.energy_convention == case_convention
    assert resolved.energy_references is None


def test_campaign_settings_calculate_references_without_scalars() -> None:
    settings = CampaignSettings(
        stages=("energy",),
        energy_convention=EnergyConvention(
            formula="interface_excess_strained_bulk",
            n_interfaces=2,
        ),
    )
    settings.validate()
    restored = CampaignSettings.from_dict(settings.to_dict())
    assert restored.energy_convention == settings.energy_convention
    assert restored.energy_references is None


def test_campaign_comparison_groups_and_dense_ranks(tmp_path: Path) -> None:
    campaign = SimpleNamespace(
        name="campaign",
        uid_full="campaign:one",
        id_short="y_one",
    )
    run = SimpleNamespace(uid_full="campaign_run:one", id_short="x_one")
    cases = (
        CampaignCaseResult(
            case=CampaignCase(
                name="a",
                search_name="shared",
                dimensions={"backend": "mace"},
            ),
            status="completed",
            stages={"energy": {"raw_eV_mean": -3.0}},
        ),
        CampaignCaseResult(
            case=CampaignCase(
                name="b",
                search_name="shared",
                dimensions={"backend": "mace"},
            ),
            status="completed",
            stages={"energy": {"raw_eV_mean": -3.0}},
        ),
        CampaignCaseResult(
            case=CampaignCase(
                name="c",
                search_name="shared",
                dimensions={"backend": "chgnet"},
            ),
            status="completed",
            stages={"energy": {"raw_eV_mean": -1.0}},
        ),
    )
    result = CampaignWorkflowResult(
        campaign=campaign,
        run=run,
        cases=cases,
        status="completed",
    )

    comparison = result.comparison()
    assert {
        group.values["dimension_backend"]
        for group in comparison.group_by("dimension_backend")
    } == {
        "mace",
        "chgnet",
    }

    ranked = comparison.rank_by("energy_raw_eV_mean")
    rows = ranked.to_rows()
    assert [row["case_name"] for row in rows] == ["a", "b", "c"]
    assert [row["rank"] for row in rows] == [1, 1, 2]
    assert [
        row["case_name"]
        for row in comparison.best("energy_raw_eV_mean").to_rows()
    ] == [
        "a",
        "b",
    ]

    grouped_ranked = ranked.group_by("dimension_backend")
    assert all(
        group.comparison.rank_metric == "energy_raw_eV_mean"
        for group in grouped_ranked
    )

    output = tmp_path / "comparison.csv"
    ranked.write_table(output)
    assert "energy_raw_eV_mean" in output.read_text(encoding="utf-8")


def test_comparison_ignores_nonfinite_metrics() -> None:
    result = CampaignWorkflowResult(
        campaign=SimpleNamespace(name="campaign"),
        run=SimpleNamespace(uid_full="run"),
        cases=(
            CampaignCaseResult(
                case=CampaignCase(name="finite", search_name="search"),
                status="completed",
                stages={"energy": {"raw_eV_mean": -1.0}},
            ),
            CampaignCaseResult(
                case=CampaignCase(name="nan", search_name="search"),
                status="completed",
                stages={"energy": {"raw_eV_mean": float("nan")}},
            ),
        ),
        status="completed",
    )

    rows = result.comparison().rank_by("energy_raw_eV_mean").to_rows()
    assert [row["rank"] for row in rows] == [1, None]
