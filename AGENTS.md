# CALM repository guidance

## Purpose and development scope

CALM constructs and analyzes coherent solid-solid atomistic interfaces. Prioritize the scientific user's workflow over storage and orchestration details. Apply the global agent guidance without duplicating the global team, delegation policy or provider configuration.

During the API redesign, `v1.0.0` is the scientific regression baseline; `develop/v1.1` is the provisional integration branch. The final release version, public API compatibility and saved-project compatibility are separate decisions. Do not assume they have been settled by the branch name.

- Design assignments may change the assigned files under `design/` and explicitly authorized supporting repository contracts, not production code, public documentation or baseline scientific tests. Distinguish proposed, approved and implemented behavior.
- Implement only an authorized milestone with an approved contract and observable acceptance criteria. Identify affected behavior and relevant baseline checks before changing it. Preserve the working state between milestones.
- Do not independently settle unresolved scientific, compatibility, storage migration or public API decisions. Escalate only material ambiguities; do not block routine work on unrelated open questions.

## Where to look

Read only the sources relevant to the assignment. Start with the applicable design requirement and follow references rather than loading all design documents each time.

| Location | Role |
| --- | --- |
| `design/design-principles.md` | Target requirements CALM-D01 through CALM-D15; check status before implementation. |
| `design/` | Proposed and approved future workflow, domain, API and architecture specifications as they are added. |
| `public_api.md`, `calm/__init__.py`, `calm/api.py` | Current supported API and exports; confirm behavior in source and tests. |
| `calm/bulk/`, `calm/slab/`, `calm/symmetry/`, `calm/math2d/`, `calm/interface/` | Existing scientific implementations. |
| `calm/public/`, `calm/project/`, `calm/serialization/` | Current public facade, project management and serialization; not immutable target architecture. |
| `calm/calculators/`, `calm/analysis/`, `calm/viz/` | Calculator integration, analysis and visualization. |
| `docs/reference/units-conventions.md`, relevant `docs/understand/` pages | Current documented scientific conventions; cross-check implementation. |
| `examples/`, `tests/`, `benchmarks/` | Executable workflows, scientific and software tests, qualification workloads. |
| `engineering/architecture/`, `engineering/qualification/` | Current machine-readable contracts and qualification tools. |
| `pyproject.toml`, `pytest.ini`, `environments/` | Dependency, lint, testing and environment authorities. |

Avoid scanning `archive/`, generated sites, databases, saved projects, model weights, virtual environments or generated example/benchmark outputs unless needed for the assigned task. Missing future design files are not implemented contracts.

## Bounded execution during the refactor

- Treat approved designs and roadmap acceptance criteria as inputs, not new planning assignments. Run existing checks and capture baseline evidence directly with build; do not delegate routine execution or discovery. Read only the assigned milestone, fixture, and necessary source paths.
- Start with a concrete action: run the specified command, capture the specified evidence, or make the authorized small edit. Write authorized outputs as soon as they are available; do not produce another plan or audit in place of the deliverable. Reuse valid evidence and existing tests.
- Each assignment has one bounded deliverable and an explicit stop condition. If progress is blocked, report the exact failing command or missing decision; do not expand into an unrelated repository review. Follow global retry limits. Use plan only for a specific unresolved consequential decision and verify for consequential scientific or architectural work, with a focused handoff after evidence exists. Never substitute routine capture for required independent review.

## Scientific API and Python design

- Target direction: standalone scientific objects and operations with optional project management. Scientific code must not require project labels, persisted IDs, database sessions or storage records. Study management should consume the scientific API.
- Start from representative user workflows. Make return values useful directly in the next operation; honor exact candidate or shortlist selection. Do not silently re-rank, filter or substitute user choices.
- Prefer cohesive, readable modules, meaningful scientific names, explicit signatures and type annotations. Use methods for behavior naturally owned by an object and functions for multi-object operations. Avoid duplicate facades, generic frameworks and wrappers around established ASE/NumPy functionality without a demonstrated need.
- Document public inputs, shapes, units, effective defaults, copy/mutation behavior, result meanings and expected failures. Make informative representations and basic interactive inspection part of the public contract. Do not add convenience pathways that duplicate scientific logic.
- Keep calculator providers and visualization concerns outside geometry-only computation. Do not expand dependencies, change defaults or introduce mandatory storage as an incidental refactor.
- Preserve Python compatibility declared in `pyproject.toml`. Follow its Ruff policy; do not reformat unrelated files or change lint policy merely to obtain passing checks.

## Scientific correctness

Use `docs/reference/units-conventions.md` and the relevant scientific implementation as the current convention references. Preserve these meanings unless an approved methodological change explicitly replaces them:

- Cell vectors are columns in CALM's mathematical conventions and rows in ASE. Check coordinate transforms, handedness, periodicity, symmetry and side ordering explicitly.
- A contributes its top contact face and B its bottom. Do not silently choose ambiguous terminations or interchange ordered surface pairs.
- Principal Hencky strains are dimensionless; `max_principal_strain` limits the maximum absolute principal strain. Preserve the existing strain-partition endpoint meanings (`alpha=0`: A unstretched; `alpha=1`: B unstretched) and the periodic fractional registry convention.
- Distinguish raw calculator energies from derived interfacial quantities. Establish reference energies, area, interface multiplicity, units, calculator consistency and convergence before interpreting results.
- Preserve canonicalization, equivalence/deduplication, deterministic ordering where contractual, and scientific invariants. Scientific equivalence does not necessarily require identical persistent IDs or serialized bytes.
- Validate changed science against independent expectations, analytical cases or justified reference results. Do not loosen tolerances, alter or regenerate baseline fixtures, suppress warnings or remove tests just to pass. An unavailable backend or skipped test is not a successful scientific verification.

## Testing and qualification

Use the active supported Python environment. Inspect its availability; do not install dependencies, download potentials, submit jobs or change environments without authorization. Begin with the smallest relevant test selection, then the affected public, scientific, integration or architecture checks. Examples of existing commands:

```sh
python -m pytest -q <relevant-test-path>
python -m ruff check <changed-python-path>
python engineering/qualification/check_repository_root.py --show-current
python environments/validate_environment.py --profile science
```

The placeholders in the first two commands must be replaced with actual paths. Consult `engineering/qualification/qualification-matrix.json` for broader profiles and `engineering/qualification/qualify.py --help` before invoking them. Run only the assigned and relevant profiles; heavy provider, benchmark and release qualification require explicit scope. Use temporary/disposable outputs and do not overwrite user projects. Keep existing architectural checks until their approved replacement is implemented; change only the affected contract and corresponding tests, retaining scientific coverage.

## Documentation, repository and handoff

Keep future designs in `design/`, current user-facing material in `docs/` and executable/machine-readable engineering infrastructure in `engineering/`. Maintain the exact root ownership contract when an authorized root entry changes. Do not add narrative Markdown to `engineering/`. Keep agent guidance and proposed designs outside published documentation and distribution artifacts. Public documentation must describe supported behavior and demonstrate executable scientific workflows, not internal agent or qualification processes.

Preserve user edits and work on the assigned branch. Do not switch branches, commit, push, tag, publish, migrate existing projects or upload artifacts unless specifically authorized. Do not copy credentials, personal provider settings, global OpenCode files or generated dependency state into the repository. Report changed paths, acceptance evidence, checks actually run (including failures/skips), remaining risks and the next bounded action. Supply a proposed Git commit message for each completed change; leave the commit to the user unless requested otherwise.
