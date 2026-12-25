# Returned objects and supporting types

Scientific results come from their owning operations; their constructors are not part of the normal workflow.
Use `to_rows()`
for detached values and `write_table()` where supported.

## `BulkOptimizationResult` { #bulkoptimizationresult }

Import: `calm.BulkOptimizationResult`. Report bulk optimization outcome, terminal geometry, and stopping evidence.

**Key attributes:** `input_material`, `material`, `terminal_atoms`, `converged`, `settings`, `calculator`, `final_energy_eV`, `n_steps`, `max_atomic_force_eV_per_A`, `max_optimizer_residual`, `termination_reason`, `geometry_transition`, `terminal_stress_eV_per_A3`, `optimizer_reported_converged`, `status`, `retained`

**Public operations**

- `require_converged() -> Material`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`

## `Surface` { #surface }

Import: `calm.Surface`. A realized, detached finite slab derived from one bulk ``Material``.

**Key attributes:** `scientific_id`, `material`, `miller`, `generation`

**Public operations**

- `to_ase() -> Atoms`
- `characterize() -> dict[str, Any]`
- `diagnose_molecular_cut(*, source: Atoms, groups: Mapping[str, Sequence[tuple[int, int, tuple[int, int, int]]]], include_poscar_indices: bool = False) -> dict[str, Any]`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`

## `SurfaceCollection` { #surfacecollection }

Import: `calm.SurfaceCollection`. Small immutable ordered result sequence from surface generation.

**Public operations**

- `one(*, termination_top: str | None = None, termination_bottom: str | None = None, termination_shift: int | None = None) -> Surface`
- `where(*, material: Material | str | None = None, miller: tuple[int, int, int] | None = None, termination_top: str | None = None, termination_bottom: str | None = None, termination_shift: int | None = None) -> SurfaceCollection`
- `characterize() -> list[dict[str, Any]]`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`

`one` returns the unique matching slab. No match raises `LookupError`.
Multiple matches raise `calm.AmbiguousSelectionError`. Check both faces and the shift.

## `OrientationSweep` { #orientationsweep }

Import: `calm.OrientationSweep`. Inspect ordered pair outcomes and compare retained matches across orientations.

**Key attributes:** `searches`, `reused_pairs`

**Public operations**

- `summary() -> str`
- `to_rows() -> list[dict[str, Any]]`
- `candidates(pairs: Selector = None) -> CandidateCollection`
- `pareto(pairs: Selector = None) -> CandidateCollection`
- `require_complete() -> OrientationSweep`
- `plot(pairs: Selector = None, *, ax: Any = None, style: Any = None) -> Plot`

Pass one ordered pair of Miller triples, a list of pairs or omit the
selector for all pairs. `plot()` marks the front among retained matches.
`pareto()` requires complete, untruncated results for every selected pair.
Save completed searches individually through `searches`.

## `InterfaceSearchResult` { #interfacesearchresult }

Import: `calm.InterfaceSearchResult`. Immutable result of one completed standalone interface search.

**Key attributes:** `scientific_id`, `candidates`, `requested_settings`, `settings`, `complete`, `truncated`, `n_admitted`, `n_retained`, `best`, `pareto`

**Public operations**

- `by_occurrence_id(occurrence_id: str) -> InterfaceCandidate`
- `top(n: int = 1, *, by: str = 'score', include_ties: bool = False) -> CandidateCollection`
- `where(**filters: Any) -> CandidateCollection`
- `to_rows() -> list[dict[str, Any]]`
- `write_table(path: str, *, overwrite: bool = False) -> None`
- `require_complete() -> InterfaceSearchResult`
- `require_best() -> InterfaceCandidate`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`
- `enumeration_summary() -> dict[str, int]`

`n_admitted` counts distinct matches within the bounds. `n_retained`
counts the ranked matches returned. A retention cap can set `truncated`
while `complete` remains true. `best` is `None` if nothing was retained.
`pareto` returns retained members of the full admitted front.

## `InterfaceCandidate` { #interfacecandidate }

Import: `calm.InterfaceCandidate`. Immutable scientific view of one exact coupled correspondence.

**Key attributes:** `scientific_id`, `occurrence_id`, `origin`, `n_atoms`, `n_atoms_estimate`, `buildable`

