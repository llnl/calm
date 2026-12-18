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
    interface = reader.load("cu-interface")
poscar, companion = calm.export(interface, "outputs/POSCAR", metadata="json")
print(poscar, companion)
with calm.open_project("geometry.calm") as project:
    view = project.structures().order_by("area_A2").page()
    table, = calm.export(view, "outputs/structures.csv")
    batch = [project.load(entry) for entry in view]
    files = calm.export(batch, "outputs/cells", metadata="yaml", track_in=project)
    print(table, files, project.history("cu-interface")[-1]["files"])

potential = calm.Potential("ase", "EMT")
with calm.open_project("cu-emt.calm", read_only=True) as reader:
    single = reader.export_manifest("outputs/energy.jsonl.gz", result="cu-total")
    full = reader.export_manifest("outputs/full.jsonl.gz")
for path in (single, full):
    report = calm.verify_manifest(path, potential=potential)
    print(report["status"], report["counts"])
    print([item for item in report["checks"] if item["status"] != "match"])

with calm.open_project("cu-emt.calm") as project:
    target = project.load("cu-interface")
    first = project.calculate(target)
    second = project.calculate(target, reuse=True)
    print(first.total_energy_eV, second.total_energy_eV)
    print(project.history(second)[-1]["reuse"]["reason"])

with calm.open_project("cu-emt.calm", read_only=True) as reader:
    print(reader.potential)
    restored = reader.load("cu-interface")
    inputs = reader.lineage(restored, direction="upstream")
    uses = reader.lineage("cu-interface", direction="downstream")
    print(inputs.to_rows())
    print(uses.to_rows())
    print(reader.history("cu-interface"))

atoms = restored.to_ase()
