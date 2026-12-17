# Build your first interface

<p class="calm-lede">
Build a dense periodic LiF/Li₂O bicrystal with two coherent interfaces, save it in a CALM project, and export the structure and construction table. No calculator is required.
</p>

<div class="calm-page-facts" markdown>
- **Outcome:** one saved, constructed, and unrelaxed interface
- **Calculator:** not required
- **Inputs:** package-owned LiF and Li₂O tutorial structures
- **Canonical program:** `examples/01_first_interface.py`
</div>

## Outcome

This tutorial follows the shortest complete CALM geometry workflow:

1. create standalone scientific objects;
2. add two bulk materials;
3. generate (100) surface models;
4. select one explicit termination from each material;
5. search for bounded coherent matches;
6. build the top candidate; and
7. export the interface structure and a construction table.

The final interface is **constructed but not relaxed**. CALM has found a periodic geometric match and assembled the two slabs; it has not established that this interface is stable or experimentally preferred.

<figure class="calm-figure calm-figure--wide" markdown>

[![Workflow from packaged LiF and Li2O structures through materials, explicit surfaces, a bounded coherent-interface search, candidate selection, construction, and exported interface files.](../assets/figures/tutorials/first-interface-workflow.svg)](../assets/figures/tutorials/first-interface-workflow.svg)
  <figcaption>The first tutorial is entirely geometric. It creates saved materials, surfaces, a search, candidates, and one built interface without loading an atomistic calculator.</figcaption>
</figure>

## Prerequisites

Use CALM with the `science` and `project` extras. Check the dependencies before starting.

```bash
python -c "import calm, ase, spglib, sqlalchemy"
```

CALM includes the input structures. The script lives in the source checkout, so run the command from its root.

Choose a fresh work directory for each run. The optional `--reset` flag removes the entire selected directory.

```bash
python examples/01_first_interface.py \
  --work-dir examples/work/first-interface
```

## Workflow

### 1. Use only the supported public API

The canonical program imports all CALM objects from the top-level namespace:

```python
--8<-- "examples/01_first_interface.py:first-interface-imports"
```

`tutorial_structure()` returns a fresh ASE `Atoms` object on each call. The material definitions therefore do not depend on mutable shared objects or repository files.

### 2. Add materials and choose explicit surfaces

```python
--8<-- "examples/01_first_interface.py:first-interface-materials-surfaces"
```

`generate_surfaces()` returns a `SurfaceCollection`. Each call to `.one(...)` selects a whole slab, including both of its faces. Periodic stacking creates two interfaces per repeat. The chosen shifts (`0` for LiF and `1` for Li₂O) determine which atomic layers meet.

| Location | Faces that meet |
|---|---|
| Inside the cell | The LiF top face of A meets the oxygen layer on the bottom of B. |
| Across the periodic boundary | The lithium layer on top of B meets the LiF bottom face of the next copy of A. |

Both interfaces have the same initial spacing, but different atoms meet at each one. CALM does not infer which termination is physically correct.

### 3. Search for bounded coherent matches

```python
--8<-- "examples/01_first_interface.py:first-interface-search"
```

The search is bounded by four controls:

| Setting | Role in this tutorial |
|---|---|
| `max_principal_strain=0.15` | Rejects candidates whose largest absolute principal Hencky strain exceeds 0.15. |
| `max_supercell_index=12` | Limits the surface-supercell enumeration. |
| `max_atoms=1000` | Rejects candidate interfaces estimated to exceed 1000 atoms. |
| `max_candidates=500` | Caps the number of retained candidates. |

Check that `search.candidates` is nonempty before selecting a candidate. The search result itself provides candidate populations and Pareto membership; it is buildable without saving a project.

These bounds are deliberately permissive enough for a first run. They are not recommended settings for every material pair.

### 4. Build and export one candidate

```python
--8<-- "examples/01_first_interface.py:first-interface-build-export"
```

You can leave `vacuum` out of `generate_surfaces()`. CALM removes the isolated slabs' padding during assembly. The resulting bicrystal has **1.5 Å spacing at both interfaces** because `periodic_gap` defaults to `gap`.

With the default `strain_partition="both"`, `alpha=0.5` selects the geometric midpoint of the strain-partition path. The translation `(0.0, 0.0)` leaves the in-plane registry unshifted.

`search.top(1)[0]` selects a match and `selected.build(...)` constructs
that exact candidate. The script exports the ASE structure, then saves
the search and interface by name. You can build and export without a project.

## Inspect the result

The program creates this directory layout:

```text
examples/work/first-interface/
├── first-interface.calm/
└── outputs/
    ├── interfaces.csv
    ├── run-summary.json
    └── <one exported VASP structure>
```

The script saves the search and built interface in the project for later use. The files under `outputs/` are exports for inspection and use by other tools.

Inspect the machine-readable summary:

```bash
python -m json.tool \
  examples/work/first-interface/outputs/run-summary.json
```

## Expected output

The stable success conditions are:

- the search contains at least one candidate;
- one interface is saved;
- the saved interface stage is `built`;
- `interfaces.csv` and `run-summary.json` exist;
- at least one VASP structure is exported.

The outcome is one saved, constructed, and unrelaxed LiF/Li2O interface. Load it by name with `project.load("first-interface_0000")`. A verified run printed the following line, with the path shortened here.

```text
Built 88 atoms from 60 matches. Inspect …/outputs/first-interface_0000.vasp
```

The exact candidate count is not part of the tutorial contract. Changes to search algorithms, numerical tolerances, or tutorial structures may change that count while preserving the scientific workflow.

## Interpretation

At this point CALM has established that the selected surfaces admit at least one bounded coherent periodic construction under the declared search limits. The project stores the search and the built interface by name, together with the inputs needed to interpret them.

The result does **not** establish that:

- the selected terminations are the most stable terminations;
- the top-ranked candidate is the experimentally preferred interface;
- the initial gap or registry is energetically favorable;
- the coherent strain is physically accommodated by the real system; or
- the unrelaxed structure is suitable for production simulation.

## Limitations

!!! warning "A built interface is not a validated interface"
    Geometric feasibility is necessary for this coherent model, but it is not evidence of thermodynamic stability. A physically meaningful study must justify its terminations, cell size, strain, registry, calculator, relaxation protocol, and energy references.

This tutorial chooses one candidate automatically to keep the first workflow short. In a real study, inspect the candidate population before construction.

## Next step

Continue with [Compare interface candidates](compare-candidates.md) to examine the size–mismatch tradeoff and make an explicit candidate-selection decision.