**Public operations**

- `build(*, settings: Any = None, **controls: Any)`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`

`n_atoms` is the exact count for the prepared slabs and integer repeats.
The alias `n_atoms_estimate` remains the default table and dictionary key.

`build` returns an unrelaxed periodic `Interface` for this exact
`occurrence_id`. Supply [BuildSettings](inputs-settings.md#buildsettings)
or individual controls. Mixing them raises `TypeError`. An unbuildable
candidate raises `calm.UnsupportedOperationError`.

## `CandidateCollection` { #candidatecollection }

Import: `calm.CandidateCollection`. Small ordered finite candidate sequence for initial matching results.

**Public operations**

- `where(**filters: Any) -> CandidateCollection`
- `one(**filters: Any) -> InterfaceCandidate`
- `top(n: int = 1, *, by: str = 'score', include_ties: bool = False) -> CandidateCollection`
- `pareto(*, scope: Literal['search', 'collection']) -> CandidateCollection`
- `to_rows() -> list[dict[str, Any]]`
- `write_table(path: str, *, overwrite: bool = False) -> None`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`

`pareto(scope="search")` keeps members of the original admitted
front and requires evidence from one search. `scope="collection"`
recomputes dominance on just the supplied matches. A filter on
`max_principal_strain` here applies only to the current collection.
An invalid scope or missing search evidence for a nonempty search-scope
selection raises `ValueError`.

## `Interface` { #interface }

Import: `calm.Interface`. Immutable atomistic interface state from one exact candidate recipe.

**Key attributes:** `scientific_id`, `stage`, `history`, `candidate`, `area_A2`

**Public operations**

- `to_ase()`
- `characterize() -> dict[str, Any]`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`

`to_ase()` returns an ASE `Atoms` copy with cell vectors as rows.
`area_A2` measures one contact. `gap` and `periodic_gap` are initial
normal separations in Å. Inspect the coordinates for relaxed distances.

## `StrainPartitionScan` { #strainpartitionscan }

Import: `calm.StrainPartitionScan`. Store ordered standalone strain-partition samples, including sampled states, failures, effective settings, and deterministic best-state selection.

**Key attributes:** `source_interface`, `settings`, `points`, `best_point`, `best_interface`, `calculator`, `status`, `convention`, `objective`, `samples`

**Public operations**

- `require_best_interface() -> Interface`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`
- `to_rows() -> list[dict[str, Any]]`
- `require_source(interface: Interface, *, settings: StrainPartitionSettings | None = None, calculator_uid: str | None = None) -> StrainPartitionScan`

## `RegistrySearchResult` { #registrysearchresult }

Import: `calm.RegistrySearchResult`. Store standalone registry-search samples, objective evidence, effective seed, and selected interface.

**Key attributes:** `source_interface`, `settings`, `requested_seed`, `effective_seed`, `seed_base_policy`, `declaration_id`, `operation_id`, `calculator`, `samples`, `best_point`, `best_interface`, `best_translation`, `status`, `n_accepted`, `trace`, `score_trace`, `proposal_trace`, `objective`, `objective_units`, `protocol`

**Public operations**

- `to_rows() -> list[dict[str, Any]]`
- `write_table(path: str | Path, *, overwrite: bool = False) -> Path`
- `require_source(interface: Interface, *, settings: RegistrySettings | None = None, calculator_uid: str | None = None) -> RegistrySearchResult`
- `require_best_interface() -> Interface`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`

## `RelaxationResult` { #relaxationresult }

Import: `calm.RelaxationResult`. Store terminal or converged interface geometry with optimizer evidence.

**Key attributes:** `input_interface`, `interface`, `terminal_interface`, `converged`, `settings`, `calculator_evidence`, `n_steps`, `max_force_eV_per_A`, `optimizer_residual_eV_per_A`, `optimizer_reported_converged`, `termination_reason`, `constraints`, `status`, `optimizer_protocol`, `retained`

**Public operations**

- `require_source(interface: Interface, *, settings: RelaxSettings | None = None, calculator_uid: str | None = None) -> RelaxationResult`
- `require_converged() -> Interface`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`

