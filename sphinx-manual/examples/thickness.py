"""Run in a fresh directory with CALM and the example dependencies installed."""

import calm

material = calm.Material.from_ase(calm.tutorial_structure("lif"))
surfaces = calm.generate_surfaces(
    material,
    miller=(1, 0, 0),
    layers=4,
)
for slab in surfaces:
    print(slab.termination_shift, slab.termination_bottom, slab.termination_top)

surface_a = surfaces.one(termination_top="LiF", termination_shift=0)
print(surface_a.miller, surface_a.termination_top)
print(surface_a.generation["construction"])

li2o = calm.Material.from_ase(calm.tutorial_structure("li2o"))
surface_b = calm.generate_surfaces(
    li2o, miller=(1, 0, 0), layers=4
).one(termination_bottom="O", termination_shift=1)

import calm  # noqa: E402 - follows the manual’s notebook sequence

oxide = calm.tutorial_structure("li2o")
rows = calm.preview_thickness(oxide, miller=(1, 1, 1), thickness=7.0)
for row in rows:
    print(row["termination_shift"], row["minimum"]["layers"],
          row["exact"]["layers"], row["generation"]["layers"])

search = calm.search_interfaces(surface_a, surface_b)

with calm.open_project("interface-study.calm") as project:
    project.save(material, name="lif")
    project.save(surface_a, name="lif-100-top-lif")
    project.save(li2o, name="li2o")
    project.save(surface_b, name="li2o-100-bottom-o")

import calm  # noqa: E402 - follows the manual’s notebook sequence

cu = calm.generate_surfaces(calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=2).one()
ni = calm.generate_surfaces(calm.tutorial_structure("ni"), miller=(1, 1, 1), layers=2).one()
matches = calm.search_interfaces(cu, ni, max_principal_strain=0.07, max_supercell_index=3)
bicrystal = matches.best.build(alpha=0.5, gap=2.4, translation=(0.2, 0.35))
print(bicrystal.to_ase().cell)

import calm  # noqa: E402 - follows the manual’s notebook sequence

cu_bulk = calm.tutorial_structure("cu")
ni = calm.generate_surfaces(calm.tutorial_structure("ni"), miller=(1, 1, 1), layers=3).one()
series = []
for steps in (3, 6, 9):
    cu = calm.generate_surfaces(cu_bulk, miller=(1, 1, 1), layers=steps).one()
    matches = calm.search_interfaces(
        cu, ni, max_supercell_index=1, max_principal_strain=0.05,
        surface_symmetry_mode="identity_only",
    )
    (match,) = [
        candidate for candidate in matches.candidates
        if candidate.supercell_a.tolist() == [[1, 1], [0, 1]]
        and candidate.supercell_b.tolist() == [[-1, 0], [-1, -1]]
    ]
    model = match.build(alpha=0.5, gap=2.4, translation=(0.0, 0.0))
    series.append(model)
    phase = cu.generation["construction"]["parent_phase_steps"]
    print(steps, phase, round(cu.thickness, 3), len(model.to_ase()))

import calm  # noqa: E402 - follows the manual’s notebook sequence

cu_bulk = calm.tutorial_structure("cu")
try:
    calm.generate_surfaces(cu_bulk, miller=(2, 1, 0), thickness=7.5)
except ValueError as error:
    print(error)

isolated = calm.generate_surfaces(
    calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=2, vacuum=8.0
).one()
calm.export(isolated, "Cu111.POSCAR", metadata="json")
