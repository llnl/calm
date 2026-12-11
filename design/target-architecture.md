# CALM target package architecture

**Status:** Proposed target design, Phase 5; not implemented
**Baseline:** CALM v1.0.0 (`v1.0.0` tag)
**Predecessors:** [Design requirements](design-principles.md),
[User workflows](user-workflows.md), [Domain model](domain-model.md),
[Public API](public-api.md)
**Companion:** [Project management](project-management.md)

This specification establishes the target module ownership, dependency direction,
scientific identity and execution boundaries. It is not a file-move checklist.
The public API and domain invariants remain normative. Where a proposed design
refines earlier sketches, the change is stated explicitly. No scientific code,
public release contract, project database or compatibility policy changes in
Phase 5. Phase 6 will define the migration sequence and regression expectations.

## 1. Architectural decisions

| ID | Decision | Consequence |
| --- | --- | --- |
| ARCH01 | Organize around scientific responsibilities, not storage or API layers. | A single domain representation for each scientific concept. |
| ARCH02 | Reuse existing numerical kernels and mathematical helpers. | Extract orchestration and validate adapters before relocating algorithms. |
| ARCH03 | Top-level `calm` is the ordinary import boundary, not an execution layer. | No parallel implementation in `api.py`, `public/`, or `Project`. |
| ARCH04 | Scientific validation and settings resolution belong to the owning scientific operation. | Persistence validates encoding and dependencies, not an alternate scientific model. |
| ARCH05 | Scientific identity, occurrence evidence and storage identity are separate. | Preserve coupled matching equivalence without conflating differing geometry or evidence. |
| ARCH06 | Calculator execution is a narrow, synchronous resource boundary. | No provider initialization for geometry, no live runtime in a saved snapshot. |
| ARCH07 | Persistence and managed execution depend on the public scientific implementation. | No reverse dependency, implicit record creation or callback into a project. |
| ARCH08 | Core installation supports W01. | Provider, plotting, dataframe and project-store dependencies remain optional where possible. |
| ARCH09 | Make architecture enforceable without freezing incidental implementation details. | Test dependency direction, public contracts, scientific results and user workflows, not an exhaustive file inventory. |

## 2. Target organization

Use the existing scientific module families as the starting point. The tree
specifies responsibility boundaries, not a mandatory file for every class.
Small cohesive modules may remain files; split only when readability or
independent testing warrants it. Do not introduce a generic framework for
scientific objects, operations, repositories, or plugins.

```text
calm/
    __init__.py              # discoverable public imports; no computation
    api.py                   # single lazy export map, if still useful
    exceptions.py            # common public error types
    types.py                 # stable supporting public type imports
    _version.py
    _structures.py           # detached ASE/array snapshots and validation
    _settings.py             # shared omitted-keyword/typed-settings resolution
    _identity.py             # scientific state/occurrence identity payloads
    bulk/                    # Material, bulk optimization, fingerprinting
    slab/                    # Surface, SurfaceCollection, surface generation
        oriented/            # existing orientation/termination algorithms
    interface/
        model.py             # InterfaceCandidate, Interface, coupled recipe
        config.py            # operation-owned validated settings
        results.py           # InterfaceSearchResult and refinement evidence
        collections.py       # CandidateCollection and selection context
        matching/            # bounded enumeration/canonicalization
        building/            # geometric construction and exact mappings
        refinement/          # strain scans, registry, interface relaxation
        energy/              # energy/reference/derived-quantity operations
    calculators/             # Potential, provider adapters, runtime, evidence
    math2d/                  # small exact-integer and numerical helpers
    keys/                    # canonical encoding and matching identity primitives
    symmetry/                # crystallographic symmetry helpers
    structure/               # reusable structure algorithms and tutorial inputs
    analysis/                # Pareto and population analysis
    serialization/           # strict scientific data codecs (no DB dependency)
    viz/                     # optional figures/table presentation helpers
    project/
        project.py           # Project/open_project, explicit persistence API
        store.py             # SQLite transaction and schema adapter
        codecs.py            # closed snapshot type registry, reconstruction
        campaigns.py         # synchronous typed case orchestration and reports
        datasets.py          # explicit population projection, validation/export
    data/                    # packaged input resources
```

