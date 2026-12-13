# CALM public scientific API

**Status:** Proposed target design, Phase 4; not implemented
**Baseline:** CALM v1.0.0 (`v1.0.0` tag)
**Predecessors:** [Design requirements](design-principles.md),
[User workflows](user-workflows.md), [Domain model](domain-model.md)

This document defines the proposed supported Python interface and its behavioral
contracts. It supersedes provisional signatures in W01–W08 where explicitly
noted. It does not supersede the scientific invariants in the domain model or
authorize changes to scientific algorithms. The version and compatibility
policy for the release remain open. `public_api.md` at the repository root
continues to describe the currently implemented v1.0 API until implementation
and release documentation are updated.

## 1. Design decisions

| ID | Decision | Rationale |
| --- | --- | --- |
| API01 | One public scientific entry point per operation; top-level `calm` imports | Learn the scientific workflow, not internal module paths. |
| API02 | Accept ASE bulk inputs directly; return validated scientific snapshots | No mandatory material wrapper or project registration. |
| API03 | Use named keyword controls or a typed settings object, not both | Routine use is concise; repeated work is explicit and reproducible. |
| API04 | Expose candidate construction as `candidate.build()` | The candidate owns the exact recipe; no second ranking or search. |
| API05 | Use domain collections only for scientific selection | Ordinary Python sequences and loops suffice for batches. |
| API06 | Make complete, partial, failed and nonconverged outcomes explicit | Preserve scientific evidence without manufacturing success. |
| API07 | Use a common calculator boundary, independent of storage | ASE calculators and provider specifications are alternatives, not competing algorithms. |
| API08 | Separate exact scientific identity, occurrence context and project names | Selection, persistence and display must not alter scientific meaning. |
| API09 | Keep persistence and advanced study interfaces optional | The geometry workflow has no dependency on a project or calculator provider. |

All names below are target names, not an additional facade over v1.0.0.
Scientific code and managed execution must delegate to the same implementation.
The following is the target surface; whether any old imports survive as
compatibility adapters is a separate release decision.

## 2. Public imports and common call conventions

The ordinary workflow uses `import calm` and `ase.io.read` / `ase.io.write`.
The following names are intended to be available from `calm`. A scientist
should not import implementation modules such as `calm.project.domain`.

| Purpose | Public names |
| --- | --- |
| Bulk and surfaces | `tutorial_structure`, `Material`, `Surface`, `SurfaceCollection`, `generate_surfaces`, `optimize_bulk`, `BulkOptimizationResult` |
| Matching and construction | `search_interfaces`, `SearchSettings`, `InterfaceCandidate`, `InterfaceSearchResult`, `CandidateCollection`, `BuildSettings`, `Interface` |
| Calculator-backed operations | `Potential`, `BulkOptimizationSettings`, `StrainPartitionSettings`, `RegistrySettings`, `RelaxSettings`, `EnergySettings`, `scan_strain_partition`, `search_registry`, `relax_interface`, `evaluate_energy` |
| Results and energy references | `StrainPartitionScan`, `RegistrySearchResult`, `RelaxationResult`, `EnergyResult`, `EnergyConvention`, `ReferenceEnergySettings`, `ReferenceEnergySet`, `evaluate_reference_energies`, `manual_reference_energies`, `derive_interfacial_energy`, `InterfacialEnergyResult` |
| Optional study management | `open_project`, `Project`, `Campaign`, `CampaignCase`, `CampaignSettings`, `Dataset`, `DatasetSettings`, `DatasetFeature`, `DatasetTarget`, `DatasetSplitSettings` |
| Errors | `AmbiguousSelectionError`, `CalculationError`, `IncompleteSearchError`, `IncompatibleReferenceError`, `UnsupportedOperationError`, `ProjectPersistenceError` |

This is the intended principal import inventory, not a requirement to expose
internal evidence carriers or a universal superclass. Supporting immutable
value types (e.g. strain state, search origin, calculator evidence and trace
point) are documented through their containing object's attributes; stable
public import paths for their annotations will be specified with package
organization in Phase 5. Campaign report and validation report types are
similarly defined by their observable behavior in section 10. Avoid adding
redundant top-level convenience aliases for each method. Optional compatibility
exports, if approved, must be explicitly identified and separately tested.

### 2.1 Settings resolution

All scientific controls have one canonical typed representation. For operations
that support both forms, the following are equivalent:

```python
matches = calm.search_interfaces(surface_a, surface_b, max_atoms=500)

settings = calm.SearchSettings(max_atoms=500)
matches = calm.search_interfaces(surface_a, surface_b, settings=settings)
```

- With `settings=None` or omitted, supplied control keywords override the
  documented defaults. The resulting settings are validated and normalized.
- With a settings instance, do not supply **any** keyword belonging to that
  settings type, even if its value equals the setting or is `None`. Raise
  `TypeError` before scientific work. Calculator arguments and other independent
  operation inputs are not settings overrides.
- Unknown keywords raise `TypeError`. Do not accept an unvalidated `**kwargs`
  bag, arbitrary settings dictionaries, or implicit coercion of strings to
  numbers. Accept compatible NumPy real/integer scalar types, not booleans as
  numbers. All numeric quantities must be finite unless an explicit optional
  value is allowed. Exact counts and integer matrices must not be rounded.
- In the signatures below, `**controls` is **specification shorthand** for
  precisely the named settings fields in the corresponding table, not a
  generic public extension mechanism. Implement discoverable keyword-only
  parameters and typed overloads or an equivalently discoverable typed keyword
  interface. Distinguish omitted keywords from explicitly passed defaults
  internally; no user needs to import a sentinel. IDEs, `help()` and docs must
  show accepted names, effective defaults, units and valid choices.
- The settings objects are validated snapshots at successful construction.
  Normalize mutable sequences/mappings and expose immutable or detached data.
  Results expose resolved settings rather than only the caller's request;
  separately record any requested-versus-effective distinction (e.g. seeds or
  default retention). No storage identifiers in standalone settings.

A quiet interactive operation is the default; no unsolicited multi-stage
console logs, plots or files. Explicit export and calculator operations have
stated side effects. Normal Python logging may report diagnostics. Optional
progress reporting must not change scientific results or be a prerequisite.

### 2.2 Units and ownership

Phase 3 sections 3 and 10 are normative. Lengths are angstrom, areas angstrom
squared, total energies eV, forces eV/angstrom, fractional coordinates and
strains dimensionless. Use unit-bearing names for derived energies and force
residuals. For all exposed transforms use the mathematical column convention;
`Atoms.cell` uses ASE's row convention. Document reference frame and shape.
For every structure-bearing result, `to_ase()` returns a detached mutable
`Atoms` without shared calculator state; users may export with ASE or create
new inputs from edited atoms. No exposed writable data may invalidate prior
results. Retain shared immutable source surfaces among matches.