## `EnergyResult` { #energyresult }

Import: `calm.EnergyResult`. Associate a raw total potential energy with one exact interface state.

**Key attributes:** `interface`, `total_energy_eV`, `settings`, `calculator_evidence`, `status`, `retained`

**Public operations**

- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`
- `require_source(interface: Interface, *, settings: EnergySettings | None = None, calculator_uid: str | None = None) -> EnergyResult`

## `StrainedBulkReference` { #strainedbulkreference }

Import: `calm.StrainedBulkReference`. A calculated or manually declared strained-bulk reference with exact deformation and formula-unit evidence.

**Key attributes:** `side`, `total_energy_eV`, `energy_eV_per_formula_unit`, `n_formula_units`, `reference_formula_units`, `reduced_composition`, `deformation_gradient_conventional`, `deformation_evidence`, `structure_fingerprint`, `calculator_evidence`, `atoms`

`total_energy_eV` is the energy of the reference cell in `atoms`. It equals
`reference_formula_units * energy_eV_per_formula_unit`. The contribution
subtracted for the target slab is `n_formula_units * energy_eV_per_formula_unit`.
The two-contact normalization applies to the resulting excess. A saved manual
record that substitutes the slab contribution for the reference-cell total
fails validation. Recreate it from the original typed declaration under a
fresh name. Loading never rewrites the stored evidence.

## `SurfaceReference` { #surfacereference }

Import: `calm.SurfaceReference`. Store an isolated surface-reference slab, total energy, effective vacuum cell, and optional relaxation evidence.

**Key attributes:** `side`, `total_energy_eV`, `structure_fingerprint`, `calculator_evidence`, `vacuum_padding_A`, `cell_height_A`, `relaxation_settings`, `convergence_evidence`, `atoms`

## `ReferenceEnergySet` { #referenceenergyset }

Import: `calm.ReferenceEnergySet`. Bind calculated bulk or isolated-surface references to one exact interface and convention.

**Key attributes:** `interface`, `target_interface_id`, `convention`, `references`, `calculator_evidence`, `compatibility`, `origin`, `status`, `reference_a`, `reference_b`

**Public operations**

- `require_source(relaxation: RelaxationResult, *, convention: EnergyConvention, calculator_uid: str, reference_vacuum: float | None = None, surface_relaxation: RelaxSettings | None = None) -> ReferenceEnergySet`

## `InterfacialEnergyResult` { #interfacialenergyresult }

Import: `calm.InterfacialEnergyResult`. Report convention-bound interface excess, normalization, and units.

**Key attributes:** `energy`, `references`, `convention`, `quantity`, `numerator_eV`, `normalization_area_A2`, `n_interfaces`, `denominator_A2`, `value_eV_per_A2`, `value_J_per_m2`, `components`

**Public operations**

- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`

## `ManualReferenceEvidence` { #types-manualreferenceevidence }

Import: `calm.types.ManualReferenceEvidence`. Typed structure, state, and calculation evidence for manual values.

**Public operations**

- `from_ase(raw: Any, *, convention: EnergyConvention, reference_atoms: tuple[Any, Any], calculator_uid: str, vacuum_padding_A: tuple[float, float] | None = None, interface_formula_units: tuple[int, int] | None = None, reference_formula_units: tuple[int, int] | None = None, deformation_gradients: tuple[Any, Any] | None = None, source_formula_counts: tuple[Mapping[int, int], Mapping[int, int]] | None = None, interface_relaxation: Mapping[str, Any] | None = None, surface_relaxations: tuple[Mapping[str, Any], Mapping[str, Any]] | None = None, initial_reference_atoms: tuple[Any, Any] | None = None, target_structure_fingerprint: str | None = None, reference_geometry_fingerprints: tuple[str, str] | None = None) -> ManualReferenceEvidence`

