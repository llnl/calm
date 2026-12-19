import calm

lif = calm.tutorial_structure("lif")
slabs = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4)
slab = slabs.one(termination_top="LiF", termination_shift=0)
print(slab.n_atoms)
