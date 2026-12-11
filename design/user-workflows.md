# CALM representative user workflows

**Status:** Proposed target design, Phase 2; subject to review
**Scientific baseline:** CALM v1.0.0
**Requirements:** [design-principles.md](design-principles.md), CALM-D01–D15

This specification describes the desired user experience, not the currently
implemented API. Code blocks are proposed Python usage examples and future
acceptance scenarios. Names, signatures, return types, and defaults remain
provisional until the domain model and public API are approved. The scientific
choices and observable behavior are the requirements, not a mandate to create
one class or function for every name in these examples.

No production changes are authorized by this document. Public API and saved
project compatibility, migration policy, and the release version remain open.

## 1. User experience model

A researcher should be able to work at any of three levels using the same
scientific operations and objects:

- **Interactive:** load structures, generate surfaces, search, inspect and
  construct an interface without storage or calculator setup.
- **Programmatic:** compose a custom script that repeats, filters, refines,
  relaxes and evaluates selected models. Use normal Python control flow and
  ASE/NumPy interoperability instead of learning a mandatory workflow language.
- **Managed study:** opt into persistent names, lineage, repeated calculations,
  reproducibility, datasets and synchronous campaigns when these are valuable.

Every example starts with the scientific question. The transition between stages
is a returned scientific object, not a project label, run identifier or query.
A user must be able to stop after any completed stage, inspect its result, and
continue later. Calculator-free work should import and run without loading a
calculator provider or creating a project. Explicit exports are not projects.

## 2. W01 — Construct a first coherent interface

**Question:** Can I generate an atomistic coherent model of LiF(100)/Li2O(100)?

The supported standard installation must provide the geometry dependencies.
`pip install .` from the supported source checkout is the proposed installation
experience; the exact supported distribution and environment policy is deferred.
The tutorial inputs are the package-owned structures already used by v1.0.0.
No external model weights or plotting packages are needed.

```python
import calm
from ase.io import write

lif = calm.tutorial_structure("lif")
li2o = calm.tutorial_structure("li2o")

surface_a = calm.generate_surfaces(
    lif, miller=(1, 0, 0), layers=4, vacuum=15.0,
).one(termination_top="LiF", termination_shift=0)
surface_b = calm.generate_surfaces(
    li2o, miller=(1, 0, 0), layers=4, vacuum=15.0,
).one(termination_bottom="O", termination_shift=1)

matches = calm.search_interfaces(
    surface_a, surface_b,
    max_principal_strain=0.15, max_supercell_index=12,
    max_atoms=1000, max_candidates=500,
)
print(matches)

shortlist = matches.candidates.pareto(scope="search").top(1, by="score")
if not len(shortlist):
    raise RuntimeError("No retained Pareto candidate; inspect the search summary.")

interface = shortlist[0].build(alpha=0.5, gap=1.5, vacuum=15.0)
print(interface)
write("POSCAR", interface.to_ase(), format="vasp")
```

The proposed `one()` operation resolves exactly one surface or explains why it
cannot. Surface A contributes its top face; surface B contributes its bottom.
A user can first inspect all alternatives (W02) rather than know a selector in
advance. Surface and interface vacuum and gap are in angstrom; layers specify
the existing slab construction convention, not necessarily atomic plane count.
The illustrative effective defaults are the baseline geometric ranking weight
0.5 and initial fractional translation `(0.0, 0.0)`; these must be visible in
resolved settings. The geometric midpoint alpha is not necessarily an energy
minimum. The search controls are example inputs, not universal recommendations.

The returned model is unrelaxed. No calculation of energy or assertion of
stability is implied. No `Material` wrapper is mandatory for a raw ASE bulk
structure. If CALM needs a domain-level bulk representation, conversion occurs
at a documented boundary and retains all necessary source information.

**Acceptance (D01–D08, D10, D13):** Starting from an installed package, the
example produces a valid selected interface and explicitly requested structure
export. It creates no implicit database, workspace or project. No internal
namespace imports or persistent lookups are required. The model agrees with
its candidate, ordered faces, construction settings, cell and atom accounting.
The baseline tutorial is a regression case; an arbitrary exact candidate count
is not the acceptance criterion.

## 3. W02 — Explore and select surface terminations

**Question:** Which finite slabs can I construct from my own bulk structure?

