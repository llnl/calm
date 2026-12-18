"""Run in a fresh directory with CALM and the example dependencies installed."""

import calm

lif = calm.tutorial_structure("lif")
oxide = calm.tutorial_structure("li2o")
a = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4).one(
    termination_top="LiF", termination_shift=0
)
b = calm.generate_surfaces(oxide, miller=(1, 0, 0), layers=4).one(
    termination_bottom="O", termination_shift=1
)

for slab in (a, b):
    print(slab.n_atoms, slab.termination_bottom, slab.termination_top,
          round(slab.thickness, 3))

search = calm.search_interfaces(
    a, b, max_principal_strain=0.15, max_supercell_index=12,
    max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
)
print(search.n_admitted, search.n_retained, len(search.pareto))
match = search.top(1)[0]
print(match.k_a, match.k_b, match.n_atoms_estimate)

print(search.n_accepted_correspondences, search.n_admitted, search.n_retained)
print(match.source_provenance["source_count"], match.source_provenance["repeat_indices"])