Keep local helpers in their domain family; the three root private modules are
shared only where there is demonstrated cross-domain need. `types.py` exports
supporting types from their owners rather than defining parallel classes.
`api.py` may remain a small lazy resolver. There is no need for both a public
facade and a second set of science wrappers. The existing `public/` and
`project/application/`, `domain/`, `ports/`, `infrastructure/`, `runtime/`
organization is a baseline to extract from, not a second target architecture.
The final number of files is not an acceptance metric. Avoid replacing it with
an equally elaborate set of layers or renaming working code solely for style.

### 2.1 Dependency direction

```text
user code / examples / tutorials
    |--------------------------> scientific API
    |                               |
    +--> optional Project           v
         campaigns/datasets ---> domain operations ---> scientific kernels
         store/codecs ---------> validated snapshots         |
                    |                 |                      v
                    +--> serialization/identity      math2d/keys/symmetry
                                      |                      |
                                      +----> ASE/NumPy/SciPy/spglib
```

Allowed dependencies (transitive imports count):

- Bulk and slab operations depend on structure utilities, mathematical and
  symmetry helpers, and calculator boundary only for explicit optimization.
  Slab depends on bulk, never the inverse. Matching depends on actual slabs
  and geometric algorithms; building consumes one validated recipe and slabs.
- Refinement/relaxation and energy/reference operations depend on constructed
  scientific states and calculator adapters. They do not depend on search
  execution or project records. Refinement may call the energy/reference
  implementation; energy must not call refinement to fabricate prerequisites.
- Domain snapshots may call their owning operation through a narrow local
  import (`InterfaceCandidate.build`); this is a delegation method, not a
  second constructor. Keep module-level imports acyclic. Type annotations
  must not cause provider/store initialization.
- Core numerical kernels, science validators, settings, identity, and
  scientific serializers must never import `calm.project`, legacy
  `calm.public` persistence components, SQLAlchemy, or project schema types.
  Project codecs import concrete scientific types, not the reverse.
- Calculator adapters do not import higher-level workflow objects. A
  provider registry is the existing provider boundary, not an application-wide
  service locator. Scientific code does not import individual optional
  providers outside that boundary.
- Presentation consumes detached rows or immutable objects. Science does not
  import visualization dependencies; methods such as `plot_pareto` delegate
  locally only when called. No implicit plotting, pandas, or file output.
- Internal modules import their concrete dependencies, not top-level `calm`.
  The top-level module and supporting `calm.types` contain re-exports only.
  Project import is lazy; no opening stores or importing heavy providers
  because a user requests `help(calm.search_interfaces)`.

Temporary old-to-new bridges may be needed while extracting individual
operations. Such bridges are explicitly identified in Phase 6 and may not
reverse dependency direction in the final implementation. Do not make the
old API and the new API independent implementations.

## 3. Reuse and extraction map

The following baseline paths exist in the uploaded v1.0.0 snapshot. The
ownership mapping identifies extraction work, not automatic permission to
change their scientific behavior. Do not move entire legacy services into
science if they retain calls to a workspace, run registration or record lookup.

