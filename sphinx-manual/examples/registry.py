"""Run in a fresh directory with CALM and the example dependencies installed."""

import calm

a = calm.generate_surfaces(
    calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4
).one(termination_top="LiF", termination_shift=0)
b = calm.generate_surfaces(
    calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
).one(termination_bottom="O", termination_shift=1)

search = calm.search_interfaces(
    a, b, max_principal_strain=0.15, max_candidates=500
)
match = search.top(1)[0]
interface = match.build(alpha=0.5, gap=1.5)
print(interface.n_atoms, round(interface.area_A2, 2))

import numpy as np  # noqa: E402 - follows the manual’s notebook sequence

for q1 in (0.0, 0.25, 1.25):
    shifted = match.build(alpha=0.5, gap=1.5, translation=(q1, 0.0))
    cell = shifted.to_ase()
    oxygen = cell.numbers == 8
    z = cell.positions[:, 2]
    bottom = oxygen & np.isclose(z, z[oxygen].min())
    x = cell.get_scaled_positions()[bottom, 0]
    print(shifted.translation, np.unique(x.round(6) % 1).tolist())
