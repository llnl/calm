"""Run in a fresh directory with CALM and the example dependencies installed."""

import calm

material = calm.Material.from_ase(calm.tutorial_structure("cu"))
print(material.formula, material.scientific_id)
atoms = material.to_ase()  # detached ASE Atoms

from ase.constraints import FixAtoms  # noqa: E402 - follows the manual’s notebook sequence

source = calm.tutorial_structure("cu")
source.set_tags([7] * len(source))
source.info["sample"] = {"runs": [1, 2]}
source.set_constraint(FixAtoms(indices=list(range(len(source)))))
tagged = calm.Material.from_ase(source)
print(tagged.to_ase().info["sample"])
print(tagged.primitive_atoms().get_tags())
print(tagged.standardization["property_transfer"])

parent = calm.Material.from_ase(source, property_policy="original_only")
slab = calm.generate_surfaces(parent, miller=(1, 0, 0), layers=2).one()
print(slab.material.to_ase().get_tags())

bulk = material.characterize()
primitive = material.characterize(frame="primitive")
print(bulk["composition"], bulk["mass_density_g_cm3"], bulk["units"])
print(primitive["n_atoms"], primitive["cell_volume_A3"])

faces = calm.generate_surfaces(
    calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
)
for face in faces.characterize():
    print(face["termination_top"], face["termination_bottom"], face["area_A2"])
    print(face["bulk_formula_units"], face["excess_composition"])

potential = calm.Potential(family="ase", model="EMT")
result = calm.optimize_bulk(
    material,
    potential=potential,
    settings=calm.BulkOptimizationSettings(
        fmax=0.03,
        steps=500,
        relax_cell=True,
    ),
)
if not result.converged:
    raise RuntimeError(result.termination_reason)
optimized = result.material

with calm.open_project("material-study.calm", potential=potential) as project:
    project.save(material, name="cu-reference")
    project.save(result, name="cu-optimized-result")
    project.save(optimized, name="cu-optimized")