```python
import calm
from ase.io import read

bulk = read("Li2O.cif")
surfaces = calm.generate_surfaces(
    bulk, miller=(1, 1, 1), thickness=18.0, vacuum=20.0,
)
print(surfaces)
surface = surfaces.one(termination_bottom="O")
atoms = surface.to_ase()
print(atoms.cell, atoms.pbc)
```

This example is conditional on the supplied CIF admitting the requested
termination. If no surface or several surfaces match, the selection must fail
with the available alternatives; the user can then add the appropriate exact
termination shift or another documented discriminant. Thickness is in angstrom;
`layers` and `thickness` must not silently override one another. Enumeration
order is not a ranking. A unique surface does not establish its equilibrium
stability. An informative collection representation shows orientation, top and
bottom labels, shift and relevant size information without requiring a table
export. An individual surface exposes its geometry and bulk origin.

**Acceptance (D02, D05–D09, D13):** Users can distinguish alternatives before
selecting a face. Zero-match and multiple-match selections have explicit,
different outcomes; no ambiguous termination is chosen by order. ASE conversion
preserves cell, species, positions and periodicity. Invalid size modes and Miller
indices fail before searching. Copy/mutation semantics are documented and tested.

## 4. W03 — Compare and construct exactly selected candidates

**Question:** Which feasible matches offer a useful strain–size tradeoff, and
can I build the particular candidates I choose?

Continue from W01's selected surfaces. An advanced settings object is useful
when repeating a calculation; keyword arguments suffice for routine cases.

```python
settings = calm.SearchSettings(
    max_principal_strain=0.15,
    max_supercell_index=20,
    max_atoms=1500,
    max_candidates=1000,
    mismatch_weight=0.5,
)
matches = calm.search_interfaces(surface_a, surface_b, settings=settings)
print(matches.settings)

candidates = matches.candidates
print(candidates)
candidates.write_table("candidates.csv")

front = candidates.pareto(scope="search")
shortlist = front.where(max_principal_strain=(None, 0.08)).top(5, by="score")
print(shortlist)
if not len(shortlist):
    raise RuntimeError("No retained Pareto candidate meets the 8% strain bound.")

build_settings = calm.BuildSettings(alpha=0.5, gap=1.5, vacuum=15.0)
interfaces = [candidate.build(settings=build_settings) for candidate in shortlist]
```

Users may choose any retained, buildable candidate, even if it is dominated;
Pareto filtering is a decision aid, not an admission gate for construction.
Construction must consume the exact candidate, including its coupled lattice
correspondence and ordered source surfaces. A list comprehension demonstrates
batch construction without a mandatory batch framework. No candidate may be
re-ranked or replaced while building. A typed settings object and the equivalent
keyword form use the same validation and scientific operation. Conflicting
settings/keyword inputs must not be silently resolved; precise resolution rules
belong in Phase 4.

The collection exposes estimated atom count, principal strains,
`max_principal_strain`, `d_cell`, `strain_norm`, score, Pareto scope and candidate
identity. Distinguish the maximum absolute principal strain from the Frobenius
norm of the logarithmic strain tensor. In the baseline, `d_cell` is twice that
norm; the Pareto policy also has a defined numerical comparison and tie rule.
Score is geometric, not an energy. `scope="search"` denotes the front of the
original admitted population, restricted to the available retained members;
`scope="collection"` explicitly computes a front over the current collection.
Neither a result cap nor filtering should be hidden by the display. The optional
plotting path should accept those same metric names and disclose its population.

**Acceptance (D02–D09, D12–D13):** Filter and rank without querying a project.
Build one chosen candidate, a non-Pareto candidate and an exact ordered
shortlist, with source correspondence preserved. Strict filtering can yield an
empty shortlist; no automatic fallback relaxes the scientist's 8% threshold.
Keyword and settings forms yield scientifically equivalent results. The search
exposes admitted and retained population counts, truncation and effective bounds.

## 5. W04 — Compare multiple ordered surface pairs

**Question:** Across the low-index orientations of LiF and Li2O, what is the
aggregate strain–size tradeoff within a declared finite search domain?

The repository already contains `examples/lif_li2o_low_index_pareto.py`, which
selects explicit top/bottom terminations, enumerates nine ordered surface
pairs, checks completeness, and compares local and aggregate fronts. The
scientific requirement is retained, while storage and bookkeeping become
optional. The following geometry-only variant uses the tutorial bulk states;
use W05 bulk optimization first if calculator-consistent bulk states are needed.

