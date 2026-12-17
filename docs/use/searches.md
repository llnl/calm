# Search interfaces and compare candidates

<p class="calm-lede">Search two ordered Surface objects over a bounded supercell domain, inspect the complete retained population, and compare exact candidate occurrences by strain and size.</p>

## Search an ordered surface pair

```python
import calm

search = calm.search_interfaces(
    surface_a,
    surface_b,
    settings=calm.SearchSettings(
        max_principal_strain=0.10,
        max_supercell_index=16,
        max_atoms=1200,
        max_candidates=750,
        mismatch_weight=0.5,
    ),
)
if not search.complete:
    raise RuntimeError(search.summary())
print(search.summary())
```

`surface_a` and `surface_b` are ordered: A supplies its top contact face, B its
bottom face. The operation is calculator-free. `max_principal_strain` is the
inclusive bound on the maximum absolute principal Hencky strain, not on the
Frobenius strain norm. Search settings bound enumeration, estimated interface
size, and retained candidates.

## Inspect exact candidate occurrences

```python
candidates = search.candidates
front = search.pareto
print(len(candidates), len(front))
rows = candidates.to_rows()
```

The search Pareto front is computed from the complete admitted population and
retains authoritative membership evidence. It is a size–mismatch tradeoff, not
a thermodynamic ranking. `score` is a geometric ranking, not an energy.

Candidate CSV files preserve `occurrence_id`, which identifies the candidate
in this particular search. Use that field when recording an exact shortlist or
joining selection output back to the saved search. `scientific_id` identifies
the intrinsic candidate recipe and does not replace occurrence identity.

```python
shortlist = front.where(max_principal_strain=(None, 0.08)).top(5, by="score")
shortlist.write_table("candidates-shortlist.csv")
```

Use ASE directly for further inspection:

```python
candidate = shortlist[0]
interface = candidate.build()
atoms = interface.to_ase()
```

## Optional persistence

Searches and their retained candidate populations can be named snapshots:

```python
with calm.open_project("study.calm") as project:
    project.save(search, name="lif-li2o-100")
    restored = project.load("lif-li2o-100")
    assert restored.verify_identity()
```

Saved names are immutable bindings. Use a fresh name when identity-bearing
search settings or surfaces change. Legacy project databases are unsupported
and rejected without modification.

## Plot scientific observations

Install the optional `calm[plot]` dependencies for plotting. Use an object's
`plot()` method or pass the same object to `calm.plot()`. Both return a
view of the existing data. A plot leaves the order of the population intact.

```python
view = search.plot("pareto")
figure, axes = view
print(view.population, view.units, view.missing)
path, = calm.export(figure, "plots/pareto.pdf")
print(path)
```

The default search plot marks retained members of the search Pareto front.
The full admitted population determined those flags. The axes show estimated
atom count and the dimensionless lattice distance. To compare size and
maximum absolute principal Hencky strain on existing axes, use the following.

```python
import matplotlib.pyplot as plt

figure, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
trade = calm.plot(search, "tradeoff", ax=axes[0])
distribution = search.plot("strain", ax=axes[1])
print(trade.rows[0], trade.points[0])
calm.export(figure, "plots/strain.png")
```

Use `style` for a Matplotlib style name or a dictionary of drawing defaults.
The style is scoped to that plot. Inspect `view.rows` for the original
observations, `view.groups` for comparison labels and `view.missing` for
zero-based positions with unavailable observations.

| Input | Choices and interpretation |
| --- | --- |
| Search or candidates | `pareto`, `tradeoff`, `strain`, `mismatch`, `orientations`, `terminations`, `systems`. Orientation cells count occurrences by ordered Miller pair. |
| Material, surface or interface | `structure` projects atoms onto the Cartesian xz plane. Atoms can overlap in projection. A surface collection compares `terminations`. |
| Strain scan | `partition` shows the recorded objective at each sampled α. |
| Registry search | `registry` shows evaluated fractional coordinates without interpolation. `registry_history` shows current and best raw energy per area. |
| Bulk optimization or interface relaxation | `convergence` shows available maximum atomic force in eV/Å. Choose `y="energy_eV"` for total energy. Request `retention="history"` or `"trajectory"` when calculating. The atomic force alone cannot certify cell convergence. |
| Ordered energy results | Use `calm.plot(results, "energy", x="area_A2")`. Other axes are `strain` for matching strain, `thickness_A` for the sum of the two slabs' normal atomic spans and `system` for the ordered materials. Use a separate plot for each quantity. Raw totals are in eV and derived values in J/m². |
| Campaign report or comparison | `campaign` compares cases. Specify a count or a compatible energy minimum from `to_rows()` with `y`. |
| Project lineage | `project.lineage(name).plot()` traces dependencies. Dashed arrows indicate source context such as membership in a search. |

For a file-only session, select a headless backend with `MPLBACKEND=Agg`
before starting Python. CALM leaves display and figure closing to the caller.