| Responsibility | Baseline source / entry point | Target work |
| --- | --- | --- |
| Material and bulk state | `calm/bulk/bulk.py`, `calm/bulk/fingerprinting.py`, `calm/public/inputs/materials.py` | Wrap actual validated state once; preserve conventional/primitive transforms and fingerprint policy. |
| Bulk optimizer | `calm/public/workflows/material_optimization.py`, `calm/project/application/bulks.py` | Extract validated working-Atoms operation and evidence; record only in project layer. |
| Surface generation | `calm/slab/slab.py`, `calm/slab/oriented/`, `calm/project/application/slabs.py`, `calm/public/workflows/surfaces.py` | Retain oriented slab and termination algorithms; resolve explicit layer/width selection and build actual immutable surfaces. |
| Matching | `calm/interface/matching/_orchestrator.py`, `calm/interface/matching/_pair_identity.py`, `calm/interface/matching/search.py`, `calm/project/application/interface_searches.py` | Execute finite enumeration on two resolved slabs; expose admitted counts, source witnesses, canonical coupled recipe, ranking context. |
| Exact matching identity | `calm/keys/uid.py`, `calm/math2d/paired_lattice.py`, `calm/keys/_canonical_v2.py` | Preserve paired-map gauge and policy; separate exact snapshot identity from legacy canonical equivalence (section 5). |
| Search and selection | `calm/interface/results.py`, `calm/analysis/pareto.py`, `calm/public/collections/candidates.py`, `calm/public/records/search.py` | One candidate and one result type; pure selection over actual members, no repository queries. |
| Construction | `calm/interface/model.py`, `calm/interface/building/_kernel.py`, `calm/interface/building/_geometry.py`, `calm/project/application/interface_building.py` | Validated single-recipe construction; shared side maps and strain evidence, no ranking. |
| Strain and registry | `calm/interface/refinement/`, `calm/project/application/followups/strain_scan.py`, `calm/project/application/followups/interface_energy.py`, `calm/project/application/followups/registry_search.py` | Separate sampling/evaluation from persistence, reuse geometry and energy functions; preserve actual coordinates and sample diagnostics. |
| Relaxation | `calm/project/application/followups/relaxation.py`, `calm/project/application/followups/relaxation_backends.py`, `calm/project/domain/contracts/relaxation.py` | Extract ASE protocol and scientific validation; keep terminal versus converged evidence. |
| Calculator | `calm/calculators/spec.py`, `calm/calculators/identity.py`, `calm/calculators/runtime.py`, `calm/calculators/providers.py`, `calm/public/inputs/potentials.py` | One lazy immutable specification and operation-scoped borrowed/owned runtime; keep provider-specific implementation. |
| Raw/reference/derived energy | `calm/interface/energy/`, `calm/project/application/followups/energy.py`, `calm/project/application/followups/reference_energy.py`, `calm/project/application/followups/thermodynamics.py` | Separate evaluation, compatible reference evidence, and pure formula derivation; no record lookup. |
| Evidence validation | `calm/project/domain/contracts/strain_state.py`, `calm/project/domain/contracts/refinement_result.py`, `calm/project/domain/contracts/energy_result.py`, `calm/project/domain/contracts/relaxed_reference.py` | Extract scientific rules to owner; keep only encoding/record checks at store boundary. |
| Settings | `calm/public/inputs/settings.py`, `calm/interface/config.py` | One typed definition per operation; share resolver, not duplicated defaults. |
| Presentation | `calm/public/records/tabular.py`, `calm/public/presentation/plotting.py`, `calm/viz/` | Retain meaningful scalar projections and plotting helpers without requiring records. |
| Persistence and managed studies | `calm/public/project.py`, `calm/project/`, `calm/public/workflows/campaigns.py`, `calm/public/records/persistence.py` | Reuse mature SQLite/schema/validation and study concepts where suitable; replace projection-oriented science boundary per companion spec. |

The following legacy concerns remain explicit qualification gates: alpha
endpoints, search retention and completeness, nondefault vacuum through strain
scans, gamma reference construction, registry seed derivation, and Cu/Ni
interface multiplicity. These are scientific changes or uncertainties, not
reasons to duplicate or replace working algorithms during an architectural move.

## 4. Representation, ownership and validation

### 4.1 Scientific objects

