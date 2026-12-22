---
name: calm-architecture
description: Evaluate module ownership, public API boundaries and optional dependencies when a CALM change crosses scientific, persistence, calculator or presentation layers.
---

# Trace the dependency that changed

Start from the affected public call or import. Follow it through the owner of
the calculation and back to the caller. Compare the current implementation
with `engineering/architecture/current-package-ownership.json` and the
applicable parts of `design/target-architecture.md`. Distinguish an approved
change in ownership from an unapproved design proposal.

- Contrast the standalone path with its project or campaign use. Identify
  any second calculation, validation policy, ranking algorithm or default.
  Trace imports as well as runtime requirements. A geometry-only user should
  need no project session, provider initialization or plotting backend.
- Track mutable ASE and NumPy data at module boundaries. Check that lazy
  queries have clear lifetimes and detached scientific results remain useful
  after closing their source project.
- Check public exports in `calm/api.py` and `calm/__init__.py` against the
  public contract. Question new wrappers or generalized infrastructure by
  naming the actual callers they serve and the maintenance cost they add.

Use the applicable check in `tests/architecture/test_api_export_ownership.py`,
`tests/architecture/test_public_internal_boundary_guardrails.py` or
`tests/architecture/test_import_guard.py`. For review, give a concrete call
or import chain, the affected workflow and the smallest fix and test that
restore the intended boundary. Leave unrelated reorganizations out of scope.