### 2.3 Identity and equality

Expose `scientific_id: str` on core states and `occurrence_id: str` on retained
candidates. They are opaque full versioned identities, not display ranks or
names. Core scientific identity includes actual relevant source states, ordered
faces, coupled recipe and state-defining geometry/settings; it excludes
persistence bookkeeping and search score. Candidate occurrences include the
origin search context. Identical reruns of the same deterministic search may
have the same origin identity; aggregating them still preserves list
multiplicity. The origin must distinguish differing effective scientific
settings and policy versions. Use the baseline canonical identity machinery
where applicable; changing equivalence requires explicit qualification. Phase 5
specifies canonical payload encoding and exact policy identifiers.

Do not make Python `==`, `hash()` or array comparison an implicit test of
scientific equivalence: for the initial target contract core snapshots and
collections use object identity for `==` and ordinary object hashing only if
consistent with that equality; users compare `scientific_id` or `occurrence_id`
for exact identity, and numerical quantities/invariants for scientific
agreement within tolerance. No automatic symmetry-equivalence claim for
relaxed structures. An object loaded from storage has equal scientific identity
and evidence, not necessarily the same Python object. The ID must never be a
process memory address or a database record key. Exact identity is not a
substitute for validation or approximate equivalence.

## 3. Bulk and surface interface (W01–W02, W05)

```python
def tutorial_structure(name: str) -> Atoms: ...

class Material:
    @classmethod
    def from_ase(cls, atoms: Atoms) -> Material: ...
    def to_ase(self) -> Atoms: ...
    def conventional_atoms(self) -> Atoms: ...
    def primitive_atoms(self) -> Atoms: ...

def generate_surfaces(
    material: Material | Atoms, *, miller: tuple[int, int, int],
    layers: int | None = None, thickness: float | None = None,
    vacuum: float = 10.0,
) -> SurfaceCollection: ...
```

`Atoms` denotes `ase.Atoms` throughout, not a new CALM type. Tutorial names are
exactly `lif`, `li2o`, `cu`, `ni`, each returning a fresh packaged bulk structure.
Users read arbitrary supported bulk inputs through ASE. `Material.from_ase`
validates a finite nonsingular fully periodic bulk state; raw bulk passed to
`generate_surfaces` goes through the same validation/standardization. Preserve
applicable symmetry and transforms; do not silently treat a surface as bulk.
`to_ase()` exports the particular bulk state, while the two explicitly named
methods export its standardized conventional/primitive representations. Do not
replace the source state with a standardized cell without recording the change.
Expose `formula: str`, `scientific_id: str`, and `optimization` (immutable
optimization evidence or `None`). Evidence must not refer back to the full
result that contains the material.

`miller` is one nonzero exact integer triple in the declared conventional
crystallographic basis; normalization and sign policy follow the baseline.
Use exactly one positive size input, `layers` (integer) or `thickness` (target
width in angstrom). Neither or both is a `ValueError`. This deliberately makes
the size mode explicit instead of silently choosing the baseline four-layer
fallback. `vacuum` is finite and nonnegative; the 10 angstrom default is the
baseline public slab path. Preserve the existing slab layer convention,
termination enumeration, tolerance and decorated-surface symmetry policy.
No alternate plane builder or new reconstruction capability is introduced.
Advanced surface-generation controls remain inspectable through generation
evidence; if exposure of a new numerical control is required, specify it
before implementation rather than forwarding arbitrary private keywords.

`Surface` exposes the following read-only properties (scientific frame and
structured evidence follow DM sections 3 and 5):

| Property | Type / meaning |
| --- | --- |
| `material` | `Material`, actual source bulk |
| `miller` | `tuple[int,int,int]`, resolved orientation |
| `termination_top`, `termination_bottom` | `str`, exact display labels |
| `termination_shift` | `int`, exact baseline enumerated shift selector |
| `termination_id` | `str`, full structured two-face identity |
| `layers`, `n_atoms` | `int`, realized construction count and atom count |
| `thickness`, `vacuum`, `area` | `float`, angstrom, angstrom, angstrom squared; realized geometry |
| `basis` | real `(2,2)` column basis in the slab plane |
| `normal` | real `(3,)` unit normal in the declared Cartesian frame |
| `generation`, `scientific_id` | immutable effective generation/transform/symmetry evidence, exact identity |

`Surface.to_ase() -> Atoms` returns the realized finite slab, not a regenerated
slab. `SurfaceCollection` is a finite sequence (see section 5 for sequence
rules), with `one(*, termination_top: str | None = None,
termination_bottom: str | None = None, termination_shift: int | None = None)
-> Surface`. Match all specified selectors exactly and case-sensitively. No
selector means require a singleton. Zero matches raise `LookupError` with
available choices; multiple raise `AmbiguousSelectionError` with distinguishing
labels and shifts. No positional guess or chemistry-label-only identity.

## 4. Search and construction (W01, W03–W04)

```python
def search_interfaces(
    surface_a: Surface, surface_b: Surface, *,
    settings: SearchSettings | None = None, **controls,
) -> InterfaceSearchResult: ...

class InterfaceCandidate:
    def build(self, *, settings: BuildSettings | None = None,
              **controls) -> Interface: ...
```

Search uses A's top face and B's bottom face. It accepts exactly two resolved
surfaces, not names, Miller tuples or sequences; ordinary Python handles
multiple pairs. It uses the baseline coupled canonical matching and finite
admission policy. Preserve signed principal Hencky strains and the distinctions
between matching, strain partition and later relaxed geometry (DM sections
6–8). The search has no calculator or persistence argument.

### 4.1 `SearchSettings`

| Field | Effective default | Contract |
| --- | --- | --- |
| `max_principal_strain: float` | 0.10 | Positive, inclusive maximum absolute relative principal Hencky strain |
| `max_atoms: int \| None` | 1000 | Positive inclusive estimated-atom bound; `None` removes user atom gate, retaining any implementation safety bound in evidence |
| `max_supercell_index: int` | 12 | Positive bound on each side's enumerated index |
| `max_candidates: int \| None` | 25 | Nonnegative post-ranking retention limit; `None` resolves to 25, **not** unlimited |
| `mismatch_weight: float` | 0.5 | [0,1], geometric score weight |
| `cond_max: float` | 1e6 | Positive inclusive spectral condition limit |
| `surface_symmetry_mode: str` | `"discover"` | `"discover"` or `"identity_only"` |
| `surface_symprec: float` | 1e-5 | Positive Cartesian tolerance, angstrom |
| `surface_angle_tolerance: float` | 1e-8 | Nonnegative dimensionless normal mismatch |
| `surface_metric_tolerance: float` | 1e-5 | Positive dimensionless metric residual |