Implement the Phase 3 immutable snapshot contract using focused Python classes
and frozen data classes for genuinely value-like settings/evidence. `frozen=True`
is insufficient to freeze an ndarray or ASE Atoms. Validate once when a snapshot
is created or decoded. Store private owned structures or immutable structure
payloads, copy caller-owned data, and return detached arrays/ASE structures.
Internal shared read-only data must not have a publicly writable alias. Use a
single narrow snapshot helper for structure ownership. Preserve supported ASE
arrays, cell, PBC, constraints and scientifically meaningful metadata; explicitly
reject unsupported state that would affect results if lost. Never serialize
live calculator state or silently strip relevant inputs. Avoid copying the
same slabs for every candidate. Do not use object inheritance just to share
`to_ase` or `scientific_id`; composition and small helper functions suffice.

One public type represents one scientific concept. Internal mathematical
carriers (e.g. a paired integer recipe or a polar decomposition) may remain
separate because their meaning differs from a whole scientific object. No
`ProjectInterface`/`PersistedInterfaceSearch` alternative public model.
Public construction of validated results is restricted to the owning scientific
operation or its trusted validated codec. Loading invokes the same invariant
validators without rerunning a calculation.

### 4.2 Settings and errors

Each operation owns its typed settings, defaults, validation, and resolution of
requested versus effective values. Use an internal omitted-value sentinel and
small shared resolver; avoid a generic arbitrary configuration engine. Expose
explicit keyword-only signatures as in Phase 4, with no unchecked kwargs.
Validate before allocating large arrays, initializing providers, or opening
output files. The public exceptions in Phase 4 live in `exceptions.py`;
scientific errors do not contain database record requirements. Preserve cause
chains. Catch expected calculation failures narrowly, not every programming
error. Do not convert a failed solver/enumeration into an ordinary success.

### 4.3 Supporting public types

The following supporting annotation paths are stable through `calm.types`
(re-exports only). They are not additional top-level convenience functions.
Use ordinary `Literal` and type aliases where enough. These names refine the
supporting evidence shorthand in Phase 4; not every carrier needs an independent
constructor exposed to users.

| Name | Owner | Minimum fields / semantic contract |
| --- | --- | --- |
| `SurfaceGenerationEvidence` | slab | effective size mode, requested/effective dimensions, transforms, frame, both face identities, symmetry policy/tolerances |
| `CorrespondenceEvidence` | interface matching | exact integer coupled maps, paired canonical key and version, orientation and symmetry policy, source/repeat/gauge witnesses |
| `SearchOrigin` | interface matching | ordered source IDs, effective settings, policy versions, search request ID, completed population ID and counts, score normalization |
| `SearchAudit` | interface matching | complete status, admitted/correspondence/retained counts, rejection/inconclusive counts and applicable source witnesses |
| `SelectionEvidence` | interface collections | scope, policy, ordered evaluated occurrence population ID/count, selected occurrence IDs; original context retained |
| `StrainState` | interface model/refinement | common and per-side reference bases, deformation tensors, signed Hencky strains, construction and cumulative relaxed-cell mapping, frame/units |
| `CalculatorEvidence` | calculators | identity or None, family/model/options, resource/version evidence, identity status (`identified` or `unknown`), limitations |
| `OperationEvidence` | scientific owner | operation/protocol, ordered input state references, resolved settings, calculator evidence if applicable, status, stopping/failure information, no back-reference cycle |
| `StrainSample` | refinement | alpha, interface or None, status, finite energy/area/objective or None, compatible references if evaluated, diagnostics |
| `RegistryProposal` | refinement | exact proposal index, proposed fractional translation, objective or None, accepted flag, current/best state information, failure diagnostics |
| `ManualReferenceEvidence` | energy | typed declarations below |
| `ReferenceSideEvidence` | energy | ordered side, reference kind, actual reference structure when calculated, energy/unit, count, calculator, convergence, origin/declaration |
| `ReferenceCapability` | energy | formula, quantity, reference kinds, requirements and limitations; baseline `ReferenceEnergyCapability` responsibilities |
| `ScientificObject` | types | closed union in companion spec, not a base class |
| `LineageSummary`, `CampaignReport`, `CampaignCaseResult`, `CampaignComparison`, `CampaignComparisonGroup`, `ValidationReport`, `LearningSample`, `CampaignBuildSelection` | project | contracts in companion spec, lazy project-only imports |

