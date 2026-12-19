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

search = calm.search_interfaces(
    a, b, max_supercell_index=12, max_principal_strain=0.15,
    max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
)
print(search.n_admitted, search.n_retained)
for pair in search.pareto:
    print(pair.n_atoms_estimate, round(pair.d_cell, 5), pair.rank)


view = search.plot("pareto")
figure, axes = view
print(view.population, view.units, view.missing)
path, = calm.export(figure, "plots/pareto.pdf")
print(path)

import matplotlib.pyplot as plt  # noqa: E402 - follows the manual’s notebook sequence

figure, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
trade = calm.plot(search, "tradeoff", ax=axes[0])
distribution = search.plot("strain", ax=axes[1])
print(trade.rows[0], trade.points[0])
calm.export(figure, "plots/strain.png")

with calm.open_project("visual-study") as project:
    project.save(search, name="matching")
    source = project.candidates(search="matching").order_by("strain")
    figure, (left, right, table) = plt.subplots(1, 3, figsize=(14, 5), layout="constrained")
    size = source.plot("tradeoff", ax=left)
    distance = source.plot("pareto", ax=right)
    size.link(distance).enable_selection("rectangle", table_ax=table)
    distance.enable_selection("point")
    size.select_point(*size.points[0])
    print(size.selected_indices, distance.table)
    saved = size.save_selection(project, "inspect")
    interface = project.load(saved.page()[0]).build()
    path, = size.export("plots/full-tradeoff.pdf")
