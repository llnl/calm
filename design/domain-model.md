# CALM scientific domain model

**Status:** Proposed target design, Phase 3
**Baseline:** CALM v1.0.0
**Predecessors:** `design-principles.md` (CALM-D01–D15), `user-workflows.md` (W01–W08)

This document defines scientific object responsibilities, ownership, relationships,
state transitions and invariants. Names are proposed public vocabulary, not
claims about implemented exports. Exact signatures, defaults, module locations,
serialization schemas and migration policy belong to later design phases. No
scientific algorithm or public compatibility policy changes are authorized here.
The scientific scope remains that of Phase 1.

## 1. Design decisions

The target model has five principal scientific types: `Material`, `Surface`,
`InterfaceCandidate`, `InterfaceSearchResult`, and `Interface`. Collections and
operation-specific result objects support these types. ASE `Atoms` remains the
atomistic representation; NumPy arrays remain the numerical representation.
There is no new universal structure class, workflow engine, record base class,
or mandatory material-registration mechanism.

| Decision | Consequence | Requirements |
| --- | --- | --- |
| DM01: Domain state is independent of storage | A scientific object can be constructed, inspected and used without a project. | D01, D02, D11, D14 |
| DM02: Domain state is a snapshot | Inputs and prior results cannot be changed through aliases to mutable ASE or NumPy data. | D02, D06, D07, D12 |
| DM03: Preserve actual scientific dependencies | A candidate owns or references both immutable source surfaces; a built interface carries its candidate and construction state. | D03, D07, D11 |
| DM04: Separate scientific identity from population context and storage identity | Search ranking or saving cannot change the underlying correspondence. | D02, D03, D11, D12 |
| DM05: Distinguish geometry, calculation evidence and derived quantities | No single mutable interface object accumulates unverifiable energy and convergence fields. | D07, D09, D12 |
| DM06: Compose ordinary Python operations | Use a small collection API and domain-specific results rather than mandatory batch execution or generic result frameworks. | D03, D05, D08, D14 |
| DM07: Fail closed on missing scientific evidence | An inspectable partial result is not a successful result or an admissible reference. | D07, D09, D12 |

Here and below Dnn abbreviates CALM-Dnn. All decisions are proposed for review;
scientific conventions are inherited unless explicitly marked as open.

## 2. Object relationships and minimum vocabulary

```mermaid
flowchart TD
    MA[Material A] --> SA[Surface A]
    MB[Material B] --> SB[Surface B]
    SA --> C[InterfaceCandidate]
    SB --> C
    C --> I[Interface]
    C --> CC[CandidateCollection]
    CC --> S[InterfaceSearchResult]
    I --> R[Refinement or relaxation result]
    R --> I2[New Interface snapshot]
    I2 --> E[Raw energy result]
    I2 --> REF[Reference energy set]
    E --> Q[Interfacial quantity result]
    REF --> Q
```

Arrows depict scientific relationships or operations, not imports or ownership
of live mutable objects. A candidate does not own its search result. A search
contains candidates, and an interface retains its source candidate. A result
can hold input and output snapshots without the output retaining the enclosing
result object. Shared read-only values avoid redundant copies and reference
cycles. The model is a directed acyclic dependency graph, not a prescribed
execution pipeline. No generic graph framework is required to implement it.

| Role | Proposed types | Justification |
| --- | --- | --- |
| Scientific structures | `Material`, `Surface`, `Interface` | Distinct bulk, oriented slab and constructed interface invariants; each exposes ASE conversion. |
| Matching | `InterfaceCandidate`, `InterfaceSearchResult` | Exact buildable correspondence versus search population and audit evidence. |
| Collections | `SurfaceCollection`, `CandidateCollection` | W02 ambiguity-aware selection and W03/W04 filtering, aggregation and scoped Pareto analysis. |
| Calculation settings | Existing domain-specific settings, `EnergyConvention`, `Potential` | Validated scientific choices, reusable without mandatory construction by the caller. |
| Calculation evidence | `BulkOptimizationResult`, `StrainPartitionScan`, `RegistrySearchResult`, `RelaxationResult`, `EnergyResult`, `ReferenceEnergySet`, `InterfacialEnergyResult` | Distinct convergence, sampling, reference and normalization contracts. |
| Optional managed study | `Project`, `Campaign`, `Dataset` and their managed results | Persistence and repeated studies; outside the core scientific model. |

These are conceptual responsibilities, not a commitment to expose every type at
package top level. Small internal values (e.g., a coupled supercell recipe,
strain state, sampling point or calculator identity) are justified where they
encapsulate invariants. They need not become top-level classes. Do not add
parallel types for generated versus loaded, persisted versus transient,
prototype versus candidate, or refined versus relaxed interface merely to
express source or lifecycle stage. Do not require an interface collection when
an ordinary Python list suffices. A typed result is not a storage record.

## 3. Ownership, mutability and validation (DM01–DM03)

### 3.1 Snapshot contract

