# Public API

The supported API is imported from top-level `calm`. Scientific operations work with immutable objects; a snapshot project is optional.
For a first calculation, use the [guided tutorial](../learn/first-interface.md).
This page is a map from a task to its public entry point and return type.

## Build a structure without a project

[Recover the crystal directions](../understand/index.md#recover-crystal-directions) using the [surface](api/returned-objects.md#surface) transforms and [candidate](api/returned-objects.md#interfacecandidate) rotations for the chosen [interface](api/returned-objects.md#interface).

```python
import calm

lif = calm.Material.from_ase(calm.tutorial_structure("lif"))
li2o = calm.Material.from_ase(calm.tutorial_structure("li2o"))
surface_a = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4).one(
    termination_top="LiF", termination_shift=0,
)
surface_b = calm.generate_surfaces(li2o, miller=(1, 0, 0), layers=4).one(
    termination_bottom="O", termination_shift=1,
)
search = calm.search_interfaces(surface_a, surface_b)
candidate = search.best
if candidate is None:
    raise RuntimeError(search.summary())
interface = candidate.build(alpha=0.5, gap=1.5)
atoms = interface.to_ase()
```

The result is an unrelaxed, periodic ASE structure. With these inputs
and default search settings it has 88 atoms. `search.best` selects
by geometric ranking, not by energy. If a computational limit stops the
enumeration early, CALM raises `calm.IncompleteSearchError`. A completed
search can still return no retained candidate.

To [follow a long calculation](../use/searches.md#follow-a-calculation),
use `calm.set_verbosity("progress")` in a script or
`with calm.verbosity("progress"):` around a single operation.

The reference lists [settings and their defaults](api/inputs-settings.md#searchsettings).
For a call that accepts `settings` and `**controls`, pass either a
settings object or its fields as keywords. Mixing them raises `TypeError`.
For example, `max_atoms=200` and `settings=calm.SearchSettings(max_atoms=200)`
set the same search limit.

- [Inputs and settings](api/inputs-settings.md)
- [Optional project operations](api/project.md)
- [Returned scientific objects](api/returned-objects.md)
- [Exceptions and utilities](api/exceptions-utilities.md)

Use [workflow guidance](../use/materials.md) for executable sequences and
[scientific interpretation](../understand/coherent-matching.md) for model
assumptions. Package implementation paths are not supported user import APIs.

## Find the operation you need

| Task | Public entry point | What to inspect |
| --- | --- | --- |
| Import and inspect a bulk structure | [`calm.Material.from_ase`](api/inputs-settings.md#material) | [Material guide](../use/materials.md) for cell conventions, optimizations and detached ASE copies |
| Choose an orientation, thickness or cut | [`calm.preview_thickness`](api/inputs-settings.md#preview-thickness) and [`calm.generate_surfaces`](api/inputs-settings.md#generate-surfaces) | [`SurfaceCollection.one`](api/returned-objects.md#surfacecollection) for explicit termination selection; [molecular-cut diagnostics](../understand/molecular-cuts.md#a-carbonate-cut-in-python) for declared bonds |
| Compare lattice matches | [`calm.search_interfaces`](api/inputs-settings.md#search-interfaces) and [`calm.SearchSettings`](api/inputs-settings.md#searchsettings) | [`InterfaceSearchResult`](api/returned-objects.md#interfacesearchresult) for counts, candidates, and the retained Pareto front |
| Build a match or vary the registry | [`InterfaceCandidate.build`](api/returned-objects.md#interfacecandidate), [`calm.BuildSettings`](api/inputs-settings.md#buildsettings), and [`calm.search_registry`](api/inputs-settings.md#search-registry) | [Build and refine](../use/build-refine.md) for partition, translation and the two contact gaps |
| Relax atoms or evaluate energy | [`calm.relax_interface`](api/inputs-settings.md#relax-interface) and [`calm.evaluate_energy`](api/inputs-settings.md#evaluate-energy) | [`RelaxationResult`](api/returned-objects.md#relaxationresult) for convergence and [`EnergyResult`](api/returned-objects.md#energyresult) for raw calculator output |
| Compute an excess energy or work of adhesion | [`calm.evaluate_reference_energies`](api/inputs-settings.md#evaluate-reference-energies) and [`calm.derive_interfacial_energy`](api/inputs-settings.md#derive-interfacial-energy) | [Energy theory](../understand/energetics.md#choose-a-reference-state) for compatible reference states, signs, and normalization |
| Export files or save scientific lineage | [`calm.export`](api/exceptions-utilities.md#export) and [`calm.open_project`](api/project.md#open-project) | [Projects](../use/projects.md) for export, reproducibility, and optional snapshot persistence |