```python
from itertools import product
import calm

lif = calm.tutorial_structure("lif")
li2o = calm.tutorial_structure("li2o")
faces_a = {(1, 0, 0): "LiF", (1, 1, 0): "LiF", (1, 1, 1): "Li"}
faces_b = {(1, 0, 0): "O", (1, 1, 0): "Li₂O", (1, 1, 1): "O"}

surfaces_a = {
    hkl: calm.generate_surfaces(lif, miller=hkl, layers=3, vacuum=10.0)
    .one(termination_top=face)
    for hkl, face in faces_a.items()
}
surfaces_b = {
    hkl: calm.generate_surfaces(li2o, miller=hkl, layers=3, vacuum=10.0)
    .one(termination_bottom=face)
    for hkl, face in faces_b.items()
}
settings = calm.SearchSettings(
    max_principal_strain=0.10, max_supercell_index=50,
    max_atoms=1000, max_candidates=1_000_000,
)
searches = {
    (hkl_a, hkl_b): calm.search_interfaces(a, b, settings=settings)
    for (hkl_a, a), (hkl_b, b) in product(surfaces_a.items(), surfaces_b.items())
}
for search in searches.values():
    if search.truncated:
        raise RuntimeError("Aggregate comparison requires all admitted candidates.")

all_candidates = calm.CandidateCollection(
    candidate for search in searches.values() for candidate in search.candidates
)
if not len(all_candidates):
    raise RuntimeError("No admitted candidates for the nine ordered pairs.")
aggregate_front = all_candidates.pareto(scope="collection")
all_candidates.write_table("candidates-all.csv")
aggregate_front.write_table("candidates-aggregate-pareto.csv")
```

The face choices are taken from the existing example, not validated for every
bulk state. If a choice is ambiguous or unavailable, inspect W02 and explicitly
resolve it before proceeding. Do not silently choose a face. Labels are examples
of existing face descriptions, not a prescription for the identifier encoding.
The large enumeration bound is a study workload, not a first-run recommendation.
The retention limit is explicit, and increasing it or choosing a narrower
scientific question are deliberate decisions. Completeness evidence must be
available without a persisted enumeration audit; detailed audits remain available
where needed. `truncated` refers to retention, not completion outside the finite
enumeration domain; failed/incomplete enumeration is a distinct error.

Preserve source orientation, termination, bulk state and occurrence identity in
combined results. Do not merge distinct occurrences merely because their cell
metrics agree. Compute the aggregate front over the declared complete union
using the baseline strain–size policy, not by trusting search-local flags or
comparing normalized scores across independent populations. Users can export
rows and use their own plotting code, or use an optional CALM plot returning
figure/axes. For the example plot, x is estimated atom count, y is `strain_norm`;
point grouping uses ordered surface-pair identity. The baseline policy's tie and
numerical comparison rules still apply.

**Acceptance (D01–D08, D12–D14):** Nine distinct ordered cases can run using a
normal Python loop or comprehension. Each search reports completeness and
retention; an aggregate comparison rejects incomplete populations. Candidate
occurrences and their build inputs survive collection/aggregation. The aggregate
front agrees with the baseline policy on the same complete scientific population.
The workflow needs neither a project nor a custom campaign to compare cases.

## 6. W05 — Calculator-consistent bulk and interface refinement

**Question:** How do I use a calculator to optimize the bulk inputs and explore
strain partition and registry for a selected coherent interface?

Use the existing Cu/Ni EMT tutorial as a small workflow demonstration, not a
claim of model accuracy for arbitrary interfaces. The target must preserve
calculator identity, bulk optimization evidence, and settings in memory. A
registered `Potential` specification is useful for reproducible multi-stage
work; it must not be a mandatory wrapper for all ASE interactions.