Defaults are carried from `calm/public/inputs/settings.py` unless noted. The
baseline translates `max_atoms=None` to `10**12` internally; expose that actual
bound rather than claim an unbounded calculation. `max_candidates=0` is valid:
enumerate and report counts, retain no members. A user requiring all admitted
candidates must set an explicit sufficient cap and check `truncated`; no new
unlimited-retention policy is assumed. `settings` exposes the effective cap
and bound, while search evidence records the requested form when it differs.

### 4.2 Search result and candidate attributes

| `InterfaceSearchResult` property | Type / meaning |
| --- | --- |
| `surface_a`, `surface_b` | Ordered `Surface` objects |
| `settings` | Effective `SearchSettings` |
| `candidates` | `CandidateCollection` |
| `n_accepted_correspondences` | `int`, admitted source descriptions including repeats |
| `n_admitted` | `int`, unique admitted canonical candidates before retention |
| `n_retained` | `int`, equals `len(candidates)` |
| `complete` | `bool`, finite enumeration completed |
| `truncated` | `bool`, `n_retained < n_admitted` |
| `scientific_id` | `str`, exact search identity |
| `audit` | Immutable policy, counts, rejection/inconclusive and source-witness evidence |

Only completed bounded enumeration returns a search result in this initial
API. Empty and cap-zero results are valid; a failed/incomplete enumeration
raises `IncompleteSearchError` with available diagnostic counts and bounds,
not an apparently valid truncated search. This chooses the fail-closed option
from DM section 7; no partial matching API is required. Internal audit access
must not require a project. Always report counts in the result representation.

| `InterfaceCandidate` property | Type / meaning |
| --- | --- |
| `surface_a`, `surface_b` | Actual ordered `Surface` inputs |
| `supercell_a`, `supercell_b` | Integer `(2,2)` coupled primitive maps in common abstract coordinates |
| `principal_strains` | Real `(2,)`, signed relative principal Hencky strains in deterministic ascending order |
| `max_principal_strain`, `strain_norm`, `d_cell`, `d_area`, `d_shape` | Finite dimensionless geometric metrics as defined in DM section 6 |
| `n_atoms_estimate` | Exact positive `int`, predicted atom count of canonical recipe |
| `score`, `rank` | Origin geometric score (smaller is better), zero-based origin rank; not physical energy |
| `is_pareto` | `bool`, original full-admitted-search front membership |
| `buildable`, `buildability_reason` | `bool`, `str \| None`, validated recipe eligibility and reason if not buildable |
| `scientific_id`, `occurrence_id` | Intrinsic and origin-specific `str` identities |
| `origin`, `correspondence` | Shared immutable search settings/policy and coupled gauge/source/repeat evidence |

Do not provide a publicly writable candidate constructor taking scalar
metrics or a database ID. Candidates originate from matching or validated
loading. Maps and the actual source slabs must support construction without
parent search access. A non-buildable candidate remains inspectable but
construction raises `UnsupportedOperationError` with its reason. Non-Pareto
membership is never a buildability criterion.

### 4.3 `BuildSettings` and constructed interface

| Field | Effective default | Contract |
| --- | --- | --- |
| `alpha: float` | 0.5 | [0,1]; 0 leaves A unstrained, 1 leaves B unstrained |
| `gap: float` | 1.5 | Nonnegative initial normal separation, angstrom |
| `periodic_gap: float` | value of `gap` | Nonnegative B-top/A-bottom separation across the periodic boundary, angstrom |
| `translation: tuple[float,float]` | (0.0,0.0) | Side B fractional periodic translation, normalized modulo one |

Standalone `Interface` construction is a fully periodic bicrystal with two
contact separations and no external boundary vacuum. Vacuum remains a
surface-generation control for isolated `Surface` objects. The removed
`vacuum` build keyword is not an alias for `periodic_gap`; existing calls must
select the second contact separation explicitly.

Use one effective alpha representation; `alpha=0` and `alpha=1` cover the
single-side partitions. The baseline `strain_partition="a"/"b"` controls
which side receives strain; target endpoints express those same physical
choices. Do not expose a second conflicting public control. Confirm endpoint
scientific equivalence against baseline before retiring the old setting; any
legacy adapter must map it explicitly, not ignore conflicts. This is an API
simplification, not a change to the geodesic construction.

The same `Interface` type represents built, strain-refined, registry-refined
and relaxed states. Its core properties are:

| Property | Type / meaning |
| --- | --- |
| `candidate`, `surface_a`, `surface_b` | Source candidate and its ordered surfaces |
| `settings` | Effective `BuildSettings` for the realized construction/refinement coordinates |
| `alpha`, `gap`, `periodic_gap`, `translation` | Read-only access to those coordinates, **not** remeasured relaxed values |
| `n_atoms`, `formula`, `area` | Realized `int`, `str`, and in-plane area in angstrom squared |
| `cell` | Real `(3,3)` mathematical column cell; `to_ase().cell` is row-oriented |
| `side_a_indices`, `side_b_indices` | Independent/protected 1-D integer arrays, exhaustive disjoint atom partition |
| `strain_state` | Immutable coupled basis and per-side deformation/strain evidence; preserve construction and subsequent cell relaxation separately |
| `stage` | `"built"`, `"strain_refined"`, `"registry_refined"`, or `"relaxed"`; not proof of convergence |
| `history` | Compact immutable relevant operation evidence and input state references |
| `scientific_id` | Exact scientific-state identity |

`Interface.to_ase() -> Atoms` exposes the actual snapshot. `build()` consumes
exactly its receiver: no search lookup, implicit Pareto filter, new candidate,
restandardized source slab or mutation. Validate atom count, ordered side
membership, finite geometry, common cell and deformation per DM-T04/07.
No generic `Interface.from_ase()` that purports to recover lost correspondence
from arbitrary edited atoms is required. Export via ASE; no project required.

## 5. Collections, inspection and reporting

`SurfaceCollection` and `CandidateCollection` implement finite read-only
sequence semantics: `len`, iteration, integer indexing (including negative
indices), slicing (same collection type) and normal empty behavior. Index
out of bounds raises `IndexError`; no positional selection by implicit rank.
`CandidateCollection(candidates: Iterable[InterfaceCandidate])` consumes a
finite iterable once, validates entries and preserves order and multiplicity.
Surface collections are returned by surface generation. Slices/filters keep
origin/effective context; no copying of underlying source structures.

