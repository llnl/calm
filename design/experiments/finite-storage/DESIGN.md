# S04 persistence decision and S05 handoff (design only)

Reviewed `e4a6e2f` public snapshot implementation and private S04A albite code.
This is a narrow proposal for explicit finite cuts and **built, unrelaxed**
coherent geometry. It neither specifies an automatic fallback nor approves
termination classification, surface equivalence, bond repair, energetics,
campaigns, or a release. Construction can succeed without identifying a public
termination family. Conversely, unresolved classification and failed or capped
matching have no “no matches” interpretation.

## Compatibility decision

1. Use a strict privately versioned finite artifact graph first (the S04A JSON
   is development evidence, **not** its migration source); the same payload
   codecs can be used within a later CALM Project. A mixed finite/v2 interface
   may bind a classified legacy Surface on one side by the exact existing
   snapshot dependency (see below). Otherwise both sides use finite-cut nodes.
2. No changes to old source payloads, semantic IDs, `Surface._from_generated`,
   `search_interfaces`, compact search representation, or round-trip bytes.
   There are four independent versions: SQLite project schema/capability,
   snapshot wire codec, finite science contract, and replay algorithm/environment.
   Maintain the global wire `CODEC_VERSION=1` and `snapshot:v1:` fingerprints;
   add distinct finite kinds and v1 scientific ID prefixes. Do not set
   `termination_identity_version=2` on new artifacts or treat gap ordinals
   as stable scientific identifiers. A file checksum is integrity, not proof.
3. A geometry and a recipe must be distinct records. A new Project reader
   continues to open old v3 Projects read-only/read-write and tests unchanged
   fingerprints; create a **new** separately identified finite-capable Project
   only if needed after private codec qualification. Opt-in marker example:
   `calm.snapshot_project.v4` for new finite-capable stores, no in-place v3
   upgrade. Older supported v3 readers contain both immutable preflight and
   live schema-pinned checks; verify genuine old reader refusal in a process
   before enabling writes. Merely adding new snapshot kinds behind v3 is
   insufficient: old `_check_supported_records` only rejects specific known
   campaign/dataset records, not arbitrary kinds. Never shoehorn a finite
   capability into those kinds. Do not change the default Project marker
   merely to support this experiment. Move/copy flows are separate user
   operations; no automatic migration, fallback, or v3->v4 rewrite.
4. Store graph serializes validated typed values only. Borrow safe float-array
   layout, shape and resource controls via a new strict decoder adjacent to
   `calm/project/storage/_wire.py`, without changing the legacy decoder:
   `_decode_array` currently coerces strings/bools into float and its shape
   equality permits bool/int aliasing. A finite-specific decoder checks JSON
   token type before coercion and caps dimensions/product/decoded bytes
   before allocating. Cap per-node arrays, file/attachment bytes, edge count,
   and integer bit length; refuse signed denominators/non-reduced fractions
   and duplicate keys. For rational projected phases/advances use versioned,
   bounded, reduced pairs of decimal strings `[numerator,denominator]` with
   positive denominator, not float JSON or int64. Finite floating-point
   geometry uses little-endian f64 and exact original values; define exact
   signed-zero policy and test canonical save/load explicitly. Cell and PBC
   cannot be inferred from export.

## Minimum graph

Existing Material snapshot owns exact input and standardized parent geometry
and source role. A selected finite-cut artifact owns only the evaluated physical
boundary and its evidence; a stored recipe owns selected occurrence and settings;
a built result owns result geometry. No duplicate input/result arrays in hashes:
digest an explicit domain envelope containing the needed frozen references and
semantic values. Separately record advisory original source locator/checksum as
provenance, not as binding by filename. Distinct user names and different
provenance/attempts are not intrinsically different scientific structures.
Use exact ordered leaf roles, checked graph edges and type dispatch; never infer
A/B from alphabetical source names, search rank or atom order.

