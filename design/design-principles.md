# CALM design principles and requirements

**Status:** Proposed target design, Phase 1
**Baseline:** CALM v1.0.0
**Scope:** Next-generation public scientific API and optional project management

This document specifies the intended direction of CALM development. It does not
claim that the proposed behavior is implemented in v1.0.0. Subsequent design
specifications must refine these requirements without silently contradicting
those already accepted. The release version and backward-compatibility policy
remain open decisions.

## 1. Product purpose

CALM is a scientific Python library for constructing, analyzing, and evaluating
coherent solid-solid interface models. Its primary users are materials scientists
and computational researchers working with atomistic crystal structures.

The scientific problem, not the organization of stored data, defines the public
interface. A researcher must be able to perform a single calculation interactively,
compose a custom modeling workflow in a script, or manage a large reproducible
study using the same scientific objects and algorithms. Project management is an
optional extension of that library, not a prerequisite for using it.

## 2. Scope

Retain the scientific capabilities of the v1.0.0 baseline: periodic bulk inputs,
ideal bulk-derived surfaces and explicit terminations, finite coherent
surface-supercell matching, candidate comparison and Pareto analysis, interface
construction, strain partitioning, registry refinement, calculator-backed
relaxation, raw energies and supported derived interfacial quantities. Retain the
ability to manage datasets, synchronous campaigns, scientific lineage, and
persistent studies.

The redesign does not by itself broaden the scientific domain. Coherent periodic
models do not resolve misfit dislocations or establish equilibrium terminations,
kinetic accessibility, or thermodynamic stability. No new physical models,
calculator families, distributed execution systems, or task queues are required
by this phase. Existing supported scientific behavior is the baseline, not a
claim that every current implementation or result is correct.

## 3. Design requirements

The following requirements are normative for the target architecture. The
acceptance column defines observable release evidence; detailed signatures,
module boundaries, schemas, fixtures, and tolerances will be specified later.

| ID | Requirement | Acceptance criterion |
| --- | --- | --- |
| CALM-D01 | Scientific calculations must be independent of project persistence. | A complete geometry-only workflow from bulk inputs to a constructed interface succeeds without opening a project, database, or workspace, and creates no implicit project artifacts. |
| CALM-D02 | Scientific objects must have coherent responsibilities and consistent public representations. | An equivalent object obtained from computation or project retrieval supports the same scientific operations without requiring a record lookup or conversion through an internal persistence type. |
| CALM-D03 | Operations must be composable and honor explicit user selection. | An individual valid candidate or an explicitly selected candidate collection can be constructed without recovering its parent search or silently applying another ranking or filtering policy. |
| CALM-D04 | Provide one authoritative implementation of each scientific operation. | Standalone, managed, and convenience pathways use the same scientific algorithms, validation, and resolved settings. Matched inputs produce scientifically equivalent results. |
| CALM-D05 | Use scientific vocabulary and progressive disclosure of complexity. | The first-interface workflow needs only domain-relevant concepts and required scientific choices. Routine inputs do not require project labels, database identifiers, or knowledge of internal configuration hierarchies. Advanced controls remain available. |
| CALM-D06 | Use established scientific ecosystem interfaces where appropriate. | ASE structures can be used as inputs and obtained from structure-bearing results through a documented interface; NumPy data have documented shapes, units, and ownership. Supported calculators can be supplied through a documented ASE-compatible boundary. |
| CALM-D07 | Scientific assumptions, settings, and limitations must be inspectable. | Each result exposes the effective settings and information needed to interpret its scientific meaning. Ambiguous terminations, reference states, and incompatible calculator or geometry choices are not silently resolved. |
| CALM-D08 | The API must be discoverable and usable interactively. | Major public objects have informative text representations, documented attributes and operations, and useful public type annotations. Users can inspect candidate collections, select members, and access quantitative results without consulting storage schemas. |
| CALM-D09 | Failure behavior must be explicit and actionable. | Expected invalid inputs, missing dependencies, ambiguity, empty searches, and nonconvergence have documented outcomes. Errors identify the relevant input or failed operation and give useful recovery guidance when possible. |
| CALM-D10 | Installation must prioritize the primary scientific use case. | A documented installation from the supported source or distribution path provides the dependencies for a calculator-free first-interface workflow. Heavy calculator providers, visualization extras, and specialized tooling do not obstruct that workflow. |
| CALM-D11 | Persistence and study management must preserve scientific meaning. | Explicitly saved scientific objects can be recovered with their scientific inputs, settings, results, and applicable lineage intact. Managed execution uses the same scientific capabilities as standalone execution, and does not silently change their meaning. |
| CALM-D12 | Scientific correctness and reproducibility must survive the refactor. | Representative v1.0.0 results are compared against the target implementation using scientific equivalence criteria, invariants, and justified tolerances. Intentional methodological changes are separately documented and tested. |
| CALM-D13 | Documentation must follow the user's scientific objectives. | Executable examples cover the first interface, explicit candidate selection, refinement, relaxation, energy interpretation, and optional project management. Documentation uses the supported API and agrees with actual behavior. |
| CALM-D14 | Implementation must remain modular, readable, and testable. | Scientific operations can be tested independently of persistence. Module ownership and dependency direction are explicit. Shared behavior is not duplicated; abstractions have a demonstrated use. |
| CALM-D15 | Treat usability as a release requirement. | Representative users unfamiliar with CALM can complete agreed tasks using the installation guide and public documentation. Record success, errors, unnecessary actions, and elapsed effort; resolve blocking problems before release. |