Scientific objects and settings behave as immutable snapshots after successful
construction. This is a semantic contract, not a requirement that every type
be implemented using a frozen dataclass. Frozen dataclasses alone do not freeze
NumPy arrays, ASE objects or nested metadata.

- At the boundary, capture the validated scientific contents of mutable input
  structures, arrays, settings and metadata. Subsequent caller mutation must
  not alter a previously accepted scientific state or its identity.
- `to_ase()` on each structure-bearing object returns a detached, mutable ASE
  structure, with independent positions, cell, species, periodicity, relevant
  arrays and constraints and supported nested metadata. It does not share a
  mutable calculator or cached results with its source. Do not promise to
  preserve unsupported metadata or constraints: report unsupported scientifically
  relevant state rather than silently discarding it.
- Public numerical properties expose independent arrays or genuinely protected
  read-only data. Writing an exported array, or changing nested metadata, must
  not change authoritative scientific contents. Avoid copying the entire object
  graph on every property access. Share validated immutable backing objects
  among related surfaces, candidates and results, particularly in large searches.
- Calculations use local working structures; they never mutate the input
  snapshot. Refinement, relaxation and bulk optimization return new states,
  including if they fail to converge and a meaningful terminal state exists.
- No in-place mutation of atom positions, cell, species or scientific settings
  through a CALM object is supported. Users can freely edit an exported ASE
  structure and deliberately import it as new input. Such an edit does not
  preserve previously established correspondence, energy, convergence or
  derived-reference evidence by default. Importing arbitrary edited interfaces
  with verified lineage is not part of this redesign's required scope.
- A complete object contains validated data needed for its advertised
  capabilities. For required fields, absence, NaN sentinels, loosely typed
  dictionaries, and placeholder IDs cannot masquerade as valid state. Optional
  evidence genuinely unavailable (e.g., no calculation was performed) remains
  explicitly absent. Partial execution diagnostics are represented by result
  status, not by fabricating a buildable or converged object.

The implementation should reuse the existing validated science and minimize
memory overhead; snapshots do not entail deep copying each surface per match.
Do not introduce a generic immutability or caching framework merely to satisfy
this contract. Resource lifetimes of a live calculator are a separate concern.

### 3.2 Coordinate and unit conventions

Preserve `docs/reference/units-conventions.md`. In CALM's mathematical
expressions a basis matrix has vectors as columns; ASE cell vectors are rows.
For a nonsingular column cell `L`, a fractional column vector `s` maps to
Cartesian position `L @ s`. For an ASE row cell `L.T`, a row fractional vector
maps to `s @ L.T`. The adapter must transpose deliberately, not reinterpret
storage. Test with nonorthogonal cells, for which errors cannot hide behind
symmetry.

Lengths, gap and vacuum use angstrom; areas use angstrom squared; energy uses
eV; force uses eV/angstrom. Strain and fractional translations are dimensionless;
angles have explicit units. The exact reference frame, shape and sign of any
exposed transform are part of its contract. Use exact integer types for Miller
indices, supercell maps, atom counts and formula-unit counts; reject ambiguous
Boolean-as-integer and silent rounding. Preserve supported numerical tolerance
and conditioning policies rather than tightening or relaxing them implicitly.

## 4. Material: one scientific bulk state

`Material` represents a particular periodic bulk structure, not an abstract
chemical substance, database entry, or collection of all polymorphs. Two
structures with the same reduced formula can be different material states.

**Why retain it?** W01/W02 must accept raw ASE structures directly, whereas W05
requires optimized bulk state, effective settings and calculator-consistency
evidence to survive slab construction. A small domain object carrying these
invariants is justified. Raw ASE input is normalized at the operation boundary;
no separate user step or label is required. A source file is read by ASE (or an
optional thin convenience function); reading is not material registration.

Minimum scientific state:

- Source periodic atomistic bulk snapshot, cell, periodicity and composition.
- Applicable standardized conventional and primitive cells, actual
  standardization settings, exact-current transform provenance and symmetry
  evidence used in surface construction. Preserve input-to-standardized frame
  relationships. Distinguish the input structure from the standardized one;
  document which geometry `to_ase()` returns. Do not silently standardize an
  optimized geometry in a way that invalidates the optimization certificate.
- Bulk state: unoptimized input or calculator-optimized geometry with the
  applicable evidence; distinguish converged from merely terminal geometry.
- For optimization: source state, actual calculator identity when established,
  effective optimizer/cell controls, terminal structure and convergence evidence.
  Retain the original evidence, not a mutable pointer to a live optimizer.

Properties such as reduced formula, symmetry and lattice parameters describe
the associated state; they are not independent writable fields. A name may be
optional descriptive metadata; it is not scientific identity. Avoid a second
public `Bulk` type containing a conflicting representation. Internal `Bulk`
standardization may remain as a helper if it has a clear role. Exactly how to
attach bounded optimization evidence without cyclic references, and which
standardized structure views to expose, will be specified in Phase 4.