| Fields or access paths | Meaning and availability |
| --- | --- |
| `target_interface_id, target_structure_fingerprint, normal_contact_convention, area_A2` | Exact target binding, periodic contact convention and actual area in Å². |
| `calculator_uid, calculator_status, reference_kind` | Identified calculator and strained-bulk, unrelaxed-isolated-surface or relaxed-isolated-surface evidence family. |
| `reference_atoms, reference_geometry_fingerprints` | Ordered A/B ASE geometries and matching fingerprints. Coordinates are in Å; the optional constructor default for fingerprints does not waive their validation. |
| `vacuum_padding_A` | Ordered per-side surface padding in Å; unused for bulk references. |
| `interface_formula_units, reference_formula_units, source_formula_counts, deformation_gradients` | Bulk-specific A/B counts, atomic-number composition maps and dimensionless deformation tensors. Not required for surface references. |
| `interface_relaxation, surface_relaxations` | Target and optional ordered A/B convergence/geometry records, required for manual adhesion; not proof of independently calculated energies. |

Manual declarations are not independently verified energies. Numerical reference energies are separate ReferenceEnergySettings fields; evidence cannot be reused for a different target.

## `LineageSummary` { #types-lineagesummary }

Import: `calm.types.LineageSummary`. Detached summary of the actual stored dependency nodes and edges.

**Key attributes:** `root_content_id`, `nodes`, `edges`

**Public operations**

- `to_rows() -> tuple[dict[str, Any], ...]`

| Fields or access paths | Meaning and availability |
| --- | --- |
| `root_content_id, nodes, edges` | Snapshot root ID and recorded dependency nodes/edges, not an inferred provenance graph. |

## `StrainSample` { #types-strainsample }

Import: `calm.types.StrainSample`. One sampled interface and its raw-energy or reference-derived objective.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `alpha, interface, scientific_state, status, failure` | Construction partition coordinate, realized Interface or None, sampled strain evidence and status; failure describes an unsuccessful evaluation. |
| `total_energy_eV, area_A2, objective_value, objective_units` | Raw eV, actual Å², and objective in eV/Å² when evaluated; unavailable values are None. |
| `references, interfacial_energy` | Optional exact reference set and derived result for a reference-backed sample. |

A finite sampled minimum is not a global optimum. Failed samples may retain some validated evidence.

## `RegistryProposal` { #types-registryproposal }

Import: `calm.types.RegistryProposal`. Standalone registry trace entry for the exact evaluated translation.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `proposal, step, accepted` | Proposed move, step number and acceptance decision. Read the original random draws and state on proposal. |
| `evaluated_translation, proposed_translation, raw_proposed_translation` | Canonical scored fractional translation (also exposed as proposed_translation) and unquantized proposal; two dimensionless fractional components. |
| `evaluated_score, evaluation_status, sample` | Evaluated objective in eV/Å² and status; sample retains the realized interface, energy in eV, area in Å², and failure message as available. |
| `current_translation, raw_current_translation, best_translation, state_translation` | Realized and raw chain positions and realized best/current states, all fractional. |

Each RegistryProposal records one attempted move. A failed evaluation has an infinite score. Check the sample for its diagnostic and any finite objective. The lowest sampled energy does not establish a global minimum.

## `ReferenceCapability` { #types-referencecapability }

Import: `calm.types.ReferenceCapability`. Typed support contract for one thermodynamic reference formula.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `formula, quantity, calculated_reference_mode, reference_kinds` | Formula identifier, derived quantity and calculated support mode with the supported reference kinds. |
| `manual_reference_fields, requirements, limitations` | Required explicit reference settings and applicability constraints. |
| `calculated_references_supported, manual_references_required` | Boolean capability queries derived from the mode. |

This describes workflow support, not scientific eligibility of a particular target or calculator.

## `SurfaceGenerationEvidence` { #types-surfacegenerationevidence }