```python
class CandidateCollection:
    def __init__(self, candidates: Iterable[InterfaceCandidate]) -> None: ...
    def where(self, **filters) -> CandidateCollection: ...
    def pareto(self, *, scope: Literal['search', 'collection']) -> CandidateCollection: ...
    def top(self, n: int = 1, *, by: str = 'score') -> CandidateCollection: ...
    def to_rows(self) -> list[dict[str, object]]: ...
    def write_table(self, path: str | Path, *, overwrite: bool = False) -> None: ...
    def plot_pareto(self, *, scope: Literal['search', 'collection'],
                    x: str = 'n_atoms_estimate', y: str = 'strain_norm',
                    ax: Axes | None = None) -> tuple[Figure, Axes]: ...
```

- `where` accepts candidate scalar metrics from section 4.2, `buildable`,
  `is_pareto`, identities, and `miller_a`, `miller_b`, `termination_top_a`,
  `termination_bottom_b` as exact source-derived selectors. All predicates
  combine by AND. Numeric scalar values mean exact equality; a numeric
  `(lower, upper)` tuple is an inclusive range, with `None` for an open bound.
  Miller triples are exact orientation selectors, not ranges. Invalid fields,
  types, NaN/inf or inverted bounds raise `TypeError`/`ValueError`. Empty matches
  remain empty. Original order preserved. Use `pareto(scope=...)` to select a
  recomputed front; `is_pareto` always means original search membership.
- `pareto` requires explicit scope. Search scope requires a single origin
  and authoritative full-admitted-population evidence; returns the available
  members of that front, preserving order. Collection scope computes the
  existing atom-count / rounded `d_cell` front over exactly current members,
  including ties. It retains immutable selection evidence (scope, population
  identity/count, policy version, selected occurrences) without overwriting
  original flags. Filtering/slicing a selected front preserves its evaluation
  scope; a new collection-scope evaluation intentionally recomputes it. Empty
  inputs return empty selections without inventing evidence. Mixed-origin
  search scope or absent authoritative evidence raises `ValueError`. A mixed
  subset may have a meaningful collection front but is not the full W04 study.
- `top` takes exact nonnegative `n`; `0` yields an empty result. Ascending
  finite numeric metric (`score`, `n_atoms_estimate`, `max_principal_strain`,
  `strain_norm`, `d_cell`, `d_area`, `d_shape`, `rank`), stable input-order ties.
  `score` and `rank` require one origin; reject mixed-origin ranking by them
  rather than compare unrelated normalized scores. No implicit Pareto filter.
- `to_rows` returns detached scalar/tuple projections including identities,
  source orientations/terminations, metrics and origin membership; include
  last selection scope/population if applicable. Rows are not build recipes.
  `write_table` writes CSV (explicit `.csv` path, UTF-8, stable field order,
  header even if empty), rejects existing destination by default. No implicit
  export, parent-directory creation or persistence. Unknown format is an error.
  Detailed arrays remain available on objects, not in scalar table fields.
- `plot_pareto` is optional matplotlib functionality; returns figure and axes,
  does not call `show()` or write a file. Determine the front using the explicit
  scope, not plot coordinates; axes are presentation only. Label axes and
  population; group ordered pairs by their actual source identities. A missing
  optional plotting dependency raises `ImportError` with installation guidance.
  Plot semantics cannot silently change the admission or selection policy.

Meaningful `repr`/`str` for every major object show concise domain information:
formula, orientation and termination; matching bounds/counts/completeness;
strain and size tradeoffs; interface stage, area and atom count; calculation
status and units. `repr` is bounded for large collections and never evaluates a
calculator or queries storage. HTML rendering is optional, not a second API.
`help()` and public type annotations must work without provider initialization.

## 6. Calculator boundary and execution outcomes (W05–W06)

All calculator-backed functions accept exactly one of `potential: Potential`
or `calculator: ASECalculator`. Both default to `None` but neither/both is an
error. `ASECalculator` means a live ASE-compatible calculator supporting the
required properties/protocol; arbitrary objects are not accepted merely
because they have a familiar method name. Geometry functions never use one.

```python
class Potential:
    def __init__(self, family: str, model: str | None = None, *,
                 device: str = 'cpu', options: Mapping[str, object] | None = None,
                 quiet: bool = False) -> None: ...
    def calculator(self) -> ASECalculator: ...
    @classmethod
    def available(cls) -> tuple[str, ...]: ...
```

Construction validates and snapshots serializable specification controls but
is lazy with respect to provider loading/model weights. Retain `Potential.grace(model: str="GRACE-1L-OMAT", *, device: str="cpu",
quiet: bool=False, **provider_options)` and `Potential.mace(model: str=
"medium-mpa-0", *, device: str="cpu", quiet: bool=False, **provider_options)`
as thin constructors for validated provider-specific options with existing
defaults; no alternate execution path. The target
`Potential` is not a wrapper for a caller-owned live calculator: use the direct
`calculator=` argument. No live object in serialized domain state. Provider
availability or successful construction is not a claim of material accuracy.

- An explicit calculation may construct or reuse a provider runtime under a
  documented sequential lifetime; do not expose its mutable cache as domain
  state. `Potential.calculator()` obtains an independent runtime for explicit
  use. Reuse one runtime for the samples of a single sequential operation
  when safe; do not clone a heavy model per candidate or promise thread safety.
- A supplied live ASE calculator is borrowed exclusively for the synchronous
  operation; its caches and provider-managed files may change. Attach it only
  to local working atoms. Do not mutate caller structures, change calculator
  parameters, close caller resources, serialize the live instance or silently
  substitute another backend. No concurrent sharing guarantee. Operations
  needing forces/stress must verify those capabilities, not assume them from
  successful energy evaluation.
- Obtain immutable identity/evidence from the exact provider specification,
  recognized ASE EMT/LennardJones/MorsePotential parameters, or a supported
  explicit `calm_spec`. Record options, applicable version/model weights and
  identity limitations. Do not treat a class-name hash or arbitrary label as
  reproducible identity. Direct unknown-identity calculators may perform raw
  single-point energy if capable, but cannot establish calculator-consistent
  optimization/reference/refinement eligibility or full reproducibility.
  Require identity evidence for those other calculator-backed operations.
  Missing optional providers raise actionable `ImportError` (do not install or
  download as error recovery). Explicit providers may need external resources;
  document these prerequisites and effects.

### 6.1 Result status and exceptions