**Operation:** `optimize_bulk` accepts a material or suitable ASE bulk and
returns a `BulkOptimizationResult` whose `material` is a new bulk state. W05
checks convergence before proceeding. Unoptimized ASE bulk remains a valid
geometric input; calculator-backed protocols must explicitly check the bulk
history they require. No false claim that a raw input is calculator-equilibrated.

## 5. Surface: an oriented finite slab

A `Surface` is an actual finite atomistic slab, not just a Miller plane or a
termination label. A bulk/Miller-index pair may produce multiple surfaces.
Each surface is associated with exactly one source material state and one
resolved slab generation choice.

Minimum scientific state:

| Information | Meaning |
| --- | --- |
| Material | The actual bulk state used, with applicable standardization and optimization evidence. |
| Miller indices | Validated plane orientation in the declared crystallographic basis, retaining necessary original notation/transform. |
| Terminations | Both top and bottom labels, exact termination shift and structured termination identities; a label alone is not an identity. |
| Geometry | Realized finite ASE slab, periodicity, layer convention, thickness, vacuum, composition and constraints. |
| Surface basis | Primitive in-plane basis, outward normal/frame, oriented slab transforms, and relevant surface symmetry operations/evidence. |
| Generation settings | Effective size mode and resulting thickness/layers, tolerances, standardization and other result-affecting controls. |

The geometric area is derived from the realized in-plane vectors. Surface
symmetry used in matching must respect the baseline decorated slab and chosen
policy. A side used in a match is not a new surface object: the ordered pair
establishes A's top and B's bottom as the contacts. Surface state preserves both
faces so that role reversal is an explicit new ordered problem. A finite slab
with a given termination is not evidence of equilibrium surface stability.

`generate_surfaces` returns a `SurfaceCollection` with stable ordered membership
and effective generation context. `.one(...)` returns exactly one matching
surface or reports zero versus ambiguous matches and available discriminants.
Enumeration order is not a ranking. Preserve existing supported exact
termination enumeration and frame/transform evidence; do not replace it with
chemistry labels or a simplified independent slab builder. Layers versus target
thickness must resolve unambiguously. Construction uses the actual selected
finite slab, not a new slab inferred from its formula and Miller index.

## 6. InterfaceCandidate: exact coupled crystallographic correspondence

A candidate is a construction recipe, not a structure with interfacial atoms,
not an energy result, and not an index in a ranked table. It is sufficient to
build the corresponding interface without a project, search lookup, or rerun
of enumeration. Candidate objects refer to both source surfaces by shared
immutable state, not by database foreign keys. The same candidate can generate
many interfaces.

Minimum scientific state:

- Ordered `surface_a`, `surface_b` with exact contact faces and realized source
  slab structures. The role of A and B is not silently interchangeable.
- Coupled primitive integer supercell maps `N_A`, `N_B` (2 by 2), Cartesian
  gauges and any necessary orientation/handedness evidence. The maps use the
  same abstract interface-cell coordinates. For side i, the positive index is
  `abs(det(N_i))`; maps are full rank. Preserve the existing allowed proper or
  explicitly permitted reflection policy, not an assumed independent rotation
  of each surface.
- Exact canonical pair identity, policy/version and admitted source evidence
  (including repeat factors, source index pairs and representative witness as
  required by the coupled-v2 baseline). Retain the actual coupled relation; a
  pair of independent HNF labels or scalar mismatch values is insufficient.
- Geometry-derived mismatch measures, predicted atom count and buildability
  evidence. Distinguish an accepted match from an established buildable recipe;
  actionable validation failure must prevent invalid construction.
- Origin search context, including resolved settings, score and original
  population membership evidence when known (see section 7). This is not part
  of intrinsic crystallographic identity.

For the baseline aligned relative metric, write G_A and G_B for positive
symmetric 2 by 2 Gram matrices of the coupled bases, in the same abstract
coordinates. Define

```
M = G_A^(-1/2) G_B G_A^(-1/2)
E = 0.5 log(M)
epsilon_i = 0.5 log(mu_i), mu_i eigenvalues of M
max_principal_strain = max_i |epsilon_i|
strain_norm = sqrt(epsilon_1^2 + epsilon_2^2)
d_cell = 2 strain_norm
d_area = sqrt(2) |epsilon_1 + epsilon_2|
d_shape = sqrt(2) |epsilon_1 - epsilon_2|
```

The admission metric is not the strain subsequently imposed on each side after
partitioning. Retain signed principal strains, the existing exact comparison
and ranking rules, and diagnostic quantities needed to interpret results.
Predicted atom count must correspond to the canonical primitive supercell
recipes applied to the actual selected finite slabs, not to a source repeat
or an unrelated representative. The realized atom count is validated on build.
Score is search-settings-dependent geometric ranking, not an energy. Do not
store mutually inconsistent copies of derived quantities: calculate or validate
cached values at a single scientific boundary.

