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

source = match.source_provenance
print(source["representative_source_H_A"])
print(source["representative_source_H_B"])
print(source["source_index_pairs"])

for pair in sorted(search.pareto, key=lambda c: c.n_atoms_estimate):
    print(pair.n_atoms_estimate, f"{pair.max_principal_strain:.5f}",
          f"{pair.score:.4f}")

interface = match.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
assert interface.candidate.occurrence_id == match.occurrence_id

atoms = interface.to_ase()
print(interface.stage, interface.n_atoms, round(interface.area_A2, 2))
print(atoms.cell.lengths().round(4).tolist())
print(interface.gap, interface.periodic_gap)

import numpy as np  # noqa: E402 - follows the manual’s notebook sequence

match = interface.candidate
for slab, rotation in ((match.surface_a, match.rotation_a), (match.surface_b, match.rotation_b)):
    R0 = np.asarray(slab.transforms["R_conv_to_slab"])
    R = np.eye(3)
    R[:2, :2] = rotation
    print((R0.T @ R.T @ [1., 0., 0.]).round(6).tolist())