Import: `calm.types.SurfaceGenerationEvidence`. Mapping annotation for evidence provided by the owning scientific object.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `Surface.generation` | Detached mapping. size_mode distinguishes layers from thickness; requested_layers and target_thickness_A are alternative requests (the unused value is None). layers is the realized repeat count; thickness_A is the realized normal span in Å. |
| `requested_vacuum_per_side_A, total_vacuum_A` | Added padding per side (default 0 Å) and realized gap between periodic images in Å. The latter can include natural interlayer spacing. |
| `construction` | Derived cut and sizing evidence, also included in optional POSCAR metadata. sizing_rule identifies exact_layers or minimum_cartesian_atom_span. cut_fractional locates the cut within a stacking step. termination_shift selects the registered cut. |
| `construction.parent_normal_repeat_order, parent_translation_primitive` | Shortest exact normal repeat in steps and its integer translation in the stored primitive basis. For a rounded metric the exact order can be large. |
| `construction.parent_phase_steps, parent_bulk_closes` | Remainder of layers divided by the parent repeat order, and whether it is zero. These describe the parent lattice before any physical deformation. |
| `construction.F_construction_slab, sheared_repeat_layers` | Dimensionless 3×3 gradient on Cartesian columns in the original slab frame before matching (identity for an undeformed cut). The derivative repeat count is None without construction shear. |
| `surface_symmetry, requested_miller` | Symmetry mode, policy/version and tolerances; requested_miller is present when different from the realized Miller tuple. Position and stacking tolerances suffixed _frac are fractional. |
| `Surface.transforms, Surface.termination_top_identity, Surface.termination_bottom_identity` | Retained frame and transform record, and separate identities for both realized faces. |

The generation mapping alone does not contain the transforms or face identities. Read those from the same Surface.

## `CorrespondenceEvidence` { #types-correspondenceevidence }

Import: `calm.types.CorrespondenceEvidence`. Mapping annotation for evidence provided by the owning scientific object.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `InterfaceCandidate.correspondence` | Detached mapping with pair_identity, source_provenance and rotation_a/rotation_b. Rotations are dimensionless in-plane matrices. |
| `InterfaceCandidate.supercell_a, InterfaceCandidate.supercell_b` | Exact integer 2×2 build maps acting on column bases. The pair identity records the canonical primitive pair key, its version and orientation/symmetry policies. |
| `source_provenance` | Search witnesses include representative source maps, correspondence and right factor, and repeat indices. These refer to the source enumeration, not additional realized atoms. |

Integer maps and witnesses describe matching, not an atomistic relaxation or an interchangeable A/B pair.

## `SearchOrigin` { #types-searchorigin }

Import: `calm.types.SearchOrigin`. Mapping annotation for evidence provided by the owning scientific object.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `InterfaceCandidate.origin` | search_id identifies the completed search; settings are effective settings. rank, ordinal, score, is_pareto and nullable pareto_rank and pareto_d_cell_key describe the original occurrence. |
| `population_size, accepted_correspondences, retained_count, population_digest` | Original population counts and admitted population fingerprint, preserved through selection. |
| `InterfaceCandidate.source_search_request_id, InterfaceSearchResult.surface_a, InterfaceSearchResult.surface_b` | Request identity and ordered surfaces are separate from the origin mapping. Match/Pareto policy context is retained with the search and candidate. |

The score is a dimensionless search-population ranking objective, not energy or a score suitable for cross-search comparison.

## `SearchAudit` { #types-searchaudit }

Import: `calm.types.SearchAudit`. Mapping annotation for evidence provided by the owning scientific object.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `InterfaceSearchResult.audit` | schema and implementation identify the audit; k_max is the supercell index bound. surface_A, surface_B and pairs are indexed enumeration counts, with aggregate totals. |
| `surface_symmetry_A, surface_symmetry_B, search_space, identity_reduction` | Additional witnesses when available; identity reduction includes admitted_descriptions and unique source, primitive and final class counts. |
| `n_accepted_correspondences, n_admitted, n_retained` | Separate result counts; an accepted correspondence count is not an occurrence or retained candidate count. |

Read completeness and retention truncation from InterfaceSearchResult.complete and .truncated. Truncating retained candidates is not an incomplete search. Rejection counts are gate-specific: audit.totals.surface_A and .surface_B include condition_rejected; audit.totals.pairs includes counts such as area_bound_rejected and orbit_prefilter_rejected, and orbit_prefilter_inconclusive counts undecided prefilter cases, not rejections.

## `SelectionEvidence` { #types-selectionevidence }

Import: `calm.types.SelectionEvidence`. Mapping annotation for evidence provided by the owning scientific object.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `CandidateCollection.to_rows()` | When selection context is retained, selection_scope distinguishes search from collection; selection_population_id and selection_population_size identify the evaluated population. |
| `selection_policy, selection_policy_version, occurrence_id` | Policy and version, and selected occurrence identity in collection order. The original candidate origin remains available. |

