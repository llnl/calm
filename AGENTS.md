# CALM repository guidance

CALM constructs and analyzes coherent solid–solid atomistic interfaces. Start
from the scientist's workflow. Keep scientific calculations usable without
projects, database sessions, identifiers, plotting or optional providers.

## Establish the scope

- Inspect `git status --short --branch` and preserve existing work. Stay on
  the assigned branch. `main` is the active development and integration branch.
  This implies no v2.0 tag or release. Use `v1.0.0` as the scientific regression
  baseline. Identify revisions by commit when comparing results.
- Read only the relevant contract, implementation and tests. Distinguish
  proposed, approved and implemented behavior. The project redesign calls
  for no v1 compatibility layer or legacy database migration. Leave existing
  projects intact. Release numbering and provisional schema handling remain open.
- For design work edit only assigned material under `design/` and explicitly
  authorized supporting contracts. Keep future features out of published
  docs and production code. For implementation use the authorized milestone
  and its acceptance cases. Do not turn a review into an implementation task.
- Run the requested check, capture baseline evidence or make the scoped edit
  directly. Reuse valid evidence. Ask only about consequential gaps that
  affect the assignment. Keep unrelated decisions open.
- Exclude `archive/`, generated sites, saved projects, weights, virtual
  environments and generated outputs from general discovery. Use disposable
  copies for storage tests. Never copy credentials or personal provider,
  model, agent or environment settings into the checkout.

## Protect the root README

Keep the official title `# CALM: Canonicalized Affine-invariant Lattice Matching for Interface Modeling` and the
`## Development and support`, `## Contributing` and `## License` sections
in the root `README.md`. Preserve the institutional wording, public support
information, PEP 8 requirement and expectations for unit, documentation
and package build tests. Operational details such as the pull request
destination, support URLs and build commands may track the repository.

Even during documentation consolidation or cleanup, do not remove,
relocate, paraphrase or replace mandatory attribution, legal or support
text with Sphinx links or other material unless Stephen explicitly approves
the specific change. Keep the approved License section verbatim, including
both links, the contribution terms, SPDX identifier and LLNL code.

```markdown
## License

CALM is distributed under the terms of the [MIT License](LICENSE). See [MIT License](LICENSE) and [NOTICE](NOTICE) for details.

All new contributions must be made under the MIT license.

SPDX-License-Identifier: MIT

LLNL-CODE-2024998
```

Before merging or recommending merge of any README or documentation
change, review the root `README.md` diff against the approved content
(`git show 682e096:README.md` and any subsequent specific approvals).
Run `python -m pytest -q tests/repository/test_root_readme.py` and
resolve any discrepancy before proceeding.

## Find the source of truth

| Need | Start here |
| --- | --- |
| Current public behavior | `public_api.md`, `calm/__init__.py`, `calm/api.py`, `engineering/architecture/current-public-contract.json`, related tests |
| Scientific behavior | `sphinx-manual/source/conventions.rst`, relevant Sphinx theory page, `calm/bulk/`, `calm/slab/`, `calm/symmetry/`, `calm/math2d/`, `calm/interface/` |
| Data and analysis | `calm/structure/`, `calm/analysis/`, `calm/calculators/`, `calm/viz/` |
| Current persistence | `calm/project/snapshot_project.py`, `calm/project/storage/`, `calm/serialization/` |
| Redesign P01–P11 | `design/project-redesign-roadmap.md` and S01–S12 in `design/project-redesign.md`. P01 is a disposable comparison before production schema changes. |
| Earlier M00–M09 or W01–W08 | `design/implementation-roadmap.md`, `design/design-principles.md` and their relevant references |
| Checks and packaging | `pyproject.toml`, `pytest.ini`, `environments/`, `tests/`, `examples/`, `benchmarks/`, `engineering/architecture/` and `engineering/qualification/` |

## Protect scientific meaning

- Cell vectors are columns in CALM mathematics and rows in ASE. Verify
  coordinate transforms, handedness, periodicity, termination shifts and side
  order. Resolve ambiguous terminations explicitly.
- The periodic bicrystal has A-top/B-bottom and B-top/A-bottom contacts.
  Initially `periodic_gap` defaults to `gap`. Preserve deliberate unequal
  gaps. Vacuum on isolated surfaces is separate. Equal spacing does not imply
  equal contact chemistry. Historical vacuum builds require separate treatment.
- Principal Hencky strains are dimensionless. `max_principal_strain` limits
  the maximum absolute value. At `alpha=0` A is unstretched, at `alpha=1` B
  is unstretched. Fractional registry is periodic.
- Preserve canonicalization, symmetry, ordered correspondence, deterministic
  selection and Pareto scope. Build the exact requested occurrence or shortlist.
  Keep scientific identity, search context, stored evidence and labels distinct.
