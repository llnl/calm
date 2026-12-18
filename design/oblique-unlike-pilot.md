# S04B: heterogeneous finite-cut evidence for albite and anorthite

This is an experimental geometry-and-replay case, not a public Surface,
Interface, or Project record. The production termination classifiers and
public Project behavior are unchanged.

## Select the two surfaces before the search

Use the S04A low-albite gap 10, with phase 0.28748 and occupied-plane
bracket [0.27974, 0.29522]. Its signed (111) refers to CALM's standardized
cell. The *same signed Cartesian plane* in the as-deposited C-centered
COD 9001630 cell is (201). Treating the raw CIF as the standardized cell
would accidentally change the cut.

Ordered anorthite COD 1000034 (Wainwright and Starkey, 1971,
*Zeitschrift für Kristallographie* 133, 75–84) has a related feldspar
geometry with a nearly doubled as-deposited c axis. The candidate
counterpart is raw (101), obtained from (202) after doubling the albite
c-index and removing the common factor. In this CALM environment its
signed standardized indices are (-1, 0, -2). Verify both signed normals
in Cartesian coordinates before building. The exact fully occupied
coordinate fixture is COD revision 130149, vendored unmodified from the
[Granada mirror](https://qiserver.ugr.es/cod/1000034.cif), SHA-256
`1ee0860a9584f93928755619478339b8d6e361957f54a6ca69ff86903180ae14`.
Attribution and public-domain statement remain inside the original file.

As an independent approximate lattice screen, compare in-plane
vectors (a−2c, b) in albite and (a−c, b) in anorthite. These are an
index-two net for centered albite and a primitive net for anorthite.
Direct generalized metric eigendecomposition gives principal full
log-strain mismatch about −2.190923% and +2.116208%, within the
predeclared 4% cap. The CALM search is limited to indices up to two,
250 atoms and identity-only point symmetry. It admits two proper
correspondences; the experiment freezes the signed correspondence
key and does not choose a row by rank. Equal strain partition leaves
at most about 1.0955% absolute principal log strain on either side.

For anorthite, use the midpoint 0.2242 of the occupied-plane interval
[0.1891, 0.2593] enclosing quarter phase. This is a named geometric
rule, not a certified v2 termination or a claim of favorable cleavage.
The raw selected repeats on both sides are oblique; finite vacuum
boundaries are re-embedded without straining either source motif.
Anorthite's 104-site decorated cell is not replaced by a half-cell
or an averaged solid solution.

## Verify both contacts and the inputs

The geometry has 52 albite and 104 anorthite sites. The ordered
A.top → B.bottom contact separates two Si sites from an O plane by
1.7 Å. The periodic B.top → A.bottom contact separates an O site
from two Na sites by 3.3 Å. The height is about 12.676406678 Å, and B's
relative registry is (1/4, 1/8) in the final cell. Distances here are
normal separations of extreme planes, not specific pair distances,
relaxed geometries, or interfacial energies.

The tests independently enumerate parent-cell images in a Cartesian
half-open prism in each original CIF setting. They compare the
source motifs and both deformed, placed blocks using
species-preserving bijections modulo the shared in-plane lattice.
An independent eigensolve checks raw mismatch, both principal
strain partitions and shared area. A fresh process reproduces
the snapshot and viewer bytes; changed source or viewer is refused.

Run from the S04A experimental checkout, with this incremental patch
applied and the standard CALM science dependencies installed:

```sh
python -m design.s04b_unlike_pilot preview
python -m design.s04b_unlike_pilot preview --reopen
python -m pytest -q tests/public/test_oblique_unlike_pilot.py
```

The JSON captures source coordinates, original and standardized Miller
indices, cuts, oblique and re-embedded slabs, match/deformation inputs,
and the assembled periodic interface. The accompanying extxyz is a
rounded viewer export with explicit per-atom A/B labels. This exact replay
test covers the recorded numerical environment only; it does not
define future cross-platform serialization. Nothing here changes
existing v2 identity, validates arbitrary heterogeneous combinations,
or qualifies a release.
