# Private S04 finite-cut artifact proof

This directory is not a CALM Project, not a public API or a migration tool,
and not an assertion that arbitrary surfaces are now supported. It shows
how a built result can be inspected and checked without rerunning its
construction. DESIGN.md outlines additional requirements for later Project
integration. No published ScientificObject codecs or IDs change.

- finite_artifact.py validates one canonical hashed JSON envelope. Stored
  floating-point geometry is exact IEEE-754, including negative zero.
  Independent checks cover ordered membership, source atom/coset witnesses,
  affine strain, registry placement, and both ordered contacts. It keeps
  source-frame cell, signed indices in both input and standardized settings,
  proper slab rotation, raw oblique and embedded boundaries and cut bracket.
  All returned evidence is detached. Cells are stored in ASE row convention;
  integer/Cartesian maps act on column vectors.
- verify_replay_source only validates an explicit source path against the
  stored digest and returns the exact verified bytes (do not reopen from a
  potentially changed path), or a missing/changed/unreadable/too-large
  outcome. It does not parse or execute any replay. POSIX file opens cannot
  wait for a FIFO writer; both paths require regular files.
- pilot_bridge.py bridges the two archived experiments once. S04B source
  witnesses are recovered against its frozen Cartesian data in the bridge,
  not by the reader, which checks supplied witnesses forward. This is
  not a production importer or proof of raw-cut atom provenance. The
  reader validates signed source hkl against the recorded basis and rotation,
  but the standardized hkl, repeat count, and match key are advisory
  provenance. They remain syntactically checked, not semantically proven.
  The reader does not establish occupied gap endpoints from the original
  bulk, authenticate origin, classify termination families, or qualify
  cross-version replay. The stronger acceptance predicates in DESIGN.md
  belong to a later Project implementation.
- Fixtures include experimental result evidence with the COD CC0 inputs
  and an exact private v1 re-encoding of the unlike case. Scientific source
  references and independent parent-image qualification are in the S04B
  scientific experiment rather than this persistence sample.
- The Project SQLite capability marker and artifact encoding are unrelated.
  No v4 Project reader/writer is included.

Run from this folder with Python 3.11+ and NumPy:
    OPENBLAS_NUM_THREADS=1 python -m unittest -v
    python pilot_bridge.py unlike /tmp/calm-finite-new.json

The analytic unlike case in tests independently verifies nonzero strain and
a nontrivial integer map; it is separate from real low-albite/anorthite data.
