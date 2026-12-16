# CALM repository guidance

CALM constructs and analyzes coherent solid–solid atomistic interfaces. Start
from the scientist's workflow. Keep scientific calculations usable without
projects, database sessions, identifiers, plotting or optional providers.

## Establish the scope

- Inspect `git status --short --branch` and preserve existing work. Stay on
  the assigned branch. `develop/v1.1` is the provisional integration branch.
  Use `v1.0.0` as the scientific regression baseline. Identify revisions by
  commit when comparing results. The branch name does not select a release.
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

## Find the source of truth

| Need | Start here |
| --- | --- |
| Current public behavior | `public_api.md`, `calm/__init__.py`, `calm/api.py`, `engineering/architecture/current-public-contract.json`, related tests |
| Scientific behavior | `docs/reference/units-conventions.md`, relevant `docs/understand/` page, `calm/bulk/`, `calm/slab/`, `calm/symmetry/`, `calm/math2d/`, `calm/interface/` |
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

Use GPT-6.3 Astra (`gpt-6.3-astra`) for the lead and every delegated task.
`.codex/config.toml` sets the project defaults. Each reviewer in
`.codex/agents/` also selects Astra explicitly. If the model is unavailable,
report the limitation and ask before substituting another model.

Skills are in `.agents/skills/<name>/SKILL.md`. Use a relevant skill directly
or read its file when automatic discovery is unavailable. For example, use
`$calm-storage` to trace one candidate through a project round trip.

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

Follow the session's delegation policy. A skill invocation alone requests no
delegation. The lead owns discovery, implementation, execution, integration
and final verification. Use the smallest subset that addresses the risks.

| Task | Default when delegation is authorized |
| --- | --- |
| Routine discovery, coding or checks | Lead alone |
| One focused concern | One specialist |
| Cross-disciplinary work | Two reviewers with distinct questions |
| Major architectural decision | Up to three concurrent reviewers |
| Broad qualification | Review in stages, reusing evidence and closing finished threads before the next stage |

For P01, ask storage whether sharing loses occurrence evidence, performance
whether the workloads are comparable and architecture whether a proposed
store leaks into scientific code. For a Pareto plot, UX can trace the chosen
candidate through construction while UI inspects the chart and linked table.
Ask science to check the methodology or quality to test the strength of the
evidence when that is the risk.

For consequential scientific or architectural work obtain independent
verification when authorized. Give each reviewer one question, relevant
paths, the diff and available evidence, including renders for visual review.
Reviewers advise without editing, running jobs or delegating. The lead checks
findings against evidence, resolves disagreements and reports verification
gaps. Avoid duplicate reviews of unchanged work. Runtime permissions govern
access. The project limits concurrent subagent threads to three.

## Test and hand off

Use the active supported Python environment. For this development work
`calm-science` is the established environment. Check availability before
running tools. Do not change environments, install dependencies, download
potentials or submit jobs without authorization.

Start with a specific test or a focused group. Run only relevant commands
from the checkout root. The helper lists its exact pytest files and runs
them with the invoking Python. It defaults to spglib exception mode and
preserves an explicit caller setting.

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
Skipped or unavailable checks leave evidence gaps. Do not switch branches,
commit, push, tag, publish, migrate projects or upload artifacts without
explicit authorization.