- Separate raw energies and derived interfacial quantities. Check calculator
  identity, reference states, composition, area, multiplicity, units and
  convergence. Use independent expectations or justified reference results.
  Preserve baseline fixtures, tolerances, warning policy and scientific tests.
- Use one scientific implementation across standalone and managed workflows.
  Respect Python versions and Ruff settings in `pyproject.toml`. Prefer explicit
  signatures, type annotations and meaningful domain names. Document shapes,
  units, defaults, copy behavior, errors and result meaning. Keep inspection
  useful in a notebook. Avoid duplicate facades, speculative frameworks,
  incidental dependencies and unrelated formatting.

## Codex skills and optional reviewers

The lead uses Astra 6.3 Medium. When delegation is useful, use the Sol 6.2
Medium default for bounded implementation, docs or checks. Use the named
Astra reviewers for specialist review; science and persistence use High.
Escalate one unresolved question through the matching reviewer, not by
switching the lead model or adding a parallel swarm. State the blocker and
what was already checked. Do not repeat a completed check without cause.

Use only the relevant skill; if not discovered, read
`.agents/skills/<name>/SKILL.md`.

| Skill | Specialist reviewer | Scope |
| --- | --- | --- |
| `calm-milestone` | Primary agent | Contract, scope, acceptance evidence and handoff |
| `calm-science` | `calm_science` | Geometry, matching, refinement and energetics |
| `calm-storage` | `calm_storage` | Snapshots, provenance, transactions and recovery |
| `calm-performance` | `calm_performance` | Comparable workloads, scaling, time, memory and storage |
| `calm-ux` | `calm_ux` | Scientist workflows, Python ergonomics, discovery, selection, file access and recovery |
| `calm-ui` | `calm_ui` | Scientific figures, atomic views, accessibility, linked selection, notebooks and terminal presentation |
| `calm-architecture` | `calm_architecture` | Module ownership, dependency direction, optional imports and maintainability |
| `calm-quality` | `calm_quality` | Independent assessment of test evidence, regression coverage and failure cases |

### Select reviewers by risk

Lead alone for routine work. A skill does not authorize delegation. Within
session permissions, use one reviewer per consequential question; do not
add another for the same question. For broad qualification, stage the reviews,
reuse unaffected evidence and close completed threads before the next stage.

For P01, split risks into lost occurrences, workload parity and dependency
direction. For plots, separate candidate selection/build from chart fidelity.

For consequential scientific or architectural work obtain independent
verification when authorized. The lead owns execution and integration. Brief
each reviewer with one question, exact candidate, relevant paths and existing
evidence (renders for visual review). Supply applicable guidance once. Reviewers
do not edit, run tests or jobs, or delegate. Return findings and evidence gaps.
The lead resolves disagreements and reruns affected checks. At most three
subagent threads may run concurrently; runtime permissions govern access.

## Test and hand off

Use the active supported Python environment. For this development work
`calm-science` is the established environment. Check availability before
running tools. Do not change environments, install dependencies, download
potentials or submit jobs without authorization.

Start with the smallest relevant check at the repo root. The helper lists
its pytest files, uses the invoking Python and defaults to spglib exception
mode unless the caller overrides it. Keep counts, failing assertions and
artifact locations; read full logs only when needed to diagnose a failure.

```sh
python engineering/qualification/agent_checks.py --list
python engineering/qualification/agent_checks.py --dry-run matching build
python engineering/qualification/agent_checks.py storage
SPGLIB_OLD_ERROR_HANDLING=False python -m pytest -q tests/unit/interface/test_interface_construction_m03a.py
python engineering/qualification/check_repository_root.py --show-current
```

For file and payload sizes, pass a closed disposable project directory to
`python engineering/qualification/snapshot_size.py`. Run `python -m ruff check`
on affected Python paths. For broader checks consult
`engineering/qualification/qualification-matrix.json` and
`python engineering/qualification/qualify.py --help`. Heavy benchmarks,
provider and release qualification require explicit scope. Preserve existing
architecture checks and update only affected contracts and tests.

Keep executable tooling and machine-readable contracts in `engineering/`.
Keep narrative Markdown out of that tree. Update the exact root ownership
contract and test together when adding a root entry. Exclude designs and
agent resources from public docs and distributions.

Report changed paths, commands and outcomes including failures and skips,
remaining risks, the next bounded action and a proposed commit message.
In an authorized roadmap, continue after authorized milestone commits until
complete, paused or blocked; do not start unapproved milestones.
Skipped or unavailable checks leave evidence gaps. Do not switch branches,
commit, push, tag, publish, migrate projects or upload artifacts without
explicit authorization.
