# S04A: one finite low-albite self-interface, not a public fallback

This isolated pilot demonstrates one calculation-free path from a private
S03 gap certificate to the real CALM geometry kernels, a viewer export,
and exact experimental replay. It does not register a new Surface or
interface identity, alter public classification, or change the Project schema.

## Frozen case and evidence

- Source: checked-in low-albite CIF from COD 9001630, exact SHA-256
  `ac35bfe7c2b1bae01a6f7f867ab3ee37ce18a1ba0ff063162973a279de0c6eff`.
- Signed conventional **(111)**, one complete oblique primitive step per side.
  The pilot accepts only its reviewed input CIF and name
  `albite-111-gap-10`: zero-based gap 10 of the frozen 26 S03 intervals,
  midpoint phase 0.28748, bottom Na and top Si. The name is local to
  this experiment and is not a versioned CALM termination ID.
- Both input slabs come from the same audited finite cut. The raw third
  row remains approximately (5.424312, 3.819217, 2.686782) Å in the source
  evidence, with the exact stored rational lateral advance and step metric.
  A short exact perpendicular closure is **not** established. The formal
  denominator of stored finite-precision advance data is evidence about
  that representation, not a proof of physical incommensurability.
- The standard finite-cut helper provides explicit no-shear boundary
  re-embedding with 2 Å of extra normal space per side. This changes a
  periodic image boundary, not Cartesian geometry: runtime checks retain
  the site order, in-plane cell, and coordinates up to one rigid z
  translation and lateral lattice images. The source third row is
  preserved in the lossless experimental snapshot; the finite boundary
  and composite third rows are normal by explicit construction. No
  implicit physical shear or molecular reassembly is performed.
- The unmodified `search_primitive_match_classes` kernel searches one
  primitive in-plane cell with 4% maximum absolute principal Hencky strain
  and identity-only surface symmetry. Two coupled correspondences are
  admitted; the one with identity integer maps **and equal rotations on
  both sides** is selected by predicate, **not** by rank or index.
  The unmodified strain and interface build kernels consume that recipe.
  This explicit self-match is an algebraic control, not heterogeneous or
  energetic validation. An exploratory screen of the existing unlike
  Bravais fixtures at seven low-index planes and up to index 2 did not
  yield a demonstrated match under a 6% limit; no forced counterpart is
  included and the screen is not an exhaustive materials search.
- Registry is (1/4, 1/8) in composite in-plane fractional coordinates.
  Ordered **A.top → B.bottom** realizes 1.7 Å between the extreme planes,
  while **B.top → A.bottom in the next cell** realizes 3.3 Å. Both are
  Si→Na and retain their ordered site indices despite identical chemistry.
  Each finite block contains 26 atoms over about 2.64519044 Å, so the
  composite contains 52 atoms and its repeat is about 10.29038088 Å.
  These are geometric gap measurements, not bond lengths or energies.

## Experimental replay

`oblique-pilot.json` is a versioned, canonical, lossless floating-point
record for this experiment only. It records the original CIF bytes,
signed Miller frame, exact cut, family evidence, raw oblique and finite
boundary structures, accepted correspondence and affine maps, atom-side
indices, two ordered contacts, export digest and dependency versions.
`interface.extxyz` is the ASE viewer artifact, including per-atom side
labels; it is not the lossless source when ASE formats positions for export.

Reopening on the recorded numerical environment reruns the single known
case from the embedded audited source and requires both files to be
byte-for-byte identical to the regenerated evidence. Altered contacts,
CIF, unsupported versions, unexpected fields and changed viewer bytes
cannot be blessed by replacing a checksum. This is deterministic
fresh-process verification on this environment, not a guarantee of
byte-identical replay on different systems or BLAS builds. This folder
is not a CALM Project, is not a migration source, and must not be renamed
or imported as one.

For a development checkout containing the patches:

```sh
python - <<'PY'
from pathlib import Path
from calm.interface._oblique_pilot import _run_pilot, _save_pilot

root = Path("tests/fixtures/material/bravais")
_save_pilot(Path("oblique-preview"), _run_pilot((root / "albite.cif").read_bytes()))
PY
python - <<'PY'
from pathlib import Path
from calm.interface._oblique_pilot import _reopen_pilot

_reopen_pilot(Path("oblique-preview"))
print("Experimental snapshot and viewer export verified")
PY
```

## Verified scope and remaining blockers

Independent Cartesian parent-image clipping verifies the oblique source
atoms, the finite boundary, and both assembled blocks after registry,
including side order, gaps, output, and unchanged source geometry.
Tests check an actual fresh-process replay and corruption refusals.

The current public search requires `termination_identity_version == 2`.
The slab record contract likewise requires version 2 and snapshots
bind termination metadata to content IDs. Fabricating these values,
accepting a new version silently, or bypassing the tilted-input validator
would falsely say the pilot has public storage support. This pilot
does not do any of those things. The same albite input still raises the
existing public stacking-order error; a read-only public Project open
rejects the experimental folder without changing it.

Still required before public consideration: a separately reviewed
termination-ID policy, a declared broader qualification domain and
heterogeneous control, snapshot codec/version decisions and exact replay
criteria across supported platforms. No public or release decision is made.
