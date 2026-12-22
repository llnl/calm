import calm

lif = calm.tutorial_structure("lif")
oxide = calm.tutorial_structure("li2o")
a = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4).one(
    termination_top="LiF", termination_shift=0
)
b = calm.generate_surfaces(oxide, miller=(1, 0, 0), layers=4).one(
    termination_bottom="O", termination_shift=1
)

search = calm.search_interfaces(
    a, b, max_supercell_index=12, max_principal_strain=0.15,
    max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
)
match = search.top(1)[0]
print(match.k_a, match.k_b, round(match.max_principal_strain, 5))

interface = match.build(alpha=0.5, gap=1.5)
atoms = interface.to_ase()
print(len(atoms), atoms.cell.lengths().round(4))
atoms.write("POSCAR", format="vasp", sort=True)
