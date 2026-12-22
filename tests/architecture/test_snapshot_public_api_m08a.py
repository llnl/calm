"""Canonical scientific and snapshot API cutover checks."""

import importlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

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
    assert calm.ManualReferenceEvidence is types.ManualReferenceEvidence
    for name in ("CampaignDeclarationCase", "CampaignDeclarationSettings", "load_structure", "write_structure"):
        assert not hasattr(calm, name)
    assert set(types.ScientificObject.__args__) == {
        calm.Material, calm.Surface, calm.SurfaceCollection, calm.InterfaceCandidate,
        calm.CandidateCollection, calm.InterfaceSearchResult, calm.Interface, calm.BulkOptimizationResult,
        calm.StrainPartitionScan, calm.RegistrySearchResult, calm.RelaxationResult, calm.EnergyResult,
        calm.ReferenceEnergySet, calm.InterfacialEnergyResult,
    }
    assert calm.Project.save.__annotations__["obj"] == "ScientificObject | Inventory | refinement.RefinementPlan"
    assert calm.Project.load.__annotations__["return"] == "ScientificObject | Inventory | Selection | refinement.RefinementPlan"
    selection = get_type_hints(calm.Project.create_selection)["return"]
    assert selection.__name__ == "Selection"
    assert get_type_hints(selection.refresh) == {"name": str, "return": selection}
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
                 'calm.project.snapshot_project'):
    assert not any(name == package or name.startswith(package + '.') for name in sys.modules), package
"""], check=True)


@pytest.mark.parametrize("with_project", [False, True], ids=["science", "snapshot"])
def test_canonical_workflow_runs_with_obsolete_infrastructure_blocked(tmp_path, with_project):
    # Raise an AssertionError, not an ImportError that a fallback could swallow.
    subprocess.run([sys.executable, "-c", """
import importlib.abc
from pathlib import Path
import sys

blocked = (
    'calm.project.bootstrap', 'calm.project.runtime', 'calm.project.application',
    'calm.project.infrastructure', 'calm.project.ports', 'calm.project.presentation',
    'calm.project.domain.models',
    'calm.project.domain.schema', 'calm.project.identity_v2',
)
with_project = sys.argv[1] == 'True'
if not with_project:
    blocked += ('sqlalchemy', 'calm.project.storage', 'calm.project.snapshot_project')

class BlockLegacy(importlib.abc.MetaPathFinder):
    attempts = []

    def find_spec(self, fullname, path=None, target=None):
        if any(fullname == prefix or fullname.startswith(prefix + '.') for prefix in blocked):
            self.attempts.append(fullname)
            raise AssertionError(f'Unexpected infrastructure import: {fullname}')

blocker = BlockLegacy()
sys.meta_path.insert(0, blocker)

from ase.calculators.emt import EMT
import calm

potential = calm.Potential('ase', 'EMT', options={'asap_cutoff': False})
bulk = calm.optimize_bulk(calm.Material.from_ase(calm.tutorial_structure('cu')), potential=potential)
assert bulk.converged
surface = calm.generate_surfaces(bulk.material, miller=(1, 0, 0), layers=2).one()
search = calm.search_interfaces(surface, surface, max_supercell_index=1, max_candidates=1,
                                surface_symmetry_mode='identity_only')
assert search.complete and search.verify_identity()
built = search.best.build()
relaxation = calm.relax_interface(built, potential=potential, fmax=.5, steps=100)
assert relaxation.converged
raw = calm.evaluate_energy(relaxation.interface, potential=potential)
atoms = relaxation.interface.to_ase()
atoms.calc = EMT()
assert abs(raw.total_energy_eV - atoms.get_potential_energy()) <= 1e-12

if with_project:

    path = Path(sys.argv[2]) / 'study'
    with calm.open_project(path, potential=potential) as project:
        project.save(search, name='search')
        project.save(raw, name='raw')
        raw_id = project.lineage('raw').root_content_id
    with calm.open_project(path) as project:
        assert project.lineage('raw').root_content_id == raw_id
        assert project.load('raw').total_energy_eV == raw.total_energy_eV
        assert project.load('search').verify_identity()
        assert project.load('search').scientific_id == search.scientific_id

assert not blocker.attempts, blocker.attempts
""", str(with_project), str(tmp_path)], check=True, timeout=60)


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
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        assert type(project) is calm.Project
        project.save(raw, name="raw")
    with calm.open_project(path) as project:
        assert project.calculate(interface).total_energy_eV == raw.total_energy_eV
        assert project.calculate(interface, reuse=True).total_energy_eV == raw.total_energy_eV
        assert project.history()[-1]["reuse"]["source"]
        assert project.load("raw").total_energy_eV == raw.total_energy_eV