`candidate.build(...)` is a convenient domain method because construction
naturally consumes this recipe. Its implementation delegates to the same
scientific operation used by all managed or batch paths. It builds the exact
candidate regardless of Pareto membership; no ranking, re-enumeration or
candidate replacement occurs. Invalid or non-buildable inputs fail explicitly.

## 7. InterfaceSearchResult and candidate collections

### 7.1 Search-level evidence versus candidate-level science

An `InterfaceSearchResult` represents one bounded ordered-pair search, with
source surfaces, effective search settings, retained `CandidateCollection`,
scientific algorithm/policy versions, symmetry evidence, completeness and
population evidence. It owns the retained membership and search statistics,
not unique mutable copies of every source surface. It exposes audit detail on
demand without requiring users to understand persistence records.

Distinguish these counts/statuses explicitly:

- Accepted source correspondence descriptions (including repeats and other
  multiple descriptions of the same primitive relation).
- Unique admitted canonical candidates before ranking/retention.
- Retained canonical candidates accessible to the user.
- Whether finite enumeration completed under its declared policy, and whether
  the retained set is truncated by the effective cap. A completed bounded
  enumeration does not establish an unbounded search. A cap is not the same as
  enumeration stopping early; an interrupted/incomplete search cannot certify
  a full admitted population. Preserve rejected/inconclusive categories and
  baseline enumeration evidence needed to qualify completeness.

An empty completed result is valid. An incomplete/failed search cannot claim
that no matches exist. If the implementation supports partial results, label
their scope explicitly; otherwise reject the incomplete operation with useful
diagnostics. No relaxation of admission constraints occurs implicitly.

### 7.2 Identity and search occurrence

The same canonical candidate may occur in different searches (e.g., different
bounds or weights). Its geometric correspondence and intrinsic metrics can
agree while score, rank and Pareto evidence differ. Retain an immutable compact
origin-context value shared by members of one search and per-member evidence.
This need not be a separate public `CandidateOccurrence` class; one public
candidate object can expose the geometry and its origin context, with internal
sharing. It must not refer back to the entire result or project. Detached
collection members remain fully usable after the parent result is discarded.

Intrinsic identity is not Python object identity, a rank, a short display ID,
a project-local name, or a hash of a table row. Search occurrence identity
includes the originating search and candidate relationship. Filtering and
aggregation do not rewrite either intrinsic identity or original membership.
Do not silently merge different occurrences; the same correspondence can be
retained twice when explicitly aggregating multiple searches. Any scientific
uniqueness/deduplication operation must state its equivalence rule and scope.
Do not accidentally identify differently terminated slabs or reversed ordered
contacts by the same lattice key. Preserve baseline canonicalization semantics,
including explicit exchange equivalence only when scientifically allowed.

### 7.3 Collections are views of selected members, not execution managers

`CandidateCollection` is a finite sequence with iteration, indexing, slicing,
length, and documented deterministic order. It accepts a finite iterable of
candidate objects for W04. Construction retains order and origin evidence;
filtering, sorting, Pareto selection and top-N selection return new collections.
The source collection is unchanged. A user must be able to inspect and build an
individual selected member, including a dominated candidate. No database,
workspace, calculator, or automatic computation is required. Empty collections
are first-class. Invalid filter fields or incompatible ranking semantics fail
explicitly. A table/export is a projection, not a buildable candidate.

Pareto membership must retain its population and policy:

- `scope="search"` uses the original search front of the full admitted
  canonical population, computed before rank/cap, restricted to members
  available in the current collection. For mixed search origins, require an
  unambiguous interpretation (proposed: reject mixed-origin search-scoped
  requests and direct the user to collection scope or individual results).
  Missing authoritative full-population evidence must not silently trigger a
  recomputed front. A retained collection can omit members of the full front.
- `scope="collection"` evaluates the front over exactly the current members,
  with scope/population recorded in the returned selection, not by overwriting
  any candidate's original membership flag. It is meaningful even for a subset
  if labeled as such. W04 requires completed, untruncated source populations
  before claiming an aggregate full-population comparison.
- Preserve baseline minimization of exact atom count and the canonical
  `d_cell` comparison key (12 decimal places in v1.0.0), with identical-objective
  nondominated ties and deterministic ordering under the policy. No tolerance
  or tie-policy change is implied. Keep rank and score separate from Pareto
  membership; ranking across search contexts requires documented comparability
  or explicit metric choice. W04 compares common physical objectives rather
  than assuming arbitrary scores across searches are interchangeable.

Use ordinary Python collections for general-purpose batches; specialized
collections are justified only where domain selection semantics add value.
Keep display, plot and tabular export separate from the authoritative state.

## 8. Interface: an atomistic state of a coherent interface

`Interface` represents one actual configuration of atoms and cell, with a
scientifically sufficient construction history. It is not a mutable workflow
controller and must not be a persisted record wrapper. Built, strain-refined,
registry-refined and relaxed configurations share the same representation;
operation evidence and actual geometry distinguish them.

