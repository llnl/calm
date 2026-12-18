import calm

oxide = calm.tutorial_structure("li2o")
slabs = calm.generate_surfaces(oxide, miller=(1, 0, 0), layers=4)
for slab in slabs:
    print(slab.termination_shift, slab.termination_bottom,
          slab.termination_top)

oxygen = slabs.one(termination_bottom="O", termination_shift=1)