Evidence is finite, typed and immutable; detailed trace may be separate from the
state but must be available on its result. An operation result holds its input
and output snapshots. The output's compact evidence references the input and
operation declaration, not the result object containing it. This keeps the
scientific graph acyclic and avoids embedding an entire project in every object.
Missing diagnostic values are `None` with a reason, not NaN or fabricated zero.

Manual reference declarations use `ManualReferenceEvidence` with
`reference_kind: str`, `source_a: str`, `source_b: str`,
`calculator_evidence: CalculatorEvidence`, `target_scientific_id: str`,
`geometry_assumptions: str`, `composition_a: tuple[tuple[str,int],...]`,
`composition_b: tuple[tuple[str,int],...]`,
`converged_a: bool | None`, `converged_b: bool | None` and
`limitations: tuple[str,...] = ()`. Add an explicit `evidence` field of that type
(or None for calculated-reference settings) to `ReferenceEnergySettings`,
retaining Phase 4 `metadata` for supplementary provenance, not validation.
`manual_reference_energies` requires typed evidence, exact numeric fields for
the selected formula, identified compatible calculator, target/composition and
reference-kind checks. Declarations of convergence are not independent proof.
For manually declared reference geometry, enforce every check possible from
actual supplied evidence and record which physical assumptions are declared;
reject a declaration that cannot establish the baseline required compatibility.
In particular no free-text assertion overrides fixed-cell or cleavage rules.
No new unsupported manual formula is authorized. The exact supported manual
geometry evidence for each existing formula is a Phase 6 scientific gate;
where baseline requires calculable geometry not supplied, fail closed. This
explicitly refines the Phase 4 manual-evidence shorthand.

## 5. Scientific identity and seed policy

### 5.1 Separate canonical equivalence, exact recipe and evidence

CALM already has type-tagged canonical v2 encoding in `calm/keys/_canonical_v2.py`
and exact primitive coupled-pair identity in `calm/keys/uid.py`. Reuse these.
Do not substitute a hash of two independently normalized supercells, a score,
a truncated label, or the old persisted row UID for the exact recipe. Preserve
baseline material/slab fingerprint and canonical prototype keys as explicit
scientific equivalence/grouping evidence. An exact snapshot ID additionally
binds the realized geometry and settings needed for calculation. Canonical
equivalence of two matches does not imply interchangeable atomistic snapshots.

For the new storage-independent identity use the existing
`canonical_identity_digest_v2(envelope, domain=...)` with the domain
`SCIENTIFIC_IDENTITY`. Envelope is the mapping
`{"schema": "calm.scientific_snapshot", "version": 1, "kind": kind,
"payload": payload}`. Full IDs are `science:<kind>:v1:<64 lowercase hex>`.
This version is the payload policy, not the encoder version or release version.
Normalize exact integer counts/maps to Python ints / signed int64 arrays after
range validation; real geometry to finite float64, shapes and C-order arrays
with named axes; normalized booleans and UTF-8 strings. Use existing encoder
endianness, type tags and negative-zero normalization. No new rounding of exact
geometry; preserve established tolerance and rounded fingerprints **only** in
explicit canonical equivalence keys. Encode named maps with exact field names,
ordered sequences as tuples consistently, no `repr`, arbitrary object hashing,
file paths or process-local IDs. Unknown/optional values are explicit None.
Do not conflate scientific state with a calculation's execution log.