Minimum scientific state:

- Source candidate and ordered surfaces/materials, with all transitive evidence
  needed for supported subsequent operations.
- Realized atomistic geometry (including cell and periodicity), side membership
  (A/B atom indices or an equivalent exact partition), composition and relevant
  constraints. Side membership is exhaustive, disjoint, within bounds and
  aligned with atom ordering; operations preserving composition preserve this
  mapping. Do not infer side solely from element or z coordinate after relaxation.
- Construction settings: alpha, common in-plane cell, both periodic contact gaps,
  fractional registry, and effective settings. Gap/vacuum/registry values are
  construction or refinement coordinates, not guaranteed measurements of the
  final relaxed geometry.
- Strain/deformation state: actual coupled-cell relationship, per-side affine
  maps, frame transforms and applicable construction/total deformation
  accounting; retain strain evidence needed for strained-bulk references.
  Distinguish original coherent partition from additional cell relaxation.
- Scientific lineage: which input state and operation produced this geometry,
  and applicable calculator, convergence, objective or selection evidence.
  Do not embed an entire enclosing result object recursively. A minimal immutable
  evidence value may be shared by the output state and operation result.

`alpha` lies in [0,1]; alpha=0 leaves A unstretched in-plane; alpha=1 leaves B
unstretched in-plane. Intermediate states follow the existing SPD geodesic
partition. The common in-plane cell must be consistent with both side maps
and actual realized geometry at construction. Registry uses common-cell
fractional coordinates on a 2D torus, with canonical representative in [0,1).
The standalone interface is a fully periodic bicrystal without external
boundary vacuum. It has distinct A-top/B-bottom and B-top/A-bottom contact
separations; do not assume those junctions are crystallographically equivalent.
Isolated `Surface` snapshots retain their own vacuum. The interface area is the norm of the cross
product of its actual first two cell vectors, in angstrom squared. Do not
substitute a prototype area for realized area silently. Exact interface
multiplicity is supplied by the chosen energy convention, not inferred from
atom-block count. A coherent structure does not guarantee a local or global
energy minimum, mechanical stability, or thermodynamic compatibility.

### 8.1 State transitions

| Operation | Input | New output/evidence | Invariants |
| --- | --- | --- | --- |
| Build | Candidate | Interface | Exact ordered correspondence; validated composition, side mapping, common cell and settings. |
| Strain-partition scan | Interface and calculator controls | Scan with sampled interfaces and selected interface when valid | For supported construction-stage inputs, same candidate, contact faces, composition, gap/vacuum and appropriate initial registry; new common cell and deformation evidence per alpha. |
| Registry search | Interface and calculator controls | Registry result with best sampled interface when valid | Same candidate, alpha, common in-plane cell and composition; fixed gap in W05; optional supported gap search explicit. |
| Relaxation | Interface and calculator controls | Relaxation result and valid terminal interface when available | Preserve ordered origin and atom membership; fixed-cell protocol preserves cell; supported cell relaxation records changed cell and deformation accounting. |
| Raw energy | Particular structure state and calculator | Energy result | No geometry mutation; energy tied to evaluated state. |
| Save/load | Scientific object | Equivalent scientific object on retrieval | Does not rerun calculation or change scientific state. |

The operations are not valid on every possible state. Rebuilding from a
candidate creates a new unrelaxed interface, not a modification of an existing
relaxed model. A refinement method that reconstructs ideal slab positions must
not accept a relaxed state and silently discard its relaxation. Phase 4 defines
allowed input states based on existing capabilities; unsupported transitions
must fail explicitly. Do not add an elaborate state-machine framework; test
scientific preconditions directly. A stage label alone is not convergence proof.

## 9. Calculators and result objects

### 9.1 Calculator boundary

`Potential` is an optional reusable specification for supported calculator
providers. Separate serializable scientific identity (family/model/version,
options, weights or content identity as applicable, and effective execution
settings) from a live ASE calculator instance with runtime caches and external
resources. Accept direct supported ASE calculators for appropriate operations
without forcing all users to construct a `Potential`. Never place a live
calculator on authoritative immutable structure state, serialize arbitrary
Python objects, or invent a fingerprint for an unknown model. Supported
reconstructible specification versus unknown/external identity is explicit.
Record effective identity at evaluation; later mutation of a caller's options
must not change recorded evidence. Unknown identity can be valid for supported
raw execution, but does not establish compatibility or reproducibility for
operations requiring that evidence.

The calculator lifecycle, sharing, cloning/factory rules, supported adapters,
provider initialization and reproducibility guarantees will be fixed in Phase 4.
No implicit model download, project initialization or external job submission
is required by the geometry path. Do not hide external side effects of an
explicit calculator operation. Reuse existing provider validation and identity
logic when separating it from project orchestration.

### 9.2 Operation-specific evidence