Use ordinary `TypeError` for wrong input type/conflicting argument form and
`ValueError` for invalid scientific value. `AmbiguousSelectionError` derives
from `LookupError` (and distinguishes multiple matches from zero). Invalid
state transition/buildability/capability raises `UnsupportedOperationError`
(`ValueError`). Incompatible references raise `IncompatibleReferenceError`
(`ValueError`). Execution failures use `CalculationError` (`RuntimeError`)
with operation, reason and available validated diagnostics; incomplete search
uses `IncompleteSearchError` (`RuntimeError`). Persistence failures are a
separate `ProjectPersistenceError`. Preserve underlying cause when wrapping;
never swallow programming defects, `KeyboardInterrupt` or `SystemExit`.

Optimize/relax/scan/registry return typed results with `status` (string literal
`"completed"`, `"nonconverged"`, `"partial"`, `"failed"` as applicable),
`settings`, `message` (optional human-readable diagnostic), `calculator_evidence`
and input/output evidence. `converged` is a separate boolean for optimization
and relaxation only. A successful finite search of samples is not convergence
or global optimality. Nonconverged optimizer termination returns a valid
terminal snapshot if available. If an expected execution failure occurs after
starting, return validated partial/failed evidence if scientifically meaningful;
otherwise raise `CalculationError`. Return partial scan best only from valid
samples and mark the result partial. A user must deliberately elect to use that
state rather than presume success. No best/terminal state when none is valid
(`None`). No NaN sentinel for missing authoritative energy or geometry.

Raw `EnergyResult`, valid `ReferenceEnergySet` and `InterfacialEnergyResult`
represent completed valid calculations/declarations only; failed evaluation
or invalid reference evidence raises the corresponding error, with available
side/step diagnostics. No successful-looking raw energy object with a missing
energy; no reference set with a failed required reference. A managed run may
record failures separately. This is the fail-closed choice for single-point and
reference operations. User examples must check `converged` or `status` and
optional output before continuing. Unexpected errors must not be converted
into scientific nonconvergence.

## 7. Optimization and refinement

```python
def optimize_bulk(
    material: Material | Atoms, *, potential: Potential | None = None,
    calculator: ASECalculator | None = None,
    settings: BulkOptimizationSettings | None = None, **controls,
) -> BulkOptimizationResult: ...

def scan_strain_partition(
    interface: Interface, *, potential: Potential | None = None,
    calculator: ASECalculator | None = None,
    convention: EnergyConvention | None = None,
    settings: StrainPartitionSettings | None = None, **controls,
) -> StrainPartitionScan: ...

def search_registry(
    interface: Interface, *, potential: Potential | None = None,
    calculator: ASECalculator | None = None,
    settings: RegistrySettings | None = None, **controls,
) -> RegistrySearchResult: ...

def relax_interface(
    interface: Interface, *, potential: Potential | None = None,
    calculator: ASECalculator | None = None,
    settings: RelaxSettings | None = None, **controls,
) -> RelaxationResult: ...
```

| Settings | Fields and effective defaults |
| --- | --- |
| `BulkOptimizationSettings` | `fmax: float=0.03`, `steps: int=500`, `relax_cell: bool=True`, `optimizer: str="BFGS"` (`BFGS`, `LBFGS`, `FIRE`) |
| `StrainPartitionSettings` | `target_metric: str` required (`potential_energy_density_eV_per_A2` or `gamma_eV_per_A2`); `alphas: tuple[float,...] \| None=None` resolves to (0,0.25,0.5,0.75,1) |
| `RegistrySettings` | `steps: int=500`, `translation_step: float \| None=None` resolves to 0.08 fractional proposal scale, `seed: int \| None=None` |
| `RelaxSettings` | `fmax: float=0.05`, `steps: int=500`, `relax_cell: bool=False` |

Force tolerances are positive eV/angstrom; maximum optimizer steps and registry
steps are exact positive integers, as required by the baseline controls. Seed
is an exact nonnegative integer when supplied.
Alpha samples finite nonempty in [0,1], sorted and deduplicated as baseline.
No implicit choice of gamma versus raw energy density. Use exact canonical
protocols, no arbitrary optimizer/filter injection in the initial release.
Bulk cell optimization and interface cell optimization have different allowed
degrees of freedom; do not reuse `RelaxSettings.relax_cell` to imply identical
physical deformation. Expose actual stopping criterion and optimizer-space
residual for a cell filter, in addition to atomic force where available.

### 7.1 Allowed state transitions and evidence

| Operation | Accepted input and required evidence | Output |
| --- | --- | --- |
| Bulk optimization | Valid periodic bulk; identified compatible calculator and required force/stress capability | `BulkOptimizationResult.material: Material \| None`, `input_material`, `converged`, effective controls, terminal residual/step count/stopping reason |
| Alpha scan | Built or unrelaxed strain/registry-refined interface; full source recipe, supported optimized bulk evidence when required, same scientific calculator | `StrainPartitionScan.points` (ordered tuple of typed samples), `best_interface: Interface \| None`, `best_point`, input, status, settings and objective |
| Registry search | Built or unrelaxed refined interface; same coherent cell, composition, alpha, gap and vacuum; eligible calculator/bulk history | `RegistrySearchResult.trace` (ordered typed proposal records), `best_interface: Interface \| None`, `best_point`, input, requested/effective seed and protocol |
| Relaxation | Built or refined interface, or a valid prior relaxed/terminal interface for an explicitly new relaxation under supported controls; no silent rebuild | `RelaxationResult.interface: Interface \| None`, `input_interface`, `converged`, protocol, `n_steps`, `max_force_eV_per_A` if available, optimizer-space residual and stopping reason |

Reject reconstruction-based alpha/registry search on a relaxed state (would
lose relaxation). Reject missing or inconsistent calculator history when the
baseline protocol requires optimized bulks; raw geometry alone is valid for
calculator-free search and single-point energy. A new relaxation on an already
relaxed geometry does not assert that previous convergence applies; validate
cell/reference eligibility against the actual cumulative state. No arbitrary
new variable-cell mode is authorized. Fixed-cell interface relaxation preserves
the cell; the supported variable-cell protocol permits only the in-plane
`xx`, `yy`, `xy` components while preserving the boundary vector. Preserve side
mapping and actual cell deformation separately from construction history.

A scan samples new interface states at exactly the resolved alphas, preserving
source faces, gap, vacuum and initial registry. Samples expose `alpha`,
`interface`, `status`, `total_energy_eV`, `area_A2`, `objective_value` and
reference evidence when computed. For the raw density metric, divide total
potential energy by the actual sample area; this is not interfacial excess
energy. For `gamma_eV_per_A2`, require an explicit compatible
`EnergyConvention(formula="interface_excess_strained_bulk", ...)` and the
corresponding reference calculation evidence per sample. Do not infer
multiplicity. For raw density, reject a supplied convention rather than
silently ignore it. This explicit gamma normalization is a target API choice;
qualify the legacy implicit gamma path before adopting numerical expectations.
Choose lowest finite objective; ties use smallest alpha then original sample
order. If baseline additionally reports compatible gamma diagnostics, preserve
them with known convention or label them unavailable, not silently normalized.