| kind | Required identity-bearing payload (all state-defining fields in addition to listed anchors) |
| --- | --- |
| `material` | actual input structure payload (ordered atomic numbers, positions, row cell, PBC, supported scientific arrays/constraints), primitive/conventional states, standardization controls and transforms, applicable optimized-state protocol and calculator identity |
| `surface` | source material scientific ID, exact orientation and two-face identity, effective generation controls, realized slab snapshot, transforms/basis |
| `candidate` | ordered actual surface IDs and faces, exact coupled primitive maps/gauge, canonical pair key and version, symmetry and orientation/exchange policies; excludes rank, score and retention |
| `search_request` | ordered surface IDs, resolved search settings, enumeration, canonicalization and ranking policy identifiers; excludes name and requested/effective distinctions that do not change actual settings |
| `search` | request ID, complete counts, deterministic ordered retained intrinsic IDs, score/rank/front evidence and complete admitted-population witness/digest; independent of occurrence IDs to avoid a cycle |
| `occurrence` | completed search ID, intrinsic candidate ID, origin ordinal and relevant source/repeat witness; no project labels |
| `interface` | exact candidate scientific ID, actual construction settings and side mapping, realized structure, deformation, stage and state-defining protocol; excludes search score and store names |
| `operation` | operation name/protocol, ordered exact input IDs, resolved settings and calculator evidence (identity or explicit unknown), applicable convention/reference IDs; no outputs or run bookkeeping |
| `result` | operation ID, status, exact output state IDs, scientific measured values, complete required evidence and diagnostics, including actual seed where applicable |

Define the prototype grouping key separately with the existing
`prototype_uid_v3` recipe (`primitive_coupled_pair_v2`), using the
scientific slab-equivalence keys obtained by extracting the baseline
canonical bulk/slab identity rules (not database lookups). Retain its
ordered pair, eight-integer primitive key, key version, symmetry, orientation
and exchange policy. The exact snapshot IDs need not reproduce historical
record IDs. If the extracted slab key encoding differs, explicitly version
the grouping policy as `calm.prototype_group.v1`; Phase 6 qualifies
equivalence classes and records any change of group strings.

All additional evidence needed to reconstruct the same scientific object is
bound by the store's separate exact content ID (companion spec). Preserve
original search occurrence when constructing and saving an interface, even if
its exact geometry ID is shared with an interface produced from a different
origin. Candidate occurrence IDs refer to search context, not a live search.
Compute completed search ID before constructing occurrences. Origin evidence
contains counts and population digest, not references back to candidate objects.
Do not use exact scientific IDs as proof of approximate equivalence or accuracy.
A change to a payload or scientific policy requires an explicit version and
regression review, not a hidden change to a digest. Phase 6 establishes golden
encoding vectors, supported ASE snapshot fields, and baseline key parity.

### 5.2 Registry seed

The baseline `stable_registry_seed` in `calm/interface/refinement/contract.py`
uses SHA-256 on `prefix:base`, first eight bytes big endian, modulo `2**31`,
where prefix is `derived` or `user:<decimal requested seed>`. Reuse that helper.
The target base is `science:<kind>:v1:<digest>:registry` with kind `operation`
and digest computed from the registry declaration: exact input interface ID,
identified calculator evidence, resolved steps, translation scale, objective
and fixed translation-only PCG64 protocol (including temperature), excluding
requested/effective seed, run name, path, or output. Record seed-base policy
`calm.registry.scientific_operation.v1`, requested seed, actual seed, RNG
protocol and declaration ID. The full operation ID also includes requested seed;
result binds actual seed and trace. Identical resolved inputs across standalone
and managed execution produce identical seed and, in the same qualified runtime,
repeatable proposals. This deliberately changes the old target/run UID base;
exact numerical seed parity with v1.0 is not asserted. Qualify the helper against
fixed vectors and compare old/new scientific sampling under a common effective
seed, without claiming all streams are distinct (31-bit collision possible).

## 6. Calculator lifecycle