Settings describe a request. Results describe what actually happened. They
must not be interchangeable. Each applicable result owns the effective settings,
input snapshot or sufficient immutable reference, output snapshot if valid,
scientific diagnostics, calculator identity where relevant, and execution
status. Status vocabulary and exception types will be specified in Phase 4;
not-started, completed, nonconverged, failed and incomplete evidence must not
be conflated. Do not require a universal `Result` superclass or generic
payload dictionary. Common implementation helpers are sufficient.

| Result | Minimum evidence and behavior |
| --- | --- |
| `BulkOptimizationResult` | Input bulk, terminal material when valid, actual optimization controls, calculator, convergence and relevant stopping diagnostics. |
| `StrainPartitionScan` | Source interface, effective alpha samples, per-sample interface/deformation and objective evidence, units, failures and deterministic selection; `best_interface` only for a scientifically valid selected point. |
| `RegistrySearchResult` | Source interface, initial state, actual translation/gap settings, seed/RNG/protocol as applicable, sampled/proposal trace and outcomes, objective/units, valid best state. Best sampled is not global optimum. |
| `RelaxationResult` | Input and terminal interface, fixed/variable cell protocol, optimizer/filter/mask and effective tolerances, step counts, force/stress or optimizer-space residual evidence appropriate to protocol, convergence and actual stopping reason. |
| `EnergyResult` | Exact evaluated structure, total energy in eV, calculator and effective evaluation evidence. No implied interfacial energy or convergence. |
| `ReferenceEnergySet` | Ordered A/B references for one target state, convention, compatible energies, structures and reference-generation/relaxation evidence or explicitly manual provenance. |
| `InterfacialEnergyResult` | Actual raw energy, reference set, convention, quantity name, numerator, area source/value, multiplicity, denominator and values in eV/angstrom squared and J/m^2. |

A scan may have unsuccessful samples. Retain their status and do not substitute
invented numerical scores. Selection must follow its declared policy; a valid
best sample from a partial run must be labeled partial, and must not imply the
full planned sampling completed. No valid sampled objective means no best
interface. Nonconvergence retains useful diagnostics and a valid terminal
geometry if available, but cannot provide evidence of successful relaxation.
A later raw energy calculation on that state does not certify convergence.
For variable-cell relaxation, record and test the actual convergence criterion,
not an atomic-force scalar alone. Results should have informative short
representations and expose detailed trace/table data on demand. Preserve
baseline protocol evidence without requiring a project `run` ID to inspect it.

## 10. Energy reference domain and derived quantities

`EnergyConvention` must make the formula, area policy and exact positive
interface multiplicity explicit, with compatible reference states. The
following are distinct quantities, not different labels for a raw energy.
For multiplicity m and normalization area A > 0, preserve the baseline signs:

| Formula | Numerator (eV) | Quantity |
| --- | --- | --- |
| `interface_excess_strained_bulk` | E_int - n_A mu_A - n_B mu_B | Strained-bulk interface excess energy |
| `work_of_separation_unrelaxed_surfaces` | E_A_iso + E_B_iso - E_int | Work of separation |
| `work_of_adhesion_relaxed_surfaces` | E_A_rel + E_B_rel - E_int | Work of adhesion |

Divide by m A, then convert from eV/angstrom squared to J/m^2 with the existing
factor 16.02176634. The n_i are exact positive bulk formula-unit counts and mu_i
are energies per reduced bulk formula unit. For surface references, preserve
the supported cleavage geometry and reference relaxation conventions. Do not
infer unsupported nonstoichiometric reservoirs. Calculated references require
actual compatibility checks (including target structure, ordered side
assignment, cell/deformation, composition, calculator, convergence where
required, and convention); equality of labels or a common formula is not
sufficient. Fixed-cell requirements and variable-cell exclusions for the
supported calculated surface-reference workflows remain in force. Preserve the
unrelaxed scaled-position strained-bulk reference mode and applicable existing
capability limits. Manual references remain possible with explicit units,
identity/evidence and limitations; user assertion does not turn them into
independently computed references. No derived result on missing or incompatible
required evidence.

The area may be the actual realized cell area or the explicitly supported
prototype area under the selected convention. Record both the chosen source
and actual normalization value; do not silently change the baseline area
policy. Interface multiplicity depends on periodic geometry and reference
process. W06's one-contact example versus v1.0.0 Cu/Ni tutorial multiplicity of
two remains an open scientific qualification issue; this document does not
resolve it by renaming a class or changing an energy default. Establish the
actual geometry and cleavage reference before adopting numerical regression
expectations.

## 11. Scientific identity, provenance and optional persistence

Distinguish three concepts throughout the design:

1. Scientific state and equivalence: structure and scientific settings,
   exact coupled correspondence, relevant algorithm policy, and evidence
   needed to interpret the result. Existing versioned canonical identity and
   invariant checks are important assets. Do not replace them with Python
   object identity, array memory addresses or unchecked labels. Separate
   structure equivalence from calculation identity; symmetry or gauge
   equivalence does not automatically imply equivalence of every calculation.
