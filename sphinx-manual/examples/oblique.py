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

import numpy as np  # noqa: E402 - follows the manual’s notebook sequence

pairs = [p for p in search.candidates if (p.k_a, p.k_b) == (8, 6)]
(oblique,) = [
    p for p in pairs
    if p.supercell_a.tolist() == [[1, -3], [2, 2]]
    and p.supercell_b.tolist() == [[-2, -1], [0, -3]]
]
print(len(pairs), oblique.n_atoms_estimate, oblique.is_pareto)

SA = oblique.rotation_a @ a.to_ase().cell.array[:2, :2].T @ oblique.supercell_a
SB = oblique.rotation_b @ b.to_ase().cell.array[:2, :2].T @ oblique.supercell_b
for line in ([1, 0], [0, 1], [1, 1], [-1, 1]):
    la = np.linalg.norm(SA @ line)
    lb = np.linalg.norm(SB @ line)
    print(f"{la:.4f}  {lb:.4f}  {np.log(lb / la):+.5f}")

F = SB @ np.linalg.inv(SA)
left, stretches, vt = np.linalg.svd(F)
angles = np.degrees(np.arctan2(vt[:, 1], vt[:, 0])) % 180
for angle, stretch in zip(angles, stretches):
    print(f"{angle:.3f}  {stretch:.5f}  {np.log(stretch):+.5f}")
assert np.allclose(np.sort(np.log(stretches)), np.sort(oblique.principal_strains))
E = vt.T @ np.diag(np.log(stretches)) @ vt
print(f"E11 = {E[0, 0]:.5f}, E12 = {E[0, 1]:.5f}")

joined = oblique.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
assert joined.candidate.occurrence_id == oblique.occurrence_id
X = joined.to_ase().cell.array[:2, :2].T
for side, basis, axes in (("A", SA, vt.T), ("B", SB, left)):
    deform = joined.strain_state[f"F_{side}"][:2, :2]
    assert np.allclose(deform @ basis, X)
    strains = np.log(np.linalg.norm(deform @ axes, axis=0))
    print(side, f"{strains[0]:+.5f}", f"{strains[1]:+.5f}")
print(joined.n_atoms, f"{joined.area_A2:.4f}", joined.gap, joined.periodic_gap)

def oxygen_sites(pair, q):
    model = pair.build(alpha=0.5, gap=1.5, translation=q)
    atoms = model.to_ase()
    upper = model.side_b_indices
    z = atoms.positions[upper, 2]
    bottom = upper[np.isclose(z, z.min())]
    assert set(atoms.numbers[bottom]) == {8}
    xy = atoms.get_scaled_positions()[bottom, :2]
    return {tuple(site) for site in xy.round(8) % 1}

for pair in (match, oblique):
    initial = oxygen_sites(pair, (0, 0))
    shifts = [(0, 0.5), (0.5, 0), (0, 1)]
    counts = [len(initial & oxygen_sites(pair, q)) for q in shifts]
    print(pair.n_atoms_estimate, counts)
