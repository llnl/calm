"""Run in a fresh directory with CALM and the example dependencies installed."""

import calm

surface = calm.generate_surfaces(
    calm.tutorial_structure("cu"), miller=(1, 0, 0), layers=2
).one()
search = calm.search_interfaces(surface, surface, max_supercell_index=1)
interface = search[0].build()

with calm.open_project("geometry.calm") as project:
    project.save(search, name="cu-search")
    project.save(interface, name="cu-interface")
    print(project.names())

potential = calm.Potential("ase", "EMT")
energy = calm.evaluate_energy(interface, potential=potential)
with calm.open_project("cu-emt.calm", potential=potential) as project:
    project.save(interface, name="cu-interface")
    project.save(energy, name="cu-total")
    print(project.load("cu-total").total_energy_eV)

import calm  # noqa: E402 - follows the manual’s notebook sequence

with calm.open_project("geometry.calm", read_only=True) as reader:
    choices = reader.candidates(search="cu-search")
    low_strain = (
        choices.where("strain", "<=", 0.05)
        .where("buildable", "==", True)
        .order_by("strain")
        .limit(10)
    )
    print(low_strain.page().to_rows())

with calm.open_project("geometry.calm") as project:
    query = (
        project.candidates()
        .where("strain", "<=", 5, unit="%")
        .where("buildable", "==", True)
        .order_by("strain")
        .limit(10)
    )
    project.save(query, name="low-strain")

with calm.open_project("geometry.calm", read_only=True) as reader:
    print(reader.names(), reader.summary()["queries"])
    reopened = reader.load("low-strain")
    print(reopened.count())
    print(reopened.page())

with calm.open_project("geometry.calm") as project:
    query = (
        project.candidates(occurrences=True)
        .where("strain", "<=", 5, unit="%")
        .order_by("strain")
    )
    fixed = project.create_selection("shortlist", query)
    dynamic = project.create_selection("watchlist", query, dynamic=True)
    print(fixed.count(), dynamic.count())

with calm.open_project("geometry.calm", read_only=True) as reader:
    surface = reader.load("cu-interface").candidate.surface_a
nickel = calm.generate_surfaces(
    calm.tutorial_structure("ni"), miller=(1, 0, 0), layers=2
).one()
more = calm.search_interfaces(surface, nickel, max_supercell_index=1)

with calm.open_project("geometry.calm") as project:
    project.save(more, name="cu-ni-search")
    dynamic = project.load("watchlist")
    updated = dynamic.refresh(name="watchlist-2")
    print([snapshot["count"] for snapshot in updated.history()])
    print(updated.diff(dynamic))
    rows = updated.page()
    handpicked = project.create_selection("build-order", [rows[1], rows[0]])
    candidate = project.load(handpicked.page()[0])

cu_ni_interface = candidate.build()

with calm.open_project("geometry.calm", read_only=True) as reader:
    local = reader.candidates(search="cu-search").where("rank", "<", 5)
    best = (
        reader.candidates()
        .aggregate("rank", "min")
        .where("rank", "<", 5)
        .order_by("rank")
    )
    print(local.page())
    for entry in best.page():
        print(entry.details["min_rank"], entry.details["contributors"])
        print(best.expand(entry).page())

with calm.open_project("geometry.calm", read_only=True) as reader:
    choices = reader.candidates(search="cu-search")
    subset = choices.where((
        "or",
        ("is_pareto", "==", True),
        ("and", ("rank", "<", 5), ("strain", "between", (0, 3), "%")),
    ))
    print(subset.group_by("buildable").order_by("rank").page())
    print(reader.surfaces().where("upstream_of", "==", "cu-interface").page())

with calm.open_project("cu-emt.calm", read_only=True) as reader:
    totals = reader.results().where("total_energy_eV", "is_present")
    for row in totals.order_by("total_energy_eV").page():
        print(row.label, row.details["comparison_group"])