| Kind / scientific ID prefix | Ordered frozen dependencies | Required scientific/evidence fields |
|---|---|---|
| `finite_cut` / `science:finite_cut:v1:` | one `material` at 0 | Input frame convention and signed requested/primitive Miller indices; proper Cartesian slab rotation and source-to-oriented integer transforms/frame reference; construction rule/size as explicit whole steps, phases and requested padding; lower/upper plane gap brackets, cyclic seam branch and canonical phase for both ends (or exact derive upper from lower and steps under a named algorithm); signed raw oblique third vector with exact lateral advance and normal step/squared metric from a frozen representation; lateral lattice basis plus tag for its convention; explicit status `not_established` for short perpendicular closure (if carried, exact order of stored representation is not physical order); boundary re-embedding transform and normal padding/PBC; exact finite structure with site index to parent site and integer image witness, wrap shifts as needed to reconstruct; side-labeled bottom/top outer plane indices, element counts, and verified normal spans. Separate optional family evidence with its own scheme, tolerance, declared operations, and completeness flag. No classification needed to assert physical geometry; do not save unqualified geometries. |
| `finite_interface_recipe` / `science:finite_interface_recipe:v1:` | `surface_a` and `surface_b`, each at 0, each explicit finite cut or a frozen existing `surface` | Exact ordered source scientific IDs and kind tags; matching kernel+policy versions and effective search settings/units; bounded completion status, scope and selected pair key/ordered exact witnessed correspondences; per-side integer map on stated basis, gauge/proper rotation and canonical map witnesses; admissibility values incl. configured max absolute principal Hencky strain and explicitly which quantity was tested. Search occurrence ID/ordinal if from saved audited population; do not represent standalone occurrence as fully enumerated inventory. No reference to rank alone. |
| `finite_interface` / `science:finite_interface:v1:` | `recipe`, `surface_a`, `surface_b` at 0; same exact content edges as recipe, not merely same science ID | Build policy version; alpha, exact maps/rotations from recipe by reference, coherent common in-plane basis and affine maps with finite strain (signed principal values per side, radians if angle reported, units/conventions); canonical composite fractional registry, two positive Å gaps A→B and B→A; exact ordered result ASE numbers/cell rows/positions Å/PBC; complementary A/B atom membership, ordered face/site IDs, image shift (0/+1), per-contact extreme planes and measured gap; explicit `built` stage. Runtime/version and artifact export hashes live in a distinct provenance/manifest section and do not change intrinsic geometry. |

Inspect serialized schemas as exact per-version field sets, domain-separate IDs
from storage hashes, canonicalize fractions and leaf frames, recompute geometry
scientific envelopes on load, and reject adversarially rehashed but contradictory
payloads. Minimum semantic checks: proper orientation, reciprocal signed normal
agreement, same species and atom-count source image ownership, no open-plane
duplicate sites, lateral wrapping plus rigid-z translation only at finite
boundary conversion (never full-cell shear), non-singular integer maps and
handedness, common lateral lattice closure using stored affine maps,
determinant-scaled per-side composition, ordered disjoint complete membership,
well-defined 3-D periodic repeat, and A.top->B.bottom vs B.top->A.bottom(+c)
contacts with independently measured normal distances and resolved site sets.
Define numerical tolerances from physical scale/algorithm before certification;
do not use JSON equality for derived floating calculations across platforms.
A/B being identical chemistry must not relax checks on side or face order.
If a narrow domain cannot validate a condition, refuse to produce that record.

## Inspection, provenance verification, replay, and exports

- **Inspect** validates immutable bytes, reachable dependency/typed/scientific
  evidence and identity without calling CIF parser, symmetry/classifier,
  search, builder, calculators or network, opening external files, or writing.
  A fresh process can load/render/export using stored geometry after moving the
  folder or deleting the original CIF. If the required frozen Material node
  itself is missing/corrupt, fail closed instead of opening a degraded result.
- **Verify source** optionally checks a user-explicit path; statuses verified,
  unavailable, missing, digest mismatch, or unverified. A changed external CIF
  does not change a prior result. No substitution by basename, no automatic
  omission of partial occupancy and no fallback to stale geometry. A new CIF
  means new Material and explicit new execution.
- **Replay** performs a deliberate new operation using frozen Material state,
  declared geometry algorithms and exact selected recipe, not
  rank-based reselection. It is not required merely to inspect. Even with
  source bytes retained, matching source checksum does not validate parsing
  changes. Recorded algorithm + qualified numerical/software identity earns
  an exact replay test; other environments may compare predeclared tolerances
  and invariants, reported as numerical agreement or mismatch, never
  overwriting old data or blessing a new recipe by updating a hash. Invalid
  or unsupported replay algorithms return typed unsupported/unverified.
