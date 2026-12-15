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