Registry sampling preserves fixed gap, vacuum, alpha, common cell and exact
composition. The initial public protocol is translation-only PCG64 with
baseline temperature 0.03 eV/angstrom squared; gap-search extensions are not
part of the initial public contract. Retain the periodic fractional torus,
objective, proposal/acceptance trace, best sampled state and effective seed.
Keep the existing seed derivation policy (requested seed plus stable target/
run scientific identity, or derived when omitted); replace any dependence on
storage identity with canonical scientific operation identity. Phase 5 must
specify its payload and Phase 6 must qualify seeded equivalence. A requested
seed is not necessarily the actual PCG64 seed. No promise of bitwise equivalence
across provider/runtime versions. Sampling result status and finite best state
are distinct. Both scan and registry expose `to_rows()` and `write_table(path,
*, overwrite=False)` with the same export rules as collections; optional
`plot(*, ax=None)` returns matplotlib figure/axes for their actual objective.

### 7.2 Explicit continuation of W05

```python
strain_scan = calm.scan_strain_partition(
    interface, potential=potential, alphas=(0.0, 0.5, 1.0),
    target_metric='potential_energy_density_eV_per_A2',
)
if strain_scan.status != 'completed' or strain_scan.best_interface is None:
    raise RuntimeError('Inspect strain scan before continuing.')
registry = calm.search_registry(
    strain_scan.best_interface, potential=potential, steps=16,
    translation_step=0.08, seed=20260801,
)
if registry.status != 'completed' or registry.best_interface is None:
    raise RuntimeError('Inspect registry search before continuing.')
refined = registry.best_interface
```

These guards refine W05's provisional examples. Returning a valid partial
sample does not make it acceptable for automatic continuation. Successful
W05 bulk and W06 interface optimization must also have a non-`None` terminal
snapshot; the invariant `converged=True` guarantees that snapshot exists.

## 8. Raw energies and reference conventions (W06)

```python
def evaluate_energy(
    interface: Interface, *, potential: Potential | None = None,
    calculator: ASECalculator | None = None,
    settings: EnergySettings | None = None, **controls,
) -> EnergyResult: ...

def evaluate_reference_energies(
    target: Interface | RelaxationResult, *, convention: EnergyConvention,
    potential: Potential | None = None, calculator: ASECalculator | None = None,
    surface_relaxation: RelaxSettings | None = None,
    settings: EnergySettings | None = None, **controls,
) -> ReferenceEnergySet: ...

def manual_reference_energies(
    energy: EnergyResult, *, convention: EnergyConvention,
    settings: ReferenceEnergySettings,
) -> ReferenceEnergySet: ...

def derive_interfacial_energy(
    energy: EnergyResult, references: ReferenceEnergySet, *,
    convention: EnergyConvention,
) -> InterfacialEnergyResult: ...
```

`EnergySettings(mode: str='single_point')` supports exactly `single_point`.
`evaluate_energy` evaluates one exact interface snapshot, not all saved models;
its `EnergyResult` exposes `interface`, `total_energy_eV: float`, `settings`,
`calculator_evidence` and completed evaluation evidence. It makes no assertion
about convergence. Keep the raw energy tied to that exact geometry and
calculator. No side calculation or reference inference from composition alone.

`EnergyConvention(formula: str, n_interfaces: int,
area_source: str='authoritative_interface_area')` requires a supported formula
and exact positive multiplicity, no inferred default. The area-source choices
are `authoritative_interface_area` (actual realized area) or
`prototype_interface_area` (the baseline prototype-area definition, not an
arbitrary source slab area). Expose `.quantity` and `.reference_capability()`
with supported reference kinds and applicability limitations as in the baseline.

| Formula | Target and reference preconditions | Numerator (eV) |
| --- | --- | --- |
| `interface_excess_strained_bulk` | Compatible actual in-plane deformation; scaled-position strained-bulk references, exact positive formula-unit counts; enforce baseline eligibility | `E_int - n_a*mu_a - n_b*mu_b` |
| `work_of_separation_unrelaxed_surfaces` | Supported cleavage of actual fixed-cell target into unrelaxed isolated sides, appropriate reference cell and composition | `E_a_iso + E_b_iso - E_int` |
| `work_of_adhesion_relaxed_surfaces` | Converged fixed-cell interface `RelaxationResult` and independently converged fixed-cell cleaved sides; same calculator identity and compatible geometry | `E_a_rel + E_b_rel - E_int` |

Use the actual reference geometry and baseline compatibility restrictions,
including exclusions for unsupported variable-cell relaxed surface workflows.
`surface_relaxation` is required exactly for calculated relaxed-surface
adhesion and must be `relax_cell=False`; reject it for other formulas. Require
actual relaxation evidence, not a stage string or raw energy. For a relaxation
result, references bind to its terminal interface, not the input structure.
For other formulas a valid interface may be used directly subject to the
existing scientific restrictions. Return only a complete reference set with
ordered side structures/energies, target identity, convention, applicable
convergence/geometry evidence, calculator identity and origin.

Manual `ReferenceEnergySettings` retains the baseline explicit fields:
`bulk_a_eV_per_formula_unit`, `bulk_b_eV_per_formula_unit`,
`n_formula_units_a`, `n_formula_units_b`, `surface_a_total_energy_eV`,
`surface_b_total_energy_eV` (each `None` unless required for the chosen formula),
and `metadata` (immutable snapshot of explicit provenance). Require the exact
needed family of finite values, exact counts, source reference identification,
calculator provenance, units and declared reference state/geometry assumptions.
Bind manual references to the actual evaluated target and compatible convention;
reject incompatible provided evidence. Report manual origin and any independent
verification limitation; a user's declaration is not an independently computed
reference. Do not claim unknown calculator identity is known. Where required
scientific compatibility cannot be established or responsibly declared for a
supported manual reference, fail closed. Phase 5 must define the minimal typed
manual-evidence adapter; do not treat arbitrary metadata as verification.

`derive_interfacial_energy` is calculator-free arithmetic plus validation.
Require matching exact target, convention, ordered composition, reference
geometry and calculator identity/evidence as appropriate. It must reject
missing/incompatible required evidence; never recompute or substitute references.
Return `InterfacialEnergyResult` with `energy`, `references`, `convention`,
`quantity`, `numerator_eV`, `normalization_area_A2`, `n_interfaces`,
`denominator_A2`, `value_eV_per_A2`, `value_J_per_m2`. The denominator is
`n_interfaces * normalization_area_A2`; multiply eV/angstrom squared by
16.02176634 to get J/m^2, preserving baseline signs. No hidden factor of two.
Scientific qualification of multiplicity and reference cleavage for the
periodic Cu/Ni bicrystal remains model- and termination-specific; this
implementation requires the caller to explicitly declare multiplicity and does
not infer that the two junctions are equivalent. The Cu/Ni EMT example
qualifies only the corrected standalone strained-bulk construction pathway,
not physical accuracy for arbitrary real interfaces.

