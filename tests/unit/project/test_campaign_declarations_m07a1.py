"""M07A1 immutable declarations, preflight, and persisted campaign snapshots."""

from __future__ import annotations

import subprocess
import sys

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.project.campaign_declarations import Campaign
from calm import CampaignBuildSelection, CampaignDeclarationCase as CampaignCase, CampaignDeclarationSettings as CampaignSettings
from calm.public.inputs.potentials import Potential
from calm.public.inputs.settings import BuildSettings, SearchSettings
from calm.public.errors import ProjectPersistenceError


@pytest.fixture(scope="module")
def surfaces():
    from calm.bulk.material import Material
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure
    cu = Material.from_ase(tutorial_structure("cu"))
    ni = Material.from_ase(tutorial_structure("ni"))
    return (
        generate_surfaces(cu, miller=(1, 0, 0), layers=2, vacuum=8.).one(),
        generate_surfaces(ni, miller=(1, 0, 0), layers=2, vacuum=8.).one(),
    )


def test_typed_declarations_are_immutable_and_validate_build_modes(surfaces):
    a, b = surfaces
    dimensions = {"orientation": "100"}
    case = CampaignCase(name="cu-ni", surface_a=a, surface_b=b, dimensions=dimensions,
                        build_settings=BuildSettings(gap=2.4))
    dimensions["orientation"] = "changed"
    assert case.dimensions["orientation"] == "100"
    with pytest.raises(TypeError):
        case.dimensions["x"] = "bad"
    assert CampaignBuildSelection("pareto_top", n=2).mode == "pareto_top"
    assert CampaignBuildSelection("top", n=1, by="d_area").by == "d_area"
    explicit = CampaignBuildSelection("explicit", occurrence_ids=("occ:a", "occ:b"))
    assert explicit.to_dict()["occurrence_ids"] == ["occ:a", "occ:b"]
    with pytest.raises(ValueError):
        CampaignBuildSelection("explicit", occurrence_ids=("occ:a", "occ:a"))
    with pytest.raises(ValueError):
        CampaignSettings(stages=("build",))


def test_campaign_declaration_direct_and_exact_name_resolution_dedup_roundtrip(tmp_path, surfaces):
    a, b = surfaces
    path = tmp_path / "campaign.calm"
    settings = CampaignSettings(stages=("search",), search_settings=SearchSettings(max_atoms=100))
    case_a = CampaignCase(name="pair-1", surface_a=a, surface_b=b, dimensions={"batch": "x"})
    case_b = CampaignCase(name="pair-2", surface_a=a, surface_b=b)
    with calm.open_project(path) as project:
        project.save(a, name="a")
        project.save(b, name="b")
        named = CampaignCase(name="named", surface_a="a", surface_b="b")
        first = project.create_campaign(name="study", cases=(case_a, case_b), settings=settings)
        assert first.cases[0].name == "pair-1"
        loaded = project.load("study")
        assert isinstance(loaded, Campaign)
        assert tuple(case.name for case in loaded.cases) == ("pair-1", "pair-2")
        assert loaded.cases[0].surface_a.scientific_id == a.scientific_id
        assert loaded.effective_settings[0].search_settings.max_atoms == 100
        # A separate declaration proving that exact saved names are resolved at
        # creation time into actual retained Surface dependencies.
        named_campaign = project.create_campaign(name="named-study", cases=(named,), settings=settings)
        assert isinstance(named_campaign.cases[0].surface_a, type(a))
        again = project.create_campaign(name="study", cases=(case_a, case_b), settings=settings)
        assert again.declaration_id == first.declaration_id
        assert len(project.lineage("study").nodes) < 10  # shared surfaces deduplicate
        with pytest.raises(ProjectPersistenceError):
            project.create_campaign(name="study", cases=(case_b,), settings=settings)
        with pytest.raises(ValueError):
            project.create_campaign(name="bad", cases=(case_a, case_a), settings=settings)
    script = (
        "import sys,calm; p=calm.open_project(sys.argv[1]); c=p.load('study'); "
        "print(c.declaration_id,','.join(x.name for x in c.cases)); p.close()"
    )
    result = subprocess.run([sys.executable, "-c", script, str(path)], check=True,
                            capture_output=True, text=True)
    assert result.stdout.strip().endswith("pair-1,pair-2")


def test_preflight_rejects_contradictions_unused_controls_and_missing_prerequisites(surfaces):
    a, b = surfaces
    case = CampaignCase(name="c", surface_a=a, surface_b=b)
    with pytest.raises(ValueError, match="explicit build_selection"):
        CampaignSettings(stages=("search", "build"))
    with pytest.raises(ValueError, match="refine stage"):
        CampaignSettings(stages=("search",), strain_settings=calm.StrainPartitionSettings(
            target_metric="potential_energy_density_eV_per_A2"))
    with pytest.raises(ValueError, match="Potential specification"):
        CampaignSettings(stages=("search", "relax"))
    with pytest.raises(ValueError, match="requires energy_convention"):
        CampaignCase(name="bad", surface_a=a, surface_b=b,
                     reference_settings=calm.ReferenceEnergySettings())
    assert case.name == "c"


def test_creation_and_loading_do_not_initialize_potential_or_execute_calculations(tmp_path, surfaces, monkeypatch):
    a, b = surfaces
    called = []
    def forbidden(*_args, **_kwargs):
        called.append(True)
        raise AssertionError("calculator execution during declaration persistence")
    monkeypatch.setattr(Potential, "calculator", forbidden)
    case = CampaignCase(name="calculator-declared", surface_a=a, surface_b=b)
    settings = CampaignSettings(stages=("search",), search_settings=SearchSettings(max_atoms=100),
                                potential=Potential("ase", "EMT"))
    path = tmp_path / "lazy.calm"
    with calm.open_project(path) as project:
        project.create_campaign(name="lazy", cases=(case,), settings=settings)
        restored = project.load("lazy")
        assert restored.cases[0].potential.to_spec()["model"] == "EMT"
    assert called == []
