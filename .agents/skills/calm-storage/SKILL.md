---
name: calm-storage
description: Trace CALM project data through snapshots, codecs, occurrence identity, provenance, campaigns, datasets and checkpoint recovery. Use for persistence and P01–P08 data integrity work.
---

# Follow one saved result

Use repository-relative paths. Start with a small, explicitly disposable case.
Read `calm/project/snapshot_project.py` for dependency capture,
`calm/project/storage/codecs.py` for reconstruction and
`calm/project/storage/store.py` for transactional boundaries. For redesigned
behavior check S03–S07 and S10–S12 in `design/project-redesign.md`.

- Follow one candidate shared by two searches into a selected interface.
  Distinguish intrinsic scientific identity, immutable stored evidence,
  search occurrence, operation attempt and name revision. Check that different
  rankings survive sharing and no context is chosen silently.
- Exercise the relevant failure boundary. Examples include a conflicting
  name, missing dependency, interrupted write, stale selection, repeated import
  or incompatible calculator. Check what a fresh reader sees after failure.
- For changes to retrieval, close and reopen in a fresh process. Build a
  previously unselected occurrence after close. Check for hidden enumeration,
  full-population decoding, calculator construction and accidental writes.
- For campaigns, distinguish resume and deliberate repetition. Require exact
  reuse evidence. Compare dataset membership, splits and exports downstream.
  Batch workers in the redesign have no project database access.

Use `python engineering/qualification/agent_checks.py storage` or the
`campaign` or `dataset` suite when appropriate. State which behavior is
implemented, which is only proposed, and what data could be lost on failure.
Never open, migrate or repair an unrelated study as a test.