## 9. Optional project API (W07)

The core scientific API has no `Project` argument. All structure-bearing
objects, candidates, searches, and supported operation results in sections 3–8
can be saved as scientific snapshots with transitive required inputs/evidence.
The user-facing boundary is:

```python
def open_project(path: str | Path) -> Project: ...

class Project:
    def save(self, obj: ScientificObject, *, name: str) -> None: ...
    def load(self, name: str) -> ScientificObject: ...
    def names(self) -> tuple[str, ...]: ...
    def lineage(self, obj: ScientificObject | str) -> LineageSummary: ...
    def close(self) -> None: ...
    def __enter__(self) -> Project: ...
    def __exit__(self, exc_type, exc, traceback) -> None: ...
```

`ScientificObject` is specification shorthand for a closed union of supported
snapshot and result types, not a required superclass, arbitrary Python object
or pickle payload. Define the explicit union in implementation. `load` returns
the original scientific type, not a record proxy. The union is narrowed by
ordinary Python type checks; no user is required to know a storage table name.
The project is a directory, created/opened explicitly. Names are exact,
nonempty, case-sensitive labels with no surrounding whitespace; one namespace,
no prefix matching. `save` binds a name transactionally, including necessary
transitive dependencies. Re-saving identical scientific and calculation
evidence under the same name may be a no-op; differing evidence under an
existing name is an error. No implicit overwrite, auto-renaming or rerunning.
`load` raises `KeyError` for absent exact name; incompatible/corrupt payloads
raise `ProjectPersistenceError`. `names` returns sorted names. `lineage` returns
a readable immutable summary of actual parent states, operations and evidence,
not a new scientific object or inferred dependency from a label. Saving an
object must not alter its scientific ID or its in-memory state. `close` is
idempotent; further storage calls fail clearly; already loaded scientific
objects remain usable. The context manager closes on exit, without suppressing
exceptions.

Managed operations may automatically record exact inputs, outputs and failure
evidence, but their execution must call the same scientific functions/methods.
No generic execution DSL or mandatory per-operation project wrappers. The
precise schema, transaction boundaries, migration policy, storage lifetimes,
name conflict implementation and automatic recording mechanism belong to Phase
5's project organization design. Opening an incompatible old project must fail
without destructive migration. Do not promise old-project compatibility yet.

## 10. Campaigns and datasets (W04, W08)

Keep these advanced capabilities, but ordinary loops remain the preferred
starting point for a multi-pair geometric study. The project owns organization
and recording; it does not implement scientific algorithms.

```python
class Project:
    def create_campaign(self, *, name: str, cases: Iterable[CampaignCase],
                        settings: CampaignSettings) -> Campaign: ...
    def create_dataset(self, name: str, results: Iterable[ScientificObject], *,
                       settings: DatasetSettings) -> Dataset: ...

class Campaign:
    def run(self) -> CampaignReport: ...

class Dataset:
    def validate(self) -> ValidationReport: ...
    def validate_ml(self) -> ValidationReport: ...
    def export(self, path: str | Path, *, include_structures: bool = False,
               structure_format: str = 'extxyz') -> None: ...
```

`CampaignCase(name: str, surface_a: Surface | str, surface_b: Surface | str, ...)`
accepts actual resolved surfaces or exact saved names, never unresolved search
selectors. `CampaignSettings(stages: tuple[str,...], search_settings:
SearchSettings=SearchSettings(), ...)` requires explicitly declared stages;
W08 `stages=('search',)` cannot launch calculator or dataset work. Preserve
existing supported ordered stages (`search`, `build`, `refine`, `relax`,
`energy`, `dataset`) and validate dependencies before execution. Later-stage
controls use sections 4, 6–8; a managed build selector must be declared (e.g.
explicit Pareto/top-N policy or explicit selected candidates), never a hidden
reranking of a selection. Case-specific overrides must be explicit, and the
resolved per-case settings recorded. `CampaignReport` contains ordered case
outcomes, actual scientific results, effective settings, diagnostics and
completed/failed/skipped membership; no implicit retry changing science.
Execution is synchronous. The exact advanced case override fields, stage
selection contracts, `on_error` policies (`raise`, `record`, `skip`) and resume
rules are reserved for the project-management specification. Do not implement
this shorthand ellipsis as a generic permissive public constructor.

`DatasetSettings`, `DatasetFeature`, `DatasetTarget` and `DatasetSplitSettings`
retain the baseline schema/feature/target/group/split vocabulary and W08 call
shape. Dataset membership is supplied explicitly as a finite population of
compatible completed or explicitly allowed failed results, not all objects of
a given stage in storage. Preserve `schema_version`, `duplicate_policy`,
`failure_policy`, `require_complete_provenance`, ordered `features` and
`targets`, `group_by`, and `split`. Feature/target declarations retain name,
source, dtype, required, units and description; declared units are not arbitrary
conversion instructions. Preserve baseline group-preserving split policy v2
and exact fractions/seed constraints. Reject missing/incompatible required
values, quantity/convention mixing, insufficient grouping and unsupported
failure policies. `validate()` and `validate_ml()` return an inspectable report
with `raise_for_errors() -> None`; export requires appropriate successful
validation and must not silently overwrite an existing dataset artifact.
Dataset creation/validation does not modify the scientific inputs. The Phase 5
project-management specification must finalize projections from the new typed
scientific evidence to the baseline dotted source vocabulary (including
`thermodynamic.normalization_area_A2`, `thermodynamic.value_J_per_m2` and
`lineage.prototype` from W08), exact membership/duplicate semantics, output
layout and comparison/report signatures. No generic dataset framework or
expansion of baseline scientific scope is implied.

This section freezes W08's entry points and behavior, not every advanced
persistence-dependent field. Those remaining contracts are explicit design
gates before implementation of the corresponding managed features.

## 11. Acceptance scenarios and design corrections

The following are target checks, not evidence of current implementation.
Phase 6 assigns exact fixtures, resource limits, independently justified
expectations and test files. Do not delete existing scientific regressions
merely because an old API contract changes.