- **Export** extxyz/POSCAR etc. is derived viewer data, not a canonical state.
  Export paths/format/checksum are optional evidence. Missing/changed export
  should impact only export verification; it should not prevent stored state
  inspection, nor assert successful replay. No cloud interaction is implied.

## Implementable gates, one commit per accepted stage

1. Keep existing named S04A as self control; pin a compatible real unlike
   ordered example with strain cap set before screening, independent Cartesian
   site membership + signed orientation + strain and both contacts, and
   explicit rejection edge case. Freeze source checksums/licensing. No claim
   that every (hkl) or Bravais pair is supported.
2. In a disposable/private artifact root implement value codecs and write/read
   atomic single artifact, using new modules and immutable copies. Use existing
   scientific constructors/operators only as geometry oracles after validating
   domain; allow standalone use without SQL or a Project. Cross-check legacy
   graph goldens and install/run docs only after grammar gate. A successful
   private artifact is not proof of public Project support.
3. If approved, bind explicit new kinds with `SnapshotProject._closure`
   and `storage/codecs.py:decode_stored_record` via the capability-gated
   store; write dependency closure + name atomically through
   `SnapshotStore.write_snapshot_graph`. No compact search or selection
   integration, bulk migration, or generic orchestration in first pass.
   Read-only open/no-write test prior to announcing support.
4. S05 docs only as feature becomes available: `docs/understand/surface-models.md`
   for construction vs v2 classification; `docs/reference/units-conventions.md`
   for raw oblique versus finite embedding, signed normals and ordered
   contacts; `docs/use/surfaces.md` for a qualified selected cut route;
   `docs/use/projects.md` for save/inspect, verify/replay, versions and missing
   paths; `docs/reference/troubleshooting-geometry.md` explain long-repeat
   errors and even valid cuts having no short demonstrated perpendicular repeat.
   Small static top/side pair: layers backed by offset parent periods, then
   exact same atom coordinates with a new normal boundary; contact arrows
   should name opposite neighbors, no animation or inferred model accuracy.
   Unreleased/private experiment goes in `design/`, never public API docs.

## Qualification matrix

- Golden public v2 Material->Surface->candidate->Interface including named
  load, exact occurrence membership, final atom/order/maps/IDs, same snapshot
  bytes pre/post on same environment. Demonstrate old checkout refuses
  capability-marked Projects without modifying DB or adding sidecars; new
  checkout still opens v3 and emits same bytes for compatible old records.
- Both real S04A and unlike control: standalone and read-only fresh process
  reopen (monkeypatch search, CIF reader, builder, calculator to fail);
  exact sorted node payloads and cell/array bits, inspect/export through
  per-node cycle-free closure. Same inputs in swapped order verify ordered
  IDs and truly swapped contacts, not just equal numeric gaps; test migrated
  physical path is not a requirement.
- Negative envelopes: unknown kind/schema/science version, extra/missing
  fields, duplicated keys, mistyped JSON and shape, nonfinite, 64-bit and
  large-rational edge, swapped edges or valid hashes for wrong source,
  bad Miller normal, non-orthonormal maps, wrong determinant/atoms and
  translated-around-the-interface contact endpoints. Include recomputed
  content hash after tampering (hash catches transport, validator catches
  semantics).
- Dependency closure: absent Material, snapshot cycles, interrupted
  transaction and immutable name conflict, parallel read of committed
  state, aliasing names, refusal before creating outputs, persistence
  exceptions identify the affected role without leaking full paths or file
  contents. Test fresh-process integrity and current exact occurrence policy.
- Evidence states: external CIF removed/changed/renamed, export removed or
  changed, missing runtime or defunct algorithm, real same-environment exact
  explicit replay, distinct architecture numerical status, saved result
  remains readable. Finite vs legacy on each side at least once.
- Efficiency: inspect one named result in O(reachable dependency bytes +
  atoms) not O(search population or all project runs); complexity of per-atom
  edge and validation, bounded decoding and no repeated fixture loading.
  Last gate: full appropriate suite and strict MkDocs, record command,
  tool versions, known environment-dependent goldens, no replaced fixtures.

## Evidence added during S04B

The unchanged public baseline c279b65, with real calm.open_project and a
disposable valid-layout SQLite file whose marker was changed to v4, rejected
both read-only and read-write opens before changing DB bytes or creating
sidecars. This supports the gating choice; it is not a test of a real v4
reader/writer. The separate private artifact proof now covers the real
low-albite/anorthite pair as well as the S04A algebraic control.