```python
import calm

potential = calm.Potential(family="ase", model="EMT")
bulk_a = calm.optimize_bulk(
    calm.tutorial_structure("cu"), potential=potential,
    fmax=0.03, steps=200, relax_cell=True,
)
bulk_b = calm.optimize_bulk(
    calm.tutorial_structure("ni"), potential=potential,
    fmax=0.03, steps=200, relax_cell=True,
)
if not (bulk_a.converged and bulk_b.converged):
    raise RuntimeError("Bulk optimization did not converge.")

surface_a = calm.generate_surfaces(
    bulk_a.material, miller=(1, 0, 0), layers=4, vacuum=12.0,
).one()
surface_b = calm.generate_surfaces(
    bulk_b.material, miller=(1, 0, 0), layers=4, vacuum=12.0,
).one()
matches = calm.search_interfaces(
    surface_a, surface_b, max_principal_strain=0.08,
    max_supercell_index=6, max_atoms=500, max_candidates=200,
)
shortlist = matches.candidates.pareto(scope="search").top(1, by="score")
if not len(shortlist):
    raise RuntimeError("No retained Pareto candidate for the Cu/Ni model.")
candidate = shortlist[0]
interface = candidate.build(alpha=0.5, gap=1.8, vacuum=12.0)

strain_scan = calm.scan_strain_partition(
    interface, potential=potential, alphas=(0.0, 0.5, 1.0),
    target_metric="potential_energy_density_eV_per_A2",
)
print(strain_scan)
strain_scan.write_table("strain-scan.csv")

registry = calm.search_registry(
    strain_scan.best_interface, potential=potential,
    steps=16, translation_step=0.08, seed=20260801,
)
print(registry)
refined = registry.best_interface
```

One `one()` call is valid only if the surface enumeration produces a unique
choice, as assumed by the baseline tutorial. Otherwise resolve W02 first.
`bulk_a.material` denotes a scientific bulk state with the applicable
optimization evidence, not a persisted label; convergence and optimizer details
must remain inspectable. The precise shape of the bulk and refinement result
objects is deferred. Alpha scans must preserve the selected candidate, contact
faces, gap, vacuum and initial registry as appropriate. The alpha endpoints
leave A and B unstrained, respectively. Registry search holds the selected
common cell, alpha, composition and out-of-plane gap fixed; translation is
periodic in common-cell fractional coordinates. Retain all sampled objectives,
settings and status needed to interpret the selected model. No usable best
result may be claimed when the operation cannot establish one; failure or
partial-result semantics must be explicit. These operations find a best sampled
state, not a global optimum.

**Acceptance (D01–D09, D12–D13):** Refine the chosen interface without a project,
without reconstructing a selection from a search name, and without losing
calculator-consistent optimized bulk evidence. Check alpha endpoints, fixed
registry-search geometry and translation periodicity. Repeat a seeded search
under the same supported environment and settings. Reject incompatible bulk or
calculator histories when the selected scientific protocol requires them. Missing
optional providers produce useful errors; geometry-only workflows still work.

## 7. W06 — Relax an interface and evaluate meaningful energetics

**Question:** Is my refined model converged, and what energy difference have I
actually calculated?

Continue W05. The geometry retains its common in-plane cell during fixed-cell
relaxation. Use an explicit reference convention rather than calling a raw
calculator energy an interface energy.

```python
relaxation = calm.relax_interface(
    refined, potential=potential, fmax=0.08, steps=150, relax_cell=False,
)
print(relaxation)
if not relaxation.converged:
    raise RuntimeError("Interface relaxation did not converge.")
relaxed = relaxation.interface

energy = calm.evaluate_energy(relaxed, potential=potential)
print(energy.total_energy_eV)

convention = calm.EnergyConvention(
    formula="work_of_adhesion_relaxed_surfaces", n_interfaces=1,
)
references = calm.evaluate_reference_energies(
    relaxation, potential=potential, convention=convention,
    surface_relaxation=calm.RelaxSettings(fmax=0.08, steps=150, relax_cell=False),
)
adhesion = calm.derive_interfacial_energy(
    energy, references, convention=convention,
)
print(adhesion.value_J_per_m2)
```

This example declares one solid–solid contact for a slab A/slab B geometry with
boundary vacuum. Multiplicity is a modeling choice requiring verification of
the actual geometry and reference cleavage, not a default for all structures.
The v1.0.0 Cu/Ni tutorial sets `n_interfaces=2`; this example intentionally does
not copy that value blindly. Investigate the baseline tutorial geometry and
reference normalization during scientific regression qualification before using
its derived numerical result as an expected value. If a different geometry or
reference process requires a different multiplicity, explicitly specify it.
No numerical adhesion value is asserted in this proposal.