2. Calculation/population context: the particular search, origin settings,
   protocol, sample, result and parent state. Same geometry may be produced by
   different calculations; record the actual origin. A score or collection
   view is not crystallographic identity. A new calculation does not overwrite
   the original state or evidence.
3. Persistence identity: project-local names, record IDs, transactions, stored
   artifacts and bookkeeping. These are managed by the optional study layer.
   A scientific object has no required database handle or project key.

Scientific identity need not be identical to historical stored IDs. Exact
identifier encodings and equality/hash semantics remain Phase 4/5 decisions;
no public promise of ordinary Python `==` on arbitrary arrays, no mandatory
new digest scheme, and no requirement to migrate old identifiers here.
Preserve baseline scientific canonicalization, not necessarily its record
schema. Human labels and display representations may differ without changing
scientific state. Avoid storing duplicated authoritative fields; projections
are derived or validated at their boundary.

Saving a scientific object must explicitly capture sufficient transitive
scientific dependencies and evidence (or fail for unsupported state). Loading
returns the same scientific types, fully usable without queries for missing
source structures or silently re-executing operations. A persistent adapter may
share immutable objects in memory, but no live project connection is required
for subsequent scientific operations on a loaded object. Evidence can include
references to external immutable resources when appropriate, but missing
scientifically required payload must be diagnosed rather than hidden.
Scientific lineage can be represented by typed parent references and compact
operation evidence; detailed execution trace can remain separate, without
turning every object into a complete study graph. Project naming, transactions,
concurrency, artifact lifecycle, schema migration and backward compatibility
remain separate future specifications. Campaigns and datasets consume these
objects and explicit result populations; they do not own scientific algorithms.

## 12. Relationship to the current implementation

The following source mapping is based on the uploaded v1.0.0 repository. It is
an investigation guide, not a proposed module move list or a claim that all
legacy implementations satisfy the target invariants.

| Target responsibility | Existing source to inspect/reuse | Main design gap |
| --- | --- | --- |
| Material | `calm/bulk/bulk.py`, `calm/bulk/provenance.py`, `calm/public/inputs/materials.py`, `calm/public/workflows/material_optimization.py` | Unify scientific bulk state with optimization evidence; avoid mandatory named/persisted material and exposed mutable structures. |
| Surface | `calm/slab/slab.py`, `calm/slab/oriented/`, `calm/public/records/generated_surface.py`, `calm/public/workflows/surfaces.py` | Internal `Slab` and public persisted projection have different contracts; one validated scientific object must retain full termination and transform state. |
| Candidate | `calm/interface/model.py` (`InterfacePrototype`, `SupercellRecipe2D`, `PairIdentity2D`, `MatchSourceProvenance2D`), `calm/public/records/interfaces.py` | Preserve exact coupled build recipe and source slabs in a directly usable public object; do not use scalar projection as sole state. |
| Search/collection | `calm/interface/results.py` (`PrototypeSearchResult`), `calm/interface/matching/`, `calm/analysis/pareto.py`, `calm/public/collections/candidates.py`, `calm/public/records/search.py` | Separate search population evidence from persistence-backed candidate collections; keep original versus recomputed fronts distinct. |
| Interface | `calm/interface/model.py` (`Interface`), `calm/interface/building/`, `calm/interface/pipeline.py`, `calm/public/records/interfaces.py` (`InterfaceModel`), `calm/project/domain/contracts/derived_interface.py` | Replace multiple public representations and partially populated internal carrier with a validated scientific snapshot; maintain exact side/deformation accounting. |
| Strain state | `calm/interface/types.py`, `calm/interface/results.py`, `calm/interface/refinement/strain.py`, `calm/project/domain/contracts/strain_state.py` | Two distinct `StrainState` classes currently exist. Keep full needed mathematical evidence and one unambiguous public meaning, not two competing representations. |
| Calculator | `calm/public/inputs/potentials.py`, `calm/calculators/spec.py`, `calm/calculators/identity.py`, `calm/calculators/runtime.py` | Distinguish reusable specifications from runtime calculator state; preserve validation and identity evidence. |
| Refinement/relaxation | `calm/interface/refinement/`, `calm/public/records/followups.py`, `calm/project/domain/contracts/refinement_result.py`, `calm/project/domain/contracts/relaxation.py`, `calm/project/application/followups/` | Move reusable scientific execution and validation outside project dependency, not simply rename project-backed run results. |
| Energy/reference | `calm/interface/energy/contract.py`, `calm/interface/energy/reference.py`, `calm/interface/results.py`, `calm/project/application/followups/reference_energy.py`, `calm/project/domain/contracts/energy_result.py` | Separate raw evaluation from reference evidence and derived interfacial quantities; preserve exact normalization and compatibility checks. |
| Persistence | `calm/public/project.py`, `calm/project/`, `calm/serialization/` | Translate stored data to scientific types; keep persistence record validation and orchestration separate from reusable scientific validation. |

