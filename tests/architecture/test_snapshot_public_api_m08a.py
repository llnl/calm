"""Canonical scientific and snapshot API cutover checks."""

import importlib
import json
from pathlib import Path
import subprocess
import sys

import calm
from calm import types


def test_reviewed_symbols_resolve_to_their_owners():
    from typing import get_type_hints

    root = Path(__file__).resolve().parents[2]
    contract = json.loads((root / "engineering/architecture/current-public-contract.json").read_text())
    for namespace, rows in ((calm, contract["exports"]), (types, contract["supporting_types"])):
        for row in rows:
            module, _, name = row["implementation"].rpartition(".")
            obj = getattr(namespace, row["name"])
            assert obj is getattr(importlib.import_module(module), name)
    for name in ("CampaignBuildSelection", "CampaignReport", "CampaignComparison", "CampaignComparisonGroup",
                 "ManualReferenceEvidence"):
        assert getattr(calm, name) is getattr(types, name)
    for name in ("CampaignDeclarationCase", "CampaignDeclarationSettings", "load_structure", "write_structure"):
        assert not hasattr(calm, name)
    assert set(types.ScientificObject.__args__) == {
        calm.Material, calm.Surface, calm.SurfaceCollection, calm.InterfaceCandidate,
        calm.CandidateCollection, calm.InterfaceSearchResult, calm.Interface, calm.BulkOptimizationResult,
        calm.StrainPartitionScan, calm.RegistrySearchResult, calm.RelaxationResult, calm.EnergyResult,
        calm.ReferenceEnergySet, calm.InterfacialEnergyResult,
    }
    assert calm.Project.save.__annotations__["obj"] == "ScientificObject"
    assert calm.Project.load.__annotations__["return"] == "ScientificObject | Campaign | Dataset"
    assert get_type_hints(calm.RegistrySearchResult.trace.fget)["return"] == tuple[types.RegistryProposal, ...]


def test_science_does_not_load_project_infrastructure_or_optional_providers():
    subprocess.run([sys.executable, "-c", """
import sys
import calm
from calm.types import ScientificObject, StrainSample, RegistryProposal
from calm import Material, generate_surfaces, search_interfaces, relax_interface, evaluate_energy
from calm import evaluate_reference_energies, derive_interfacial_energy
for package in ('sqlalchemy', 'matplotlib', 'pandas', 'mace', 'torch', 'matscipy',
                'calm.project.storage', 'calm.project.infrastructure', 'calm.project.snapshot_project',
                'calm.public.project'):
    assert not any(name == package or name.startswith(package + '.') for name in sys.modules), package
"""], check=True)


def test_public_science_and_snapshot_workflow(tmp_path):
    from ase.calculators.emt import EMT

    bulk = calm.Material.from_ase(calm.tutorial_structure("cu"))
    surface = calm.generate_surfaces(bulk, miller=(1, 0, 0), layers=2).one()
    search = calm.search_interfaces(surface, surface, max_supercell_index=1, max_candidates=1,
                                    surface_symmetry_mode="identity_only")
    assert isinstance(search, calm.InterfaceSearchResult)
    interface = search.best.build()
    raw = calm.evaluate_energy(interface, calculator=EMT())
    path = tmp_path / "study"
    with calm.open_project(path) as project:
        assert type(project) is calm.Project
        project.save(raw, name="raw")
        case = calm.CampaignCase("pair", surface, surface, initial_dataset_results=("raw",))
        settings = calm.CampaignSettings(("dataset",), dataset_source="explicit",
                                         dataset_settings=calm.DatasetSettings("calm.raw_energy.v1"))
        campaign = project.create_campaign(name="study", cases=(case,), settings=settings)
        assert isinstance(campaign, calm.Campaign)
        report = campaign.run()
        assert isinstance(report, types.CampaignReport)
        assert report.status == "completed"
        assert isinstance(report.cases[0].dataset, calm.Dataset)
    with calm.open_project(path) as project:
        assert project.load("study").reports()[0].to_rows() == report.to_rows()
        assert project.load("raw").total_energy_eV == raw.total_energy_eV