Raw energies are extensive and reported in eV. Derived quantities retain the
formula, compatible reference energies, actual normalization area (angstrom
squared), interface multiplicity, calculator identity and energy units. For
relaxed work of adhesion, compute `(E_A_surface + E_B_surface - E_interface) /
(n_interfaces * area)` using the appropriate independently relaxed fixed-cell
surface references. Do not produce a derived value on incompatible or failed
references. Preserve the other baseline formulas: strained-bulk excess energy
(with exact integer formula-unit counts), and unrelaxed work of separation.
Manual references remain supported with explicit units and provenance; no
unsupported chemical-potential reservoirs are inferred.

For raw energy evaluation, users should also be able to supply an ASE calculator
instance directly, for example after W05:

```python
from ase.calculators.emt import EMT

raw_energy = calm.evaluate_energy(refined, calculator=EMT())
```

Direct calculator support means a documented supported ASE-compatible boundary,
not arbitrary calculators being reproducible or eligible for derived quantities.
The target must distinguish a live calculator's execution from its serializable
identity. The baseline supports reconstructible specifications for EMT,
LennardJones and MorsePotential; others may require explicit supported metadata.
Do not invent calculator identity, serialize arbitrary live objects, or silently
claim reproducibility. Define exact adapter, ownership and lifecycle rules later.

**Acceptance (D01–D09, D11–D13):** A result exposes convergence, residual force,
terminal structure, effective settings and calculator identity. Nonconverged
runs cannot masquerade as converged reference inputs. Fixed-cell relaxation
preserves the cell. Raw energy is independently accessible. Derived values
satisfy their defining formulas and unit conversion with consistent references;
incompatible calculator, area, composition, multiplicity or reference state
fails explicitly. Variable-cell relaxed interfaces remain outside the existing
relaxed-surface adhesion reference workflow. No claim of global stability follows.

## 8. W07 — Opt into persistent projects

**Question:** Can I save my scientific results, reopen them in another session,
and continue without changing how I use the scientific objects?

Continue W01, not W05. A project is useful here because the scientist wants to
save work, rather than because a scientific operation requires it.

```python
project = calm.open_project("lif-li2o.calm")
project.save(matches, name="100-search")
project.save(interface, name="selected-interface")
```

In a new Python session:

```python
import calm

project = calm.open_project("lif-li2o.calm")
matches = project.load("100-search")
interface = project.load("selected-interface")
print(interface)
print(project.lineage(interface))

alternative = matches.candidates[0].build(alpha=0.0, gap=1.5, vacuum=15.0)
project.save(alternative, name="alternative-partition")
```

`save` and `load` illustrate the desired interaction, not the storage schema.
Names must resolve unambiguously. Equivalent objects retrieved from persistence
and computed in memory support the same scientific operations. Transitive saving
must preserve the source states, candidate, settings, scientific results and
applicable lineage (or reject unsupported/incomplete objects explicitly).
Reloading a result is not rerunning its calculation. In-memory objects cannot
implicitly change a saved project or overwrite an earlier scientific result.
Live calculator sessions are not persisted as if they were reconstructible
specifications. Managed execution may record successful or failed operations
as they occur, using the same scientific code and validation as standalone work.
No universal execution wrapper, transaction scheme, storage layout or migration
mechanism is decided here.

**Acceptance (D01–D04, D07, D09, D11–D14):** Standalone construction works before
opening a project. Save and reopen in a fresh process; check scientific parity,
lineage and continued direct buildability. Distinguish names from scientific
identity, reject ambiguous queries and incompatible overwrites, and verify no
recomputation or hidden mutations. Opening an incompatible historical project
must not destructively migrate it. Qualification of managed execution must
also demonstrate that automatic recording uses the standalone algorithms.

## 9. W08 — Organize repeated studies and learning datasets

**Question:** How can I organize many scientific cases without rewriting the
modeling algorithms or managing every intermediate file myself?

W04 demonstrates an ordinary Python study, which must remain a supported option.
For repeated managed execution, a project may accept an explicit campaign
configuration using the baseline case and settings capabilities. The following
illustrates a geometry-only study of the selected W04 surfaces and settings:

```python
project = calm.open_project("low-index-study.calm")
cases = [
    calm.CampaignCase(name=f"{hkl_a}-{hkl_b}", surface_a=a, surface_b=b)
    for (hkl_a, a), (hkl_b, b) in product(surfaces_a.items(), surfaces_b.items())
]
campaign = project.create_campaign(
    name="low-index", cases=cases,
    settings=calm.CampaignSettings(stages=("search",), search_settings=settings),
)
report = campaign.run()
print(report)
```