Some existing science contracts currently reside under `calm/project/domain/`;
reuse their scientifically meaningful rules in a persistence-independent
location or boundary. Do not duplicate validation between a new standalone API
and the project adapter. The later architecture specification decides which
modules change, which remain, and which legacy compatibility wrappers survive.

## 13. Acceptance criteria and traceability

All criteria below describe future tests, not tests executed against v1.0.0.
Use small deterministic fixtures and independent expectations wherever possible;
compare scientifically equivalent states, not raw persistence record bytes.

| ID | Observable criterion | Workflow / requirements |
| --- | --- | --- |
| DM-T01 | Pass raw ASE bulk directly to surface generation without project or registration; compare with equivalent validated material input. | W01/W02; D01,D02,D05,D06 |
| DM-T02 | Mutate caller atoms, arrays and nested metadata after construction and mutate detached ASE/array exports; original scientific state, calculations and prior saved result remain unchanged. | W01/W02/W07; D02,D06,D11,D12 |
| DM-T03 | Resolve unique top/bottom termination and exact shift; zero/multiple matches fail distinctly. Check nonorthogonal frame conversions and preserve actual source slab/transform evidence. | W02; D06,D07,D09,D12 |
| DM-T04 | Extract chosen candidates, discard enclosing search, build any valid selected member including a non-Pareto one. Check exact coupled maps, source faces, determinant, composition and realized atom count independently. | W03; D01–D04,D12 |
| DM-T05 | Produce the same intrinsic match in differing search settings; distinct search contexts remain inspectable; filter and aggregate without rewriting original evidence or silently deduplicating. | W03/W04; D02,D03,D07,D12 |
| DM-T06 | Use a fixture with ties, dominated matches and retention cap; compare search-scoped and collection-scoped fronts, detect incomplete/empty results and retain exact counts. Check W04 nine-pair full population separately. | W03/W04; D03,D07,D09,D12 |
| DM-T07 | Build alpha endpoints and interior partition; check common cell, per-side strain, mapping, periodic registry and invariants. Earlier input and output snapshots stay unchanged across refinement. | W03/W05; D03,D07,D12 |
| DM-T08 | Preserve optimized bulk state/evidence through surface and candidate creation. Reject calculator-incompatible histories when required. Compare seeded registry traces and distinguish missing best/partial results. | W05; D06,D07,D09,D12 |
| DM-T09 | Validate fixed-cell and supported variable-cell relaxation evidence; nonconverged terminal geometry is not accepted as converged reference. Raw evaluation cannot certify relaxation. | W06; D07,D09,D12 |
| DM-T10 | Verify reference formulas, signs, unit conversion and actual area/multiplicity independently; reject wrong target, composition, calculator, reference state and unsupported variable-cell surface-reference workflows. | W06; D07,D09,D12 |
| DM-T11 | Round-trip material, surface, candidate, search, interface and supported result in a fresh process; close project and continue scientific use without recomputation or hidden writes. Retain origin context and transitive dependencies. | W07; D01–D04,D11,D12 |
| DM-T12 | Verify no mandatory provider/project initialization on geometry path; live calculator state not serialized or shared by ASE exports; report insufficient identity for compatibility claims. | W01/W05/W06/W07; D01,D06,D10,D11 |
| DM-T13 | Compare ordinary Python study and synchronous managed campaign scientifically, with explicit case membership and failures; dataset projection does not mutate scientific state. | W04/W08; D03,D04,D11,D12 |
| DM-T14 | Confirm meaningful representations and public type annotations; benchmark realistic multi-pair collections for shared snapshot memory behavior; no public record lookup in core tasks. | W01–W08; D05,D08,D13–D15 |

Phase 4 must turn these obligations into API contracts and executable examples.
Phase 6 will assign test fixtures, resource budgets, regression tolerances and
implementation milestones. Preserve the baseline scientific tests when replacing
obsolete architecture constraints. No production code changes are authorized
by approving this design alone.

## 14. Decisions deferred to subsequent phases

- Public signatures, type names/exports, settings versus keyword resolution,
  exact collection methods, return and error contracts, and accepted input
  states for each operation (Phase 4).
- Exact scientific identity/equality policy at the API boundary, representation
  of shared search context and immutable structure/evidence payloads, calculator
  lifecycle and supported external input adapter contracts (Phases 4–5).
- Module dependency graph, placement of scientific validation currently under
  project modules, and efficient reuse of existing matching/building kernels
  (Phase 5).
- Project saving/loading mechanics, schema compatibility and migration; public
  v1.0 API compatibility and whether the release is v1.1 or v2.0 (separate
  decisions, not imposed by current branch name).
- Scientific regression qualification of the Cu/Ni energy normalization issue
  and any other baseline scientific discrepancies, with independent expected
  results and justified tolerances (Phase 6 before affected implementation).

No changes to scientific methods, physical defaults, calculator support,
retention policy, or reference formulas are approved implicitly by this model.
