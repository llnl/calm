# Geometry troubleshooting

Start with the smallest standalone reproduction. Preserve any project directory
that CALM rejects; legacy databases are unsupported and are not migrated.

| Symptom | Check | Continue with |
|---|---|---|
| A structure cannot be read | Confirm ASE supports its file format and inspect cell, coordinates, and periodic flags. | [Materials](../use/materials.md) |
| No surface matches the requested face | Inspect `SurfaceCollection` choices; specify Miller index, top/bottom face, and shift. | [Surfaces](../use/surfaces.md) |
| Empty or incomplete search | Compare `n_admitted` and `n_retained` on a completed search. For `IncompleteSearchError`, inspect the diagnostic before reducing the domain. | [Search limits and completion](../use/searches.md#diagnose-an-empty-or-incomplete-search) |
| A candidate is absent from CSV | Join selections by `occurrence_id` and confirm it belongs to the same search. | [Candidate comparison](../learn/compare-candidates.md) |
| Construction overlaps atoms | Inspect selected faces, `gap`, `periodic_gap`, and registry. Both contact separations are normal cell gaps; input surface vacuum is not part of the bicrystal. | [Build and refine](../use/build-refine.md) |

A geometric match or Pareto result is not a prediction of stable chemistry or
experimental preference. Legacy project databases are unsupported; rejection
does not migrate or change them.