The precise campaign API is deferred. A user-defined case must accept actual
scientific inputs or explicit saved references; stage and selection policies
must be inspectable, and execution remains synchronous. Preserve completed and
failed cases, effective settings and scientific outputs; never hide failures or
change admission limits to complete a campaign. No background scheduler is
required.

For a dataset, the user chooses a population of completed, compatible results,
declares features, targets, units, required structures and lineage grouping, and
selects duplicate/failure and split policies. An illustrative continuation of a
separately completed managed adhesion study is:

```python
# completed_adhesion_results is an explicitly selected population of
# compatible, completed scientific adhesion results with their lineage.
dataset = project.create_dataset(
    "adhesion-learning", completed_adhesion_results,
    settings=calm.DatasetSettings(
        schema_version="calm.interface_learning.v1",
        duplicate_policy="skip", failure_policy="error",
        require_complete_provenance=True,
        features=(calm.DatasetFeature(
            name="interface_area_A2", source="thermodynamic.normalization_area_A2",
            units="angstrom^2",
        ),),
        targets=(calm.DatasetTarget(
            name="work_of_adhesion_J_per_m2", source="thermodynamic.value_J_per_m2",
            units="J/m^2",
        ),),
        group_by=("lineage.prototype",),
        split=calm.DatasetSplitSettings(
            train_fraction=0.8, validation_fraction=0.1, test_fraction=0.1,
            seed=2026,
        ),
    ),
)
dataset.validate().raise_for_errors()
dataset.validate_ml().raise_for_errors()
dataset.export("adhesion-learning", include_structures=True, structure_format="extxyz")
```

This is a conditional workflow sketch, not a claim that the geometry-only
campaign above produces adhesion data or that its group count is sufficient for
a meaningful split. Feature paths use baseline vocabulary provisionally. The
scientist chooses grouping appropriate to the prediction question; grouping by
prototype alone does not establish leakage safety for all questions. Dataset
validation/export must preserve explicit membership, units, provenance and group
integrity; incompatible quantities or insufficient grouping must be reported.
Do not require a dataset to export a simple table or structure.

**Acceptance (D03–D07, D09, D11–D14):** Compare ordinary Python and managed
execution for identical cases. Recover exact case results, settings and failures.
Validate membership and units, preserve declared grouping across splits, reject
incompatible or incomplete targets, and export selected structures with
reproducible metadata. Dataset and campaign features remain optional.

## 10. Cross-workflow requirements and failure scenarios

| Scenario | Required observable behavior |
| --- | --- |
| Import or geometry-only installation | Core dependencies available; no provider initialization or project creation. |
| Ambiguous termination or name | Explicit ambiguity with available discriminants; no first-item fallback. |
| Invalid scientific inputs | Error identifies field, unit or violated constraint before expensive work when feasible. |
| No admissible matches | Inspectable empty result with effective finite bounds; no implicit wider search. |
| Retention or incomplete enumeration | Distinct counts/status; no assertion of a complete population when it is incomplete. |
| Filter removes every candidate | Empty collection; no silent relaxation of user bounds. |
| Exact chosen candidate | Construction consumes that correspondence; no automatic re-ranking. |
| ASE object conversion | Document ownership/copy behavior; exported mutable atoms must not silently invalidate a stored or previously computed scientific result. |
| Optional dependency unavailable | Error identifies the missing capability and supported installation route. |
| Failed or nonconverged calculation | Inspectable status and diagnostics; no fabricated success or energy. |
| Incompatible energy references | No derived value; state the incompatible reference or missing evidence. |
| Save/reopen | Preserve scientific meaning and lineage; no implicit overwrite or recomputation. |

Results should provide concise representations with domain vocabulary, not memory
addresses, database implementation details or exhaustive dumps. A search summary
should report surfaces, bounds, population counts, and selected metrics; a
candidate summary should report its correspondence and tradeoffs; an interface
summary should report composition, cell, area and stage; a relaxation summary
should report convergence and the stopping rule. Detailed arrays, traces and
metadata remain accessible on demand. Tabular export and plotting are explicit
operations, and neither is required to inspect a result in a notebook.

## 11. Usability and release qualification

The following proposed task budgets are design targets, not measurements or
scientific runtime guarantees. Count active user time (reading, writing code,
interpreting errors, making choices); separately record environment setup,
package download, computation and waiting time. For tasks after installation,
provide the agreed supported environment and the stated tutorial inputs. Use the
same task, inputs, environment and scientific success criteria when comparing
v1.0.0 and the revised implementation. Permit normal documentation and IDE use,
but record unsolicited maintainer help and any internal-source lookup.

