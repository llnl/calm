# CALM maintainability work

Local follow-up to the refactor audit at `e4ab874` on `fix/release-readiness`.
These checks are independent of release qualification. Use `calm-science` with
`SPGLIB_OLD_ERROR_HANDLING=False` and disposable projects. Each change gets
separate correctness and efficiency review. Keep scientific identities,
storage contracts, public behavior and implementation fingerprint checks.

- [x] R01 — Prove checkpoint rollback and reproduce the selection defect.
- [ ] R02 — Share campaign declaration encoding and respect case selections.
- [ ] R03 — Prepare reference geometry once and measure copies, time and memory.
- [ ] R04 — Reuse ordered recovery rows within a single locked attempt.
- [ ] R05 — Name the source-to-primitive coordinate mapping.
- [ ] R06 — Decompose identity validation behind the same envelope.
- [ ] R07 — Give shared test inputs an owner and isolate mutable fixtures.

## R01 — Checkpoint rollback

The original test accepted an unrelated pre-write exception. The revised test
observes the first insert succeeding and the second failing on a missing foreign
key, verifies an empty batch after reopening and retries with distinct output
IDs. A read-only reopen verifies both ordinals. Reviewers were `calm_quality`
and `calm_performance`. The latter confirmed that the observers are engine-local.

A disposable Cu/Ni (100) campaign with reversed case order, four candidates per
search and explicit ordinal 3 in each case built the right two occurrences.
Saving an alias raised `ValueError` before and after reopening because the
second case overrode the default. Land the public regression with R02.

`python -m pytest -q tests/unit/project/test_campaign_execution_qualification_m07a2.py`
passed 5 tests. The same early exception now fails the test. Changed-file Ruff passed.
