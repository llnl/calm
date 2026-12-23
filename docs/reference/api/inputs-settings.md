# Inputs, settings, and scientific operations

See [surface generation](../../use/surfaces.md) and [construction and refinement](../../use/build-refine.md).
For reference settings and units see [energy conventions](../../understand/energetics.md).

Where a call accepts `settings` and `**controls`, pass either the named settings
object or its fields as keywords. Supplying both raises `TypeError`.
For example, `settings=calm.SearchSettings(max_atoms=200)` and `max_atoms=200`
are alternative ways to set the same bound. Explicit parameters such as
`potential` remain separate. A signature default of `<factory>` creates a fresh
value on each call.

## `Material` { #material }

Import: `calm.Material`. Immutable validated snapshot of one periodic bulk-material state.

**Key attributes:** `formula`, `scientific_id`, `optimization`, `state`, `standardization`

**Public operations**

- `from_ase(atoms: Atoms, *, property_policy: str = 'map') -> Material`
- `to_ase() -> Atoms`
- `conventional_atoms() -> Atoms`
- `primitive_atoms() -> Atoms`
- `single_point(*, calculator: Any = None, potential: Any = None, properties: tuple[str, ...] = ('energy', 'forces')) -> dict[str, Any]`
- `characterize(*, frame: str = 'source') -> dict[str, Any]`
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False, scope: str | None = None)`

`single_point` evaluates only the requested properties on a detached copy.
Request `properties=("energy",)` for an energy-only calculator. Values in
`result["properties"]` are finite. Energy is a scalar in eV, forces are
N×3 in eV/Å with fixed sites zeroed, and stress is a six-vector in eV/Å³
in ASE order xx, yy, zz, yz, xz, xy. ASE accepts either this form or a 3×3
stress tensor. Missing, malformed or nonfinite requested outputs raise
`calm.CalculationError`. CALM checks forces before applying `FixAtoms`.

## `Potential` { #potential }

Import: `calm.Potential`. Typed calculator or machine-learned interatomic-potential input.

```text
calm.Potential(
    family: str,
    model: str | None = None,
    device: str = 'cpu',
    options: Mapping[str, Any] | None = None,
    quiet: bool = False,
) -> None
```

**Key attributes:** `family`, `model`, `device`, `options`, `quiet`, `name`

**Public operations**

- `isolated(family: str, *, prefix: str | PathLike, checkpoint: str | PathLike | None = None, device: str = 'cpu', dtype: str = 'float64', head: str | None = None, timeout: float = 120.0) -> Potential`
- `grace(model: str = 'GRACE-1L-OMAT', *, device: str = 'cpu', quiet: bool = False, **kwargs) -> Potential`
- `mace(model: str = 'medium-mpa-0', *, device: str = 'cpu', quiet: bool = False, **kwargs) -> Potential`
- `from_ase(calculator: Any, *, name: str = 'ase-calculator', quiet: bool = False) -> Potential`
- `available()`
- `info(name: str) -> dict[str, Any]`
- `to_spec() -> dict[str, Any]`
- `calculator()`
- `check(structure: Any | None = None, *, elements: list[str] | None = None) -> bool | None`
- `validate(structure: Any | None = None, *, elements: list[str] | None = None) -> Potential`
- `supports(structure: Any) -> bool | None`
- `unsupported_elements(structure: Any) -> tuple[str, ...] | None`
- `fingerprint() -> str`
- `identity() -> dict[str, Any]`

`quiet=True` requests quieter construction for GRACE, MACE and CHGNet when
the installed loader or constructor accepts a `quiet` or `verbose` keyword
with a Boolean default. Explicit options for that call take precedence.
Imports, native libraries and providers without a local control can still
emit output. CALM leaves application streams, logging settings and
environment variables alone.

## `BulkOptimizationSettings` { #bulkoptimizationsettings }

Import: `calm.BulkOptimizationSettings`. Control calculator-backed bulk relaxation and cell optimization.

```text
calm.BulkOptimizationSettings(
    fmax: float = 0.03,
    steps: int = 500,
    relax_cell: bool = True,
    optimizer: str = 'BFGS',
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `fmax` | Positive optimizer residual threshold in eV/Å. At fixed cell this limits the maximum force norm. With cell relaxation it also includes scaled cell gradients. Default is ``0.03``. |
| `steps` | Maximum number of optimizer steps. Default is ``500``. |
| `relax_cell` | Allow the bulk cell to change as well as the positions. Requires stress from the calculator. Default is ``True``. |
| `optimizer` | ASE optimizer name. Choose ``"BFGS"``, ``"LBFGS"`` or ``"FIRE"``. The default is ``"BFGS"``. |

**Key attributes:** `fmax`, `steps`, `relax_cell`, `optimizer`

**Public operations**

- `to_dict() -> dict[str, Any]`

## `optimize_bulk` { #optimize-bulk }

Import: `calm.optimize_bulk`. Optimize a periodic bulk with an ASE calculator or Potential.

```text
calm.optimize_bulk(
    material: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    settings: BulkOptimizationSettings | None = None,
    retention: str | None = None,
    trajectory: str | Path | None = None,
    **controls: Any,
) -> BulkOptimizationResult
```

## `preview_thickness` { #preview-thickness }

Import: `calm.preview_thickness`. Compare finite, exactly closing and shared slab sizes for each registered cut.

```text
calm.preview_thickness(
    material: Material | Atoms,
    *,
    miller: tuple[int, int, int],
    thickness: float,
) -> list[dict[str, Any]]
```

Return one detached dictionary per registered cut, in generation order.
Use a positive minimum atom span in Å and signed Miller indices in the
standardized conventional frame. Each row identifies the shift, faces and
cut fraction. Compare `minimum` for that cut, `exact` for whole parent
repeats and `generation` for the current shared count. Each reports
`layers`, `thickness_A`, `overshoot_A`, `n_atoms`, `parent_phase_steps`,
`parent_bulk_closes` and `within_layer_limit`. Counts exclude in-plane
replication. A shared count exceeding `max_n_layers` predicts rejection.
The exact `parent_normal_repeat_order` can greatly exceed the approximate
`stacking_translation_order`. No surface is selected or saved. Invalid
inputs and exhausted classification raise as in `generate_surfaces`.
See [Preview thickness before building](../../use/surfaces.md#preview-thickness-before-building).

## `generate_surfaces` { #generate-surfaces }

Import: `calm.generate_surfaces`. Return the distinct slab cuts for the signed orientation.

```text
calm.generate_surfaces(
    material: Material | Atoms,
    *,
    miller: tuple[int, int, int],
    layers: int | None = None,
    thickness: float | None = None,
    vacuum: float = 0.0,
    cut_phase: float | None = None,
) -> SurfaceCollection
```

Supplying both or neither sizing option raises `ValueError`.
Supply either `layers` for an exact stacking count or `thickness`
for a minimum atom span in Å. Omit `vacuum` for an interface. A positive
value pads each side of an isolated slab in Å. Use `build(gap=...)` for
the two initial contacts and `reference_vacuum` for isolated energy
references. Inspect the selected cut in `surface.generation["construction"]`.

## `search_interfaces` { #search-interfaces }

Import: `calm.search_interfaces`. Match the top face of A to the bottom face of B within the requested bounds.

```text
calm.search_interfaces(
    surface_a: Surface,
    surface_b: Surface,
    *,
    settings: SearchSettings | None = None,
    **controls: Any,
) -> InterfaceSearchResult
```

Pass `settings` or standalone keyword controls. Mixing them raises `TypeError`.
The inclusive strain cutoff tests the maximum absolute principal log
mismatch of each unstrained pair. See the [Mg/ZnO comparison](../../use/searches.md#compare-search-limits-on-mg-and-zno).
Returns a completed search even if no candidates are admitted or retained.
A computational bound that prevents completion raises `calm.IncompleteSearchError`.
`max_candidates` limits retention, not the population used to determine the Pareto front.

## `search_orientations` { #search-orientations }

Import: `calm.search_orientations`. Search an ordered list of Miller pairs or the product of two Miller lists.

```text
calm.search_orientations(
    material_a: Material | Atoms | None = None,
    material_b: Material | Atoms | None = None,
    *,
    millers_a: Sequence[Miller] | None = None,
    millers_b: Sequence[Miller] | None = None,
    pairs: Sequence[Pair] | None = None,
    surface_pairs: Sequence[tuple[Surface, Surface]] | None = None,
    settings: SearchSettings,
    layers: int | None = None,
    thickness: float | None = None,
    shifts_a: Mapping[Miller, int] | None = None,
    shifts_b: Mapping[Miller, int] | None = None,
) -> OrientationSweep
```

Pass ordered lists of signed Miller triples and one shared layer count
or minimum thickness in Å. Select nonunique terminations with the shift maps.
Inspect each pair in `to_rows()` before pooling.

## `SearchSettings` { #searchsettings }

Import: `calm.SearchSettings`. Control deterministic interface-superlattice search and admissibility.

```text
calm.SearchSettings(
    max_principal_strain: float = 0.1,
    max_atoms: int | None = 1000,
    max_supercell_index: int = 12,
    max_candidates: int | None = 25,
    mismatch_weight: float = 0.5,
    cond_max: float = 1000000.0,
    surface_symmetry_mode: str = 'discover',
    surface_symprec: float = 1e-05,
    surface_angle_tolerance: float = 1e-08,
    surface_metric_tolerance: float = 1e-05,
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `max_principal_strain` | Inclusive upper bound on the absolute principal Hencky mismatch between the unstrained paired cells, before strain partitioning. Dimensionless. Default: ``0.10``. |
| `max_atoms` | Inclusive upper bound on the exact interface atom count for the prepared slabs. ``None`` disables the public atom-count gate. Default: ``1000``. |
| `max_supercell_index` | Largest positive surface-supercell index enumerated for each side. Default: ``12``. |
| `max_candidates` | Maximum number of ranked candidates returned after the complete admitted population is classified. ``None`` uses the default result limit. Default: ``25``. |
| `mismatch_weight` | Weight in ``[0, 1]`` assigned to cell mismatch in the post-Pareto ranking score. Default: ``0.5``. |
| `cond_max` | Inclusive upper bound on the spectral condition number of admitted surface supercells. Default: ``1e6``. |
| `surface_symmetry_mode` | ``"discover"`` validates discovered finite surface-symmetry groups; ``"identity_only"`` uses only the identity operation. Default: ``"discover"``. |
| `surface_symprec` | Cartesian tolerance supplied to surface-symmetry discovery, in angstrom. Default: ``1e-5``. |
| `surface_angle_tolerance` | Dimensionless normal-direction mismatch tolerance used to validate discovered operations. Default: ``1e-8``. |
| `surface_metric_tolerance` | Scale-free Frobenius residual tolerance used to validate surface-metric preservation. Default: ``1e-5``. |

**Key attributes:** `max_principal_strain`, `max_atoms`, `max_supercell_index`, `max_candidates`, `mismatch_weight`, `cond_max`, `surface_symmetry_mode`, `surface_symprec`, `surface_angle_tolerance`, `surface_metric_tolerance`

**Public operations**

- `from_dict(value: Mapping[str, Any]) -> SearchSettings`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `StrainPartitionSettings` { #strainpartitionsettings }

Import: `calm.StrainPartitionSettings`. Control strain-partition scanning and objective selection.

```text
calm.StrainPartitionSettings(
    target_metric: str,
    alphas: tuple[float, ...] | None = None,
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `target_metric` | Required exact metric name. Use ``"total_energy_eV"`` to compare fixed-composition samples. ``"gamma_eV_per_A2"`` uses strained-bulk references. ``"potential_energy_density_eV_per_A2"`` retains the diagnostic raw energy per current area. |
| `alphas` | Optional finite, non-empty alpha grid in ``[0, 1]``. Values are de-duplicated and sorted. ``None`` selects the default grid. Default: ``None``. |

**Key attributes:** `target_metric`, `alphas`

**Public operations**

- `resolve_metric() -> str`
- `resolve_alphas() -> tuple[float, ...]`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `scan_strain_partition` { #scan-strain-partition }

Import: `calm.scan_strain_partition`. Evaluate total energy, raw density or two-contact strained-bulk excess across geodesic strain partitions of one interface.

```text
calm.scan_strain_partition(
    interface: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    convention: Any = None,
    settings: StrainPartitionSettings | None = None,
    **controls: Any,
) -> StrainPartitionScan
```

## `BuildSettings` { #buildsettings }

Import: `calm.BuildSettings`. Control periodic bicrystal construction with two normal contact gaps.

```text
calm.BuildSettings(
    strain_partition: str = 'both',
    alpha: float = 0.5,
    gap: float = 1.5,
    periodic_gap: float | None = None,
    translation: tuple[float, float] = (0.0, 0.0),
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `strain_partition` | Which side receives coherent matching strain. Accepted values are ``"both"``, ``"a"``, and ``"b"``; documented case aliases normalize to the same policies. Default: ``"both"``. |
| `alpha` | Geodesic interpolation coordinate for ``strain_partition="both"``. ``0`` leaves side A unstrained, ``1`` leaves side B unstrained, and ``0.5`` selects the geometric midpoint. Default: ``0.5``. |
| `gap` | Initial solid--solid separation along the interface normal, in angstrom, between A top and B bottom. Default: ``1.5``. |
| `periodic_gap` | Separation between B top and A bottom across the periodic boundary, in angstrom. Defaults to ``gap``. |
| `translation` | Fractional in-plane translation ``(u, v)`` of side B in the matched interface lattice. Values are interpreted periodically. Default: ``(0.0, 0.0)``. |

**Key attributes:** `strain_partition`, `alpha`, `gap`, `periodic_gap`, `translation`

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `RegistrySettings` { #registrysettings }

Import: `calm.RegistrySettings`. Control deterministic in-plane registry refinement.

```text
calm.RegistrySettings(
    steps: int = 500,
    translation_step: float | None = None,
    seed: int | None = None,
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `steps` | Number of Monte Carlo proposal steps attempted on the periodic translation torus. Must be at least one. Default: ``500``. |
| `translation_step` | Positive proposal scale in fractional lattice coordinates. ``None`` selects the default value ``0.08``. Default: ``None``. |
| `seed` | Optional non-negative integer combined with the physical build, search controls and calculator to derive the PCG64 seed. Isolated slab vacuum is excluded even when the seed is omitted. Default: ``None``. |

**Key attributes:** `steps`, `translation_step`, `seed`, `operational_translation_step`

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `search_registry` { #search-registry }

Import: `calm.search_registry`. Search the periodic fractional registry of one interface.

```text
calm.search_registry(
    interface: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    settings: RegistrySettings | None = None,
    **controls: Any,
) -> RegistrySearchResult
```

## `relax_interface` { #relax-interface }

Import: `calm.relax_interface`. Relax an interface with fixed-cell or supported in-plane cell controls.

```text
calm.relax_interface(
    interface: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    settings: RelaxSettings | None = None,
    retention: str | None = None,
    trajectory: str | Path | None = None,
    **controls: Any,
) -> RelaxationResult
```

Check `converged` before using `interface`. A nonconverged result
keeps `terminal_interface` and `termination_reason` for diagnosis.
[Check the stopping criterion](../../use/relax-evaluate.md#relax-at-fixed-cell).

## `evaluate_energy` { #evaluate-energy }

Import: `calm.evaluate_energy`. Evaluate raw total potential energy for one exact interface snapshot.

```text
calm.evaluate_energy(
    interface: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    settings: EnergySettings | None = None,
    **controls: Any,
) -> EnergyResult
```

The raw total is in eV for the whole cell. A failed calculator
evaluation can raise `calm.CalculationError`.

## `ManualReferenceEvidence` { #manualreferenceevidence }

Import: `calm.ManualReferenceEvidence`. Provide typed target, actual reference structures, calculator identity, deformation, composition, and applicable convergence evidence for declared manual energies.

```text
calm.ManualReferenceEvidence(
    target_interface_id: str,
    target_structure_fingerprint: str,
    normal_contact_convention: str,
    area_A2: float,
    calculator_uid: str,
    calculator_status: str,
    reference_kind: str,
    reference_atoms: tuple[Any, Any],
    vacuum_padding_A: tuple[float, float] | None = None,
    interface_formula_units: tuple[int, int] | None = None,
    reference_formula_units: tuple[int, int] | None = None,
    reference_geometry_fingerprints: tuple[str, str] | None = None,
    deformation_gradients: tuple[Any, Any] | None = None,
    source_formula_counts: tuple[Mapping[int, int], Mapping[int, int]] | None = None,
    interface_relaxation: Mapping[str, Any] | None = None,
    surface_relaxations: tuple[Mapping[str, Any], Mapping[str, Any]] | None = None,
) -> None
```

**Key attributes:** `target_interface_id`, `target_structure_fingerprint`, `normal_contact_convention`, `area_A2`, `calculator_uid`, `calculator_status`, `reference_kind`, `reference_atoms`, `vacuum_padding_A`, `interface_formula_units`, `reference_formula_units`, `deformation_gradients`, `source_formula_counts`, `interface_relaxation`, `surface_relaxations`

**Public operations**

- `from_ase(raw: Any, *, convention: EnergyConvention, reference_atoms: tuple[Any, Any], calculator_uid: str, vacuum_padding_A: tuple[float, float] | None = None, interface_formula_units: tuple[int, int] | None = None, reference_formula_units: tuple[int, int] | None = None, deformation_gradients: tuple[Any, Any] | None = None, source_formula_counts: tuple[Mapping[int, int], Mapping[int, int]] | None = None, interface_relaxation: Mapping[str, Any] | None = None, surface_relaxations: tuple[Mapping[str, Any], Mapping[str, Any]] | None = None, initial_reference_atoms: tuple[Any, Any] | None = None, target_structure_fingerprint: str | None = None, reference_geometry_fingerprints: tuple[str, str] | None = None) -> ManualReferenceEvidence`

## `evaluate_reference_energies` { #evaluate-reference-energies }

Import: `calm.evaluate_reference_energies`. Calculate strained-bulk or isolated-surface references required by a supported formula for one exact interface.

```text
calm.evaluate_reference_energies(
    target: Any,
    *,
    convention: EnergyConvention,
    potential: Any = None,
    calculator: Any = None,
    surface_relaxation: Any = None,
    reference_vacuum: float | None = None,
    settings: EnergySettings | None = None,
    **controls: Any,
) -> ReferenceEnergySet
```

For separation and adhesion, `reference_vacuum` sets positive finite
padding in Å on each side of each isolated slab at cleavage. Omitting it
or passing `None` uses 10 Å per side independently of the original surface
padding. Strained-bulk references reject a vacuum value.

## `manual_reference_energies` { #manual-reference-energies }

Import: `calm.manual_reference_energies`. Bind explicit manual reference energies to compatible typed calculated geometry and convergence evidence.

```text
calm.manual_reference_energies(
    energy: Any,
    *,
    convention: EnergyConvention,
    settings: Any,
) -> ReferenceEnergySet
```

## `derive_interfacial_energy` { #derive-interfacial-energy }

Import: `calm.derive_interfacial_energy`. Validate compatible calculated references and derive the selected interfacial energy quantity.

```text
calm.derive_interfacial_energy(
    energy: Any,
    references: ReferenceEnergySet,
    *,
    convention: EnergyConvention,
) -> InterfacialEnergyResult
```

Use compatible energies and references for the same target.
Inspect `value_eV_per_A2` and `value_J_per_m2`. Inconsistent reference
evidence can raise `calm.IncompatibleReferenceError`.

## `RelaxSettings` { #relaxsettings }

Import: `calm.RelaxSettings`. Control structural relaxation and convergence.

```text
calm.RelaxSettings(fmax: float = 0.05, steps: int = 500, relax_cell: bool = False) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `fmax` | Required maximum residual force for convergence, in eV/Å. Default: ``0.05``. |
| `steps` | Maximum optimizer steps per target. Default: ``500``. |
| `relax_cell` | ``False`` selects ionic/position-only relaxation. ``True`` additionally permits the in-plane ``xx``, ``yy``, and ``xy`` cell components to relax. Default: ``False``. |

**Key attributes:** `fmax`, `steps`, `relax_cell`, `protocol`

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `EnergySettings` { #energysettings }

Import: `calm.EnergySettings`. Control raw total-energy evaluation.

```text
calm.EnergySettings(mode: str = 'single_point') -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `mode` | Calculation protocol. The current public API supports exactly ``"single_point"``. Default: ``"single_point"``. |

**Key attributes:** `mode`

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `EnergyConvention` { #energyconvention }

Import: `calm.EnergyConvention`. Declare the formula and normalization for a derived interfacial quantity.

```text
calm.EnergyConvention(
    formula: str,
    n_interfaces: int,
    area_source: str = 'authoritative_interface_area',
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `formula` | Exact reference-process identifier. Supported values are ``"interface_excess_strained_bulk"``, ``"work_of_separation_unrelaxed_surfaces"``, and ``"work_of_adhesion_relaxed_surfaces"``. |
| `n_interfaces` | Contact count in the periodic repeat. Required, with no default. Use ``2`` for the periodic bicrystal. The result is a mean even when the two contacts differ chemically. |
| `area_source` | Choice of area for one contact in Å². The standalone two-contact calculation requires the realized cell area, the default ``"authoritative_interface_area"``. |

**Key attributes:** `formula`, `n_interfaces`, `area_source`, `quantity`

**Public operations**

- `reference_capability() -> ReferenceCapability`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

See [ReferenceCapability](returned-objects.md#types-referencecapability)
for the result of `reference_capability()`.

## `ReferenceEnergySettings` { #referenceenergysettings }

Import: `calm.ReferenceEnergySettings`. Supply explicit thermodynamic reference energies with named units.

```text
calm.ReferenceEnergySettings(
    bulk_a_eV_per_formula_unit: float | None = None,
    bulk_b_eV_per_formula_unit: float | None = None,
    n_formula_units_a: int | None = None,
    n_formula_units_b: int | None = None,
    surface_a_total_energy_eV: float | None = None,
    surface_b_total_energy_eV: float | None = None,
    metadata: Mapping[str, Any] = <factory>,
    reference_evidence: Any = None,
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `bulk_a_eV_per_formula_unit` | Strained-bulk A energy per formula unit, in eV. Required only by ``interface_excess_strained_bulk``. Default: ``None``. |
| `bulk_b_eV_per_formula_unit` | Strained-bulk B energy per formula unit, in eV. Required only by ``interface_excess_strained_bulk``. Default: ``None``. |
| `n_formula_units_a` | Positive number of bulk-A formula units represented in the interface cell. Default: ``None``. |
| `n_formula_units_b` | Positive number of bulk-B formula units represented in the interface cell. Default: ``None``. |
| `surface_a_total_energy_eV` | Total energy of the selected isolated surface-A reference, in eV. Used by separation and adhesion conventions. Default: ``None``. |
| `surface_b_total_energy_eV` | Total energy of the selected isolated surface-B reference, in eV. Used by separation and adhesion conventions. Default: ``None``. |
| `metadata` | Additional JSON-compatible provenance for manual references. Default: an empty mapping. |
| `reference_evidence` | Typed exact-target reference structures, calculator identity and applicable convergence evidence for standalone manual references. Default: ``None``. |

**Key attributes:** `bulk_a_eV_per_formula_unit`, `bulk_b_eV_per_formula_unit`, `n_formula_units_a`, `n_formula_units_b`, `surface_a_total_energy_eV`, `surface_b_total_energy_eV`, `metadata`, `reference_evidence`

**Public operations**

- `validate_for(convention: EnergyConvention, *, require_typed_evidence: bool = False) -> None`
- `to_dict() -> dict[str, Any]`

## `plot` { #plot }

Import: `calm.plot`. Plot existing scientific observations and inspect the underlying data.

```text
calm.plot(
    source: Any,
    kind: str | None = None,
    *,
    x: str | None = None,
    y: str | None = None,
    ax: Any = None,
    style: Any = None,
    full: bool = False,
    scope: str | None = None,
) -> Plot
```