| Task | Proposed active-time target | Success condition |
| --- | --- | --- |
| W01 first interface | 15 min | Correct selected unrelaxed model exported, no project or calculator. |
| W02 termination discovery | 10 min | Identify valid top/bottom choices and recover from an ambiguous selector. |
| W03 candidate selection | 10 min | Build the exact chosen shortlist, including a specified non-Pareto candidate in the test fixture. |
| W05–W06 refinement and energy | 30 min | Interpret convergence, choose compatible references, explain the reported quantity and units. |
| W07 save/reopen | 10 min | Reload, inspect and continue the scientific workflow in a new session. |
| W04/W08 study organization | 30 min | Compare declared cases, distinguish completeness and failures, and export selected results. |

These targets must be reviewed with representative users before becoming release
thresholds. Prefer 3–5 initial participants unfamiliar with CALM, spanning
interactive and scripted use; this is formative usability testing, not a
statistically powered claim of improvement. Record completion, errors, number
of unnecessary operations, documentation searches, active time and user feedback.
Require completion of the core geometry and selection tasks without maintainer
intervention before release; investigate failures rather than optimizing line
counts. Check installation as a separate task from a clean supported environment.

During implementation convert each applicable example and negative scenario into
an automated public-workflow acceptance test using supported imports and small
fixtures. Run expensive multi-pair and calculator qualification separately.
Compare scientific results, not storage record bytes, against the tagged baseline.
Use independent expectations and physically justified tolerances for changed
scientific behavior. Preserve regression coverage even if v1.0.0 API architecture
checks need an approved replacement. Automated tests do not substitute for user
observation. Do not assert any target example is currently executable.

## 12. Decisions for Phase 3 and Phase 4

- Determine the minimal representations of bulk states, surfaces, coupled
  candidates, searches, built/refined/relaxed interfaces and operation results.
  Decide what is owned versus referenced, how scientific metadata is preserved,
  and how mutable ASE data interact with object invariants.
- Determine whether a collection and its entries need distinct types, how
  candidate context survives filtering/aggregation, and what scientific identity
  means independently of persisted records. Specify search-local and
  collection-scoped Pareto semantics and retention evidence.
- Decide which operations are methods versus functions. In particular, decide
  whether `candidate.build()` or a standalone constructor is the primary API;
  avoid duplicate implementations. Decide how simple keyword settings relate to
  typed settings and which choices must be explicit.
- Specify convergence, incomplete/failed operation results, calculator identity,
  bulk optimization evidence and compatible reference states. Review baseline
  energy normalization before setting regression expectations.
- Define optional persistence, automatic recording, dataset and campaign
  interfaces and compatibility/migration policy after the scientific model is
  established. Keep version naming separate from the target architecture.

Do not implement the sketches until the corresponding contracts are reviewed.

## 13. Baseline sources and traceability

| Workflows | CALM v1.0.0 repository sources |
| --- | --- |
| W01–W02 | `examples/tutorials/first_interface.py`, `docs/learn/first-interface.md`, `docs/use/surfaces.md`, `calm/public/inputs/settings.py` |
| W03 | `examples/tutorials/compare_candidates.py`, `docs/understand/coherent-matching.md`, `calm/public/collections/candidates.py`, `calm/public/workflows/interface_build.py` |
| W04 | `examples/lif_li2o_low_index_pareto.py`, `calm/analysis/pareto.py`, `calm/public/collections/candidates.py` |
| W05–W06 | `examples/tutorials/refine_relax_evaluate.py`, `docs/understand/strain-registry.md`, `docs/understand/energetics.md`, `docs/reference/supported-scope.md`, `calm/public/inputs/potentials.py`, `calm/public/inputs/settings.py`, `calm/interface/building/_kernel.py` |
| W07–W08 | `public_api.md`, `docs/use/projects.md`, `docs/use/datasets-campaigns.md`, `calm/public/inputs/campaigns.py` |
| All | `design/design-principles.md`, `docs/reference/units-conventions.md`, `AGENTS.md` |

The baseline sources identify the reviewed scientific workflows and current
constraints. The proposed Python interface and time budgets are design choices,
not source-derived claims about existing capabilities or measured usability.
