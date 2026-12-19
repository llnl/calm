# Bravais-pair qualification inputs

Unmodified fully occupied CIF fixtures from the [Crystallography Open
Database](https://www.crystallography.net/cod/) (CC0). Citation metadata
for the original studies is retained in each CIF. The files are vendored
so pytest does not depend on a database, network, or credentials.

| Local file | COD entry (revision) | Reported bulk lattice | Standardized cut in this test |
| --- | --- | --- | --- |
| si.cif | [9008566](https://www.crystallography.net/cod/9008566.html) (291735) | cF | (001), square |
| fe.cif | [9008536](https://www.crystallography.net/cod/9008536.html) (291735) | cI | (110), centered rectangular |
| rutile.cif | [9009083](https://www.crystallography.net/cod/9009083.html) (291735) | tP | (100), rectangular |
| brookite.cif | [9009087](https://www.crystallography.net/cod/9009087.html) (291735) | oP | (010), rectangular |
| black-p.cif | [9008572](https://www.crystallography.net/cod/9008572.html) (291735) | oC | (001), centered rectangular |
| quartz.cif | [5000035](https://www.crystallography.net/cod/5000035.html) (202022) | hP, trigonal | (001), hexagonal |
| corundum.cif | [1010914](https://www.crystallography.net/cod/1010914.html) (282053) | hR | (001) in hexagonal axes, hexagonal |
| li2co3.cif | [9008283](https://www.crystallography.net/cod/9008283.html) (291455) | mC | (010), oblique |
| zno.cif | [9008877](https://www.crystallography.net/cod/9008877.html) (291735) | hP, wurtzite | (001), near-hexagonal |
| albite.cif | [9001630](https://www.crystallography.net/cod/9001630.html) (291269) | aP, triclinic | imports; sampled cuts explicitly fail termination classification |

All files except albite are from the [Open Chemistry mirror snapshot](https://github.com/OpenChemistry/crystals/tree/7adea78a682c1fa793825c85e67de531005413ff).
Albite is from the [Granada COD mirror](https://qiserver.ugr.es/cod/9001630.cif).
The column for reported bulk lattice refers to the deposited model, which
need not equal the group detected at CALM's fixed tolerance. For example,
the rounded ZnO coordinates produce a lower symmetry at (10^{-5}) Å.
The test preserves those coordinates rather than moving atoms onto the
declared symmetry.

The crystal pairs are deliberately not limited to known epitaxial systems.
A permissive geometry-only strain cap exercises construction. Results
are not predictions of realizability. The CIF lane uses geometric
invariants and independently recomputes strain from the selected pair.
The separate synthetic lane knows the exact surface nets and enumerates
the small bounded search domains independently; it tests completeness
within those bounds without assuming CALM's candidate count.

Albite standardizes to a 26-atom primitive cell. The sampled cuts exhaust
CALM's current 96-step search for exact normal stacking repeat. This is a
known restriction exposed by a real crystal, not a valid empty match or
a reason to silently change Miller indices.