| ID | Testable behavior | Traceability |
| --- | --- | --- |
| API-T01 | Public-only imports and W01 succeed with core install, no project/provider initialization or hidden artifacts; export through ASE. | D01,D05,D06,D10; DM-T01,12 |
| API-T02 | Keyword/settings equivalence; reject even equal mixed controls, unknown controls, nonfinite numbers, boolean counts; inspect effective defaults and resolved `None` caps. | D04,D07,D09; W03 |
| API-T03 | Raw ASE vs Material input parity; exact size mode, termination zero/ambiguity, frame conversion on nonorthogonal cell, detached input/export data. | D02,D06,D09; DM-T02,03 |
| API-T04 | Validate full search counts, cap-zero, empty and failed enumeration; preserve scientific IDs and distinct origin contexts. | D03,D07,D12; DM-T04–06 |
| API-T05 | Preserve sequence order/multiplicity, search and collection Pareto scope/ties, reject mixed-origin scores and invalid filters; exact nine-pair aggregate population. | D03,D08,D12; DM-T05,06 |
| API-T06 | Detached chosen non-Pareto candidate builds after search is discarded; verify exact recipe, alpha endpoints, translation, composition, atom membership and cell. | D01–D04,D12; DM-T04,07 |
| API-T07 | Lazy Potential, equivalent supported live ASE parameters, unknown identity limits, no shared live runtime on snapshots, missing provider diagnostics. | D06,D07,D10; DM-T08,12 |
| API-T08 | Alpha samples preserve construction coordinates; explicit objective and gamma convention; seeded registry preserves fixed geometry, repeatable effective seed/trace; partial result cannot masquerade as complete. | D07,D09,D12; DM-T07–09 |
| API-T09 | Optimization and relaxation report actual stopping criterion, valid terminal data, correct fixed/variable-cell invariants; reject relaxed-state reconstruction and nonconverged reference eligibility. | D07,D09,D12; DM-T09 |
| API-T10 | Raw energy/derived reference independence, three formula signs, exact unit conversion, actual area and multiplicity; reject incompatible/missing references and unsupported transitions. | D07,D09,D12; DM-T10 |
| API-T11 | Save/reopen in fresh process, same scientific types/IDs and evidence; exact names/conflicts; close then continue build; no reexecution, hidden writes or destructive old-schema migration. | D02,D11,D12; DM-T11 |
| API-T12 | W04 ordinary loop and W08 declared campaign scientific parity; exact membership and failures; datasets enforce quantity/group constraints and no hidden execution. | D03,D04,D11; DM-T13 |
| API-T13 | Public signatures, type hints and concise bounded representations; CSV/optional plotting independent of storage; examples tested through published imports. | D05,D08,D13–D15; DM-T14 |

The following deliberate refinements to Phase 2/3 sketches must be reviewed:

1. Exactly one surface size mode required (no implicit four-layer fallback).
2. A single alpha control replaces the competing public strain-partition flag;
   endpoints must be qualified against the baseline before implementation.
3. `max_candidates=None` retains the baseline effective cap of 25; do not
   silently redefine it as unlimited. Cap, enumeration failure, and a complete
   empty search are distinct.
4. `pareto` scope is explicit; `top(by='score')` cannot compare mixed origins.
5. W05 must guard partial or failed refinement results (section 7.2). Gamma
   scans require an explicit energy convention; raw density scans do not.
6. A live calculator is a direct argument, not the public `Potential` object's
   scientific state. Unknown identity is not reference-compatible evidence.
7. The public registry protocol remains translation-only; expose actual seed.
   Supported provider resources and fixed calculation protocols are unchanged
   unless a separately reviewed scientific change is made.

## 12. Source reconciliation and remaining gates

The following paths refer to the uploaded v1.0.0 snapshot, inspected to choose
scientific controls and identify reuse boundaries. They are not target module
paths. Do not derive a new scientific default merely from a legacy declaration;
trace through effective execution and validate in Phase 6.

| Contract | Baseline source |
| --- | --- |
| Defaults and settings resolution | `calm/public/inputs/settings.py`, `calm/public/project.py` |
| Slab size/defaults and termination | `calm/project/application/slabs.py`, `calm/slab/oriented/terminations.py`, `calm/public/workflows/surfaces.py` |
| Tutorial input resources | `calm/structure/tutorials.py` |
| Matching/score/Pareto | `calm/interface/matching/_orchestrator.py`, `calm/interface/matching/_utils.py`, `calm/analysis/pareto.py`, `calm/public/collections/candidates.py` |
| Geometry and alpha | `calm/interface/building/_kernel.py`, `calm/interface/refinement/contract.py`, `calm/project/application/followups/strain_scan.py`, `calm/project/application/followups/interface_energy.py` |
| Registry and seed | `calm/project/application/followups/registry_search.py`, `calm/interface/refinement/contract.py` |
| Calculator identity | `calm/public/inputs/potentials.py`, `calm/calculators/identity.py`, `calm/calculators/spec.py` |
| Relaxation and references | `calm/project/domain/contracts/relaxation.py`, `calm/interface/energy/contract.py`, `calm/interface/energy/reference.py`, `docs/understand/energetics.md` |
| Managed studies | `calm/public/inputs/campaigns.py`, `calm/public/inputs/settings.py`, `docs/use/datasets-campaigns.md` |

**Scientific qualification issues.** The v1.0.0 strain-scan path in
`calm/project/application/followups/interface_energy.py` builds with
`vacuum_padding=None` rather than an explicit selected interface vacuum. The build kernel explicitly substitutes `z_padding` when `vacuum_padding` is
`None`, so this source path uses the gap rather than an independently chosen
vacuum. The gamma path also passes `vacuum_padding=float(z_padding)`. Qualify
both on a nondefault-vacuum case and trace their actual call paths before
setting numerical regression expectations.
The baseline gamma scan uses an implicit strained-bulk reference path; qualify
its multiplicity/area separately. The registry seed is derived from target/run
identity; the new storage-independent seed base needs an explicit canonical
specification and parity test. Cu/Ni multiplicity (Phase 2) remains unresolved.
These are review gates, not silent corrections or evidence that a numerical
bug has been experimentally established.

**Phase 5:** choose modules and dependency direction; locate single-source
validators; finalize typed supporting evidence/identity policy, calculator
lifecycle adapter and project management contracts (including exact advanced
campaign/dataset fields). Make the supported signatures discoverable without
importing providers, avoid duplicate facades, and keep persistence downstream
of scientific state. The complete API and project architecture must be approved
before the corresponding implementation milestones. **Phase 6:** construct
scientific regression fixtures and independent numerical checks, resolve the
above scientific issues, specify migration/compatibility and release policy with
the maintainer, and create bounded implementation milestones and usability
qualification. Do not set numerical expectations simply to match old outputs.

No production code, schema, default scientific method or compatibility policy
has changed by introducing this specification.