There is no public getter for a full selection record or ordered evaluated occurrence-ID list. Read the available selection fields from the collection rows and selected occurrence IDs from the collection itself.

## `StrainState` { #types-strainstate }

Import: `calm.types.StrainState`. Mapping annotation for evidence provided by the owning scientific object.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `alpha, partition, strain_model_uid, prototype_uid` | Dimensionless construction coordinate and strain policy, with model and prototype identities. |
| `F_tot, F_A, F_B, E_A_rms, E_B_rms` | Dimensionless construction deformation tensors and per-side RMS Hencky strain magnitudes; RMS values are not signed principal components. |
| `InterfaceCandidate.principal_strains, Interface.history` | Signed dimensionless match log strains are on the candidate. Relaxation deformation, including F_relaxation_interface, is retained separately in the relaxation history; use that record for the cumulative mapping. |

Interface.strain_state is construction evidence, not an updated strain solution after relaxation. Full reference bases and cumulative relaxed-cell mapping are not provided by this mapping alone.

## `CalculatorEvidence` { #types-calculatorevidence }

Import: `calm.types.CalculatorEvidence`. Mapping annotation for evidence provided by the owning scientific object.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `status, calculator_uid` | Identified or unknown; calculator_uid can be None, or an explicitly supplied identifier that does not establish identification. |
| `spec, family, model, options, limitation` | When retained, the spec records family/model/options and optional source, version, device and dtype. Unknown evidence can have None for spec and provider fields with an explanatory limitation. Provider options have provider-defined units. |

An identity records the available specification, not independent proof of runtime resource equivalence. Some reference evidence retains only identity and status.

## `OperationEvidence` { #types-operationevidence }

Import: `calm.types.OperationEvidence`. Mapping annotation for evidence provided by the owning scientific object.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `Interface.history` | Ordered operation-specific mappings. Build entries include operation, candidate_id (intrinsic candidate identity), occurrence_id (search-population identity), and settings; relaxation entries retain input_interface_id, settings and optimizer_protocol. |
| `calculator_uid, converged, n_steps, termination_reason` | Retained relaxation identity and stopping evidence. Convergence is distinct from the existence of a terminal structure. |
| `max_force_eV_per_A, optimizer_residual_eV_per_A, relaxation_deformation` | Atomic force and optimizer residual in eV/Å, plus the retained deformation mapping where recorded. |

There is no universal operation envelope. Read result status, detailed traces and full calculator evidence from the typed result where available; a history entry is not a result back-reference.

## `ScientificObject` { #types-scientificobject }

Import: `calm.types.ScientificObject`. Closed union of supported scientific snapshots.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `union members` | Material, Surface, SurfaceCollection, InterfaceCandidate, CandidateCollection, InterfaceSearchResult, Interface, BulkOptimizationResult, StrainPartitionScan, RegistrySearchResult, RelaxationResult, EnergyResult, ReferenceEnergySet and InterfacialEnergyResult. |

A closed union for typing, not a superclass.

## `ReferenceSideEvidence` { #types-referencesideevidence }

Import: `calm.types.ReferenceSideEvidence`. Ordered bulk or surface reference evidence.

| Fields or access paths | Meaning and availability |
| --- | --- |
| `side, atoms, structure_fingerprint, calculator_evidence, total_energy_eV` | A/B side, detached ASE geometry in Å, exact fingerprint, calculator evidence, and energy in eV. For strained bulk this is the reference-cell total. The target contribution is n_formula_units * energy_eV_per_formula_unit. |
| `energy_eV_per_formula_unit, n_formula_units, reference_formula_units, reduced_composition, deformation_gradient_conventional, deformation_evidence` | Bulk-only energy per formula unit in eV, target/reference counts, reduced formula and dimensionless deformation with provenance. |
| `vacuum_padding_A, cell_height_A, relaxation_settings, convergence_evidence` | Surface-only padding per side and cell height in Å; relaxation details are None for unrelaxed separation. |

The reference set owns origin, compatibility and any manual declaration; it is not inferred from a side energy alone. A strained-bulk side has no reference convergence field: the calculation uses scaled positions without relaxing the reference cell.