## 4. Architectural invariants

- The scientific layer must not depend on project orchestration, persistence
  records, database sessions, storage schemas, or project-specific queries.
  Scientific objects may carry domain-level metadata without being persistence
  records. Study management may depend on the scientific layer, not the reverse.
- No computation should create or modify a persistent project implicitly. An
  operation that writes files, mutates an object, or executes an external
  calculator must have a clear documented contract for those effects.
- Scientific results must be usable independently of the execution pathway.
  Persistent record identity, storage layout, naming, and provenance management
  are distinct from the scientific representation of a result. Scientific
  equivalence need not imply identical record identifiers or serialized bytes.
- Public methods are appropriate for operations naturally owned by an object;
  functions or task-specific objects are appropriate for multi-object operations
  or configurable algorithms. Choose the interface by user intent and ownership,
  not by an arbitrary preference for methods or functions. Any convenience method
  delegates to the same implementation and validation as the primary operation.
- Make numerical defaults available when justified and document their effects.
  An explicit input is required where a default would silently choose a materially
  different scientific problem. Effective settings must remain inspectable.
- Preserve established units and scientific conventions unless an intentional
  change is justified, specified, and validated. In particular, preserve the
  logarithmic strain definition, ordered contact faces, strain-partition
  convention, periodic registry convention, and reference-energy normalization.
- Avoid general-purpose workflow frameworks, duplicate public facades, speculative
  abstractions, or unnecessary wrappers around ASE and NumPy. Retain existing
  validated implementations where they satisfy the target requirements.

## 5. Usability qualification

Phase 2 will specify executable target workflows and task-based acceptance
scenarios before production implementation begins. Include at least:

1. Install CALM and construct a first unrelaxed coherent interface from known
   bulk structures, without a calculator or project.
2. Explore a bounded search, compare candidates, and build a chosen candidate
   or exact shortlist, including a non-Pareto candidate if buildable.
3. Supply an ASE-compatible calculator, refine or relax a model, inspect
   convergence, and obtain the appropriate energy result and reference convention.
4. Save and reopen results in an optional project; demonstrate scientific parity
   with the standalone calculation and recover applicable lineage.
5. Execute a repeated or multi-system study without reimplementing the science.

Include negative cases such as ambiguous terminations, an empty search, invalid
settings, unavailable optional dependencies, and nonconverged relaxation.
Automated workflow tests verify executable behavior; actual user observation
verifies discoverability and friction. Neither replaces scientific validation.
Avoid arbitrary line-count requirements that encourage hiding important choices.
Establish task-specific time and effort targets during workflow design, not by
asserting an unmeasured usability improvement.

## 6. Compatibility and implementation policy

Design the target API on its scientific and usability merits before deciding
which v1.0.0 public APIs to retain. Internal module organization, internal record
representations, and historical storage schemas are not automatically target
design constraints. Nevertheless, public Python compatibility and saved-project
compatibility are separate release decisions; neither may be changed silently.

If the supported v1.0.0 public API remains backward compatible, the next release
may be v1.1.0. A release with incompatible public API changes must use a major
version under semantic versioning. The `develop/v1.1` branch name is provisional
and does not determine the release version. The treatment of existing project
files, migration or regeneration guidance, and any necessary transition APIs
must be explicitly agreed before implementation of breaking changes. Never
modify historical projects destructively as a consequence of opening them.

During the design phase, keep the current implementation, user documentation,
and qualification contracts describing actual behavior. Existing architectural
checks that enforce the Project-centered API are legitimate baseline tests, but
not permanent target requirements. At implementation time, update such checks
only in the milestone introducing the corresponding approved replacement
contract; preserve independent scientific correctness and regression checks.

Use bounded, reviewable changes that leave the repository testable. Establish a
scientific regression baseline from the tagged release before changing execution
paths. Do not equate identical stored records or tutorial candidate counts with
scientific equivalence: compare the intended quantities, geometry, invariants,
and documented conventions. Resolve any unexplained differences before release.

## 7. Decisions deferred to later phases

- The minimum representative user workflows and their exact Python expressions.
- The scientific domain model, object ownership, mutability, and collection types.
- The precise public functions, methods, parameters, defaults, and result types.
- Internal package layout and dependency boundaries.
- Project persistence, provenance representation, and compatibility policy.
- Dependency distribution, supported platforms, and qualification thresholds.
- The final release version and implementation sequence.

These decisions must be evaluated against the requirements above. Do not begin
production refactoring until the representative workflows, domain model, and
public API contracts have been reviewed and the migration policy has been agreed.

## 8. Baseline references

The following v1.0.0 repository paths establish the existing public and scientific
contracts reviewed for this proposal:

- `README.md` and `public_api.md`: current Project-centered interface and supported installation.
- `docs/reference/supported-scope.md` and `docs/reference/units-conventions.md`: scientific boundaries, units, and conventions.
- `docs/learn/first-interface.md`: current initial scientific workflow.
- `docs/use/projects.md`: current persistence, lineage, and recovery behavior.
- `pyproject.toml`: existing base and optional dependencies.
- `engineering/architecture/current-public-contract.json` and `current-package-ownership.json` in the same directory: current API and package boundaries.
- `sphinx-manual/source/navigation.json` and `DOCUMENTATION_STYLE.md` define public navigation and editorial guidance. The earlier audience policy is in `engineering/architecture/historical-markdown-site.json`.

The design documents are maintainer specifications, not current user-facing
manual pages. Keep them in the repository-only `design/` directory.