One operation-scoped executor uses the same scientific functions for direct
ASE and `Potential` forms. Validate exactly one input; resolve provider spec
and capability/identity at the execution boundary. Construct a provider runtime
once per synchronous operation, reuse for sequential samples when supported,
attach only to fresh working atoms, detach when producing snapshots. No global
cache required. A direct calculator is borrowed for the duration; do not close
or modify its configuration, and do not promise thread safety. Owned provider
resources are cleaned up using actual supported provider lifecycle (no invented
universal close). Preserve external file/resource prerequisites explicitly.
Do not catch initialization errors and substitute EMT or another calculator.
Unknown identity can support raw energy only, not compatibility claims. Keep
identity/parameters and resource version evidence immutable; when unavailable,
record limitation or reject a required identified protocol. Provider construction
is never triggered by loading or plotting. Tests use lightweight real ASE
calculators and deterministic test doubles where appropriate; provider-specific
qualification remains separate and is not established by a stub backend.

## 7. Packaging and documentation

The baseline `pyproject.toml` puts NumPy and SQLAlchemy in core, with ASE,
SciPy and spglib in `science` extras. For the target, make NumPy, SciPy, ASE
and spglib core dependencies (retain qualified version bounds initially).
A supported ordinary installation of the package must run W01 without extras.
Retain SQLAlchemy in a `project` extra for the chosen SQLite store adapter;
no mandatory database dependency on scientific operations. `open_project`
without this extra raises an actionable installation error. Use one store
implementation, not parallel SQLite and SQLAlchemy backends. Keep provider
extras, table/plot extras, docs/dev dependencies distinct; do not force
incompatible ML frameworks into one environment. Define optional-dependency
error messages and test wheel contents and fresh core/project installations.
Exact environment/packaging edits, including compatibility of the old `science`
extra and supported Python versions, belong to Phase 6. No dependency change now.

Keep the current public manual and root `public_api.md` accurate for released
behavior until the corresponding feature is implemented and verified. The
`design/` directory is not public docs, not a wheel resource, and not a second
API manual. Publish task-oriented short examples and reference docs derived
from actual supported signatures, not the future design. Preserve tutorial
structures in package data. Do not expose internal storage/agent/audit
terminology in ordinary scientific usage documentation.

## 8. Architecture qualification and migration guardrails

| ID | Target acceptance scenario | Traceability |
| --- | --- | --- |
| ARCH-T01 | Core W01 in fresh install with project/provider modules unavailable; no hidden writes. Static import checks and subprocess import probe enforce transitive boundary. | D01,D10; API-T01 |
| ARCH-T02 | Standalone and managed operation parity with same scientific inputs; one authoritative validator/kernel, no duplicate facade. | D02–D04,D14; API-T02,12 |
| ARCH-T03 | Detached ASE/array/nested evidence ownership, shared slabs, no back-reference cycles, same types after reload. | D02,D06,D11; DM-T02,11,14 |
| ARCH-T04 | Exact identity vectors, role reversal and changed geometry/settings separation; canonical coupled grouping retained; score/name changes do not alter intrinsic recipe. | D07,D12; API-T04–06 |
| ARCH-T05 | Seed vectors and identical standalone/managed proposal stream in same runtime; explicit old-seed parity experiment. | D07,D12; API-T08 |
| ARCH-T06 | Lazy calculator/optional imports, direct/typed parity, unknown identity limitations, no runtime persisted or shared by snapshots. | D06,D10; API-T07 |
| ARCH-T07 | Owner validates at creation and reload, no separate scientific contract for storage; manual references and nonconvergence fail closed. | D07,D09,D11; API-T09–11 |
| ARCH-T08 | Public names/signatures/type hints, meaningful representations, fresh wheel installs, example execution and public-doc boundary. | D05,D08,D10,D13–D15; API-T13 |

Phase 6 will assign exact test files and independently justified numerical
expectations. Replace old tests that prohibit the new supported architecture
only when the corresponding new contract exists; preserve scientific tests and
negative cases. Do not globally disable import-boundary tests or remove legacy
modules before their consumers are migrated. A passing ownership test does not
prove scientific equivalence. The package tree and advanced project model are
proposed decisions for maintainer approval; versioning, migration support,
precise scientific regression tolerances and implementation ordering are Phase 6
release gates. See the companion document for project schema and study contracts.
