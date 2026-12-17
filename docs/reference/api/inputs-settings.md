# Inputs, settings, and scientific operations

See [surface generation](../../use/surfaces.md) and [construction and refinement](../../use/build-refine.md).
For reference settings and units see [energy conventions](../../understand/energetics.md).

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
- `plot(kind: str | None = None, *, x: str | None = None, y: str | None = None, ax: Any = None, style: Any = None, full: bool = False)`

`single_point` evaluates only the requested properties on a detached copy.
Request `properties=("energy",)` for an energy-only calculator. Values in
`result["properties"]` are finite. Energy is a scalar in eV, forces are
N×3 in eV/Å with fixed sites zeroed, and stress is a six-vector in eV/Å³
in ASE order xx, yy, zz, yz, xz, xy. ASE accepts either this form or a 3×3
stress tensor. Missing, malformed or nonfinite requested outputs raise
`CalculatorExecutionError`. CALM checks forces before applying `FixAtoms`.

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

- `grace(model: str = 'GRACE-1L-OMAT', *, device: str = 'cpu', quiet: bool = False, **kwargs) -> Potential`
- `mace(model: str = 'medium-mpa-0', *, device: str = 'cpu', quiet: bool = False, **kwargs) -> Potential`
- `from_ase(calculator: Any, *, name: str = 'ase-calculator', quiet: bool = False) -> Potential`
- `available()`
- `info(name: str) -> dict[str, Any]`
- `to_spec() -> dict[str, Any]`
- `calculator()`
- `check(structure: Any | None = None, *, elements: list[str] | None = None) -> bool`
- `validate(structure: Any | None = None, *, elements: list[str] | None = None) -> Potential`
- `supports(structure: Any) -> bool`
- `unsupported_elements(structure: Any) -> tuple[str, ...]`
- `fingerprint() -> str`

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

## `generate_surfaces` { #generate-surfaces }

Import: `calm.generate_surfaces`. Generate every baseline decorated termination as standalone surfaces.

```text
calm.generate_surfaces(
    material: Material | Atoms,
    *,
    miller: tuple[int, int, int],
    layers: int | None = None,
    thickness: float | None = None,
    vacuum: float = 10.0,
) -> SurfaceCollection
```

## `search_interfaces` { #search-interfaces }

Import: `calm.search_interfaces`. Search two ordered Surface snapshots using CALM's coupled-v2 kernel.

```text
calm.search_interfaces(
    surface_a: Surface,
    surface_b: Surface,
    *,
    settings: SearchSettings | None = None,
    **controls: Any,
) -> InterfaceSearchResult
```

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
| `max_principal_strain` | Inclusive upper bound on the absolute principal Hencky strain admitted for either side. Dimensionless. Default: ``0.10``. |
| `max_atoms` | Inclusive upper bound on the estimated interface atom count. ``None`` disables the public atom-count gate. Default: ``1000``. |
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
| `target_metric` | Required exact metric name, including units. Accepted values are ``"gamma_eV_per_A2"`` and ``"potential_energy_density_eV_per_A2"``. |
| `alphas` | Optional finite, non-empty alpha grid in ``[0, 1]``. Values are de-duplicated and sorted. ``None`` selects the default grid. Default: ``None``. |

**Key attributes:** `target_metric`, `alphas`

**Public operations**

- `resolve_metric() -> str`
- `resolve_alphas() -> tuple[float, ...]`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `scan_strain_partition` { #scan-strain-partition }

Import: `calm.scan_strain_partition`. Evaluate raw density or explicit two-contact strained-bulk excess across geodesic strain partitions of one interface.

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
| `seed` | Non-negative explicit PCG64 seed. ``None`` derives a stable target-specific seed from the canonical scientific registry-operation declaration. The requested seed is combined with that declaration by the versioned CALM seed helper. Default: ``None``. |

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
    settings: EnergySettings | None = None,
    **controls: Any,
) -> ReferenceEnergySet
```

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
| `n_interfaces` | Positive number of equivalent interfaces represented by the periodic cell. There is no inferred default. |
| `area_source` | Area used in the normalization denominator. ``"authoritative_interface_area"`` uses the realized atomistic cell; ``"prototype_interface_area"`` uses the search prototype area. Default: ``"authoritative_interface_area"``. |

**Key attributes:** `formula`, `n_interfaces`, `area_source`, `quantity`

**Public operations**

- `reference_capability() -> ReferenceEnergyCapability`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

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

## `DatasetFeature` { #datasetfeature }

Import: `calm.DatasetFeature`. Declare one named machine-learning feature from a joined dataset row.

```text
calm.DatasetFeature(
    name: str,
    source: str,
    dtype: str = 'float',
    required: bool = True,
    units: str | None = None,
    description: str | None = None,
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `name` | Unique output column name within the feature declarations. |
| `source` | Dotted joined-result path rooted at ``interface``, ``relaxation``, ``raw_energy``, ``thermodynamic``, or ``lineage``. |
| `dtype` | Required scalar coercion: ``"float"``, ``"int"``, ``"bool"``, or ``"str"``. Default: ``"float"``. |
| `required` | Whether missing or invalid values fail readiness validation. Default: ``True``. |
| `units` | Optional human-readable units saved with the declaration. Default: ``None``. |
| `description` | Optional scientific description of the feature. Default: ``None``. |

**Key attributes:** `name`, `source`, `dtype`, `required`, `units`, `description`

**Public operations**

- `from_value(value: Any) -> DatasetFeature`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `DatasetTarget` { #datasettarget }

Import: `calm.DatasetTarget`. Declare one named supervised-learning target from a joined dataset row.

```text
calm.DatasetTarget(
    name: str,
    source: str,
    dtype: str = 'float',
    required: bool = True,
    units: str | None = None,
    description: str | None = None,
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `name` | Unique output column name within the target declarations. |
| `source` | Dotted joined-result path rooted at ``interface``, ``relaxation``, ``raw_energy``, ``thermodynamic``, or ``lineage``. |
| `dtype` | Required scalar coercion: ``"float"``, ``"int"``, ``"bool"``, or ``"str"``. Default: ``"float"``. |
| `required` | Whether missing or invalid values fail readiness validation. Default: ``True``. |
| `units` | Optional human-readable units saved with the declaration. Default: ``None``. |
| `description` | Optional scientific description of the target. Default: ``None``. |

**Key attributes:** `name`, `source`, `dtype`, `required`, `units`, `description`

**Public operations**

- `from_value(value: Any) -> DatasetTarget`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `DatasetSplitSettings` { #datasetsplitsettings }

Import: `calm.DatasetSplitSettings`. Configure deterministic group-preserving train/validation/test assignment.

```text
calm.DatasetSplitSettings(
    train_fraction: float = 0.8,
    validation_fraction: float = 0.1,
    test_fraction: float = 0.1,
    seed: int = 0,
    policy_version: int = 2,
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `train_fraction` | Non-negative train interval fraction. Default: ``0.8``. |
| `validation_fraction` | Non-negative validation interval fraction. Default: ``0.1``. |
| `test_fraction` | Non-negative test interval fraction. Default: ``0.1``. |
| `seed` | Exact integer included in deterministic split decisions. Default: ``0``. |
| `policy_version` | Required split-policy version. Current/default value: ``2``. |

**Key attributes:** `train_fraction`, `validation_fraction`, `test_fraction`, `seed`, `policy_version`

**Public operations**

- `from_value(value: Any) -> DatasetSplitSettings`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `DatasetSettings` { #datasetsettings }

Import: `calm.DatasetSettings`. Configure dataset schema, validation, splitting, and export behavior.

```text
calm.DatasetSettings(
    schema_version: str = 'calm.interface.v1',
    duplicate_policy: str = 'error',
    failure_policy: str = 'error',
    require_complete_provenance: bool = True,
    features: tuple[DatasetFeature, ...] = (),
    targets: tuple[DatasetTarget, ...] = (),
    group_by: tuple[str, ...] = (),
    split: DatasetSplitSettings | None = None,
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `schema_version` | Exact public dataset schema. Default: ``"calm.interface.v1"``. |
| `duplicate_policy` | Existing-membership behavior: ``"error"`` or ``"skip"``. Default: ``"error"``. |
| `failure_policy` | Terminal-source behavior: ``"error"``, ``"exclude"``, or ``"include"`` where supported. Default: ``"error"``. |
| `require_complete_provenance` | Require complete lineage for admitted items. Learning datasets require ``True``. Default: ``True``. |
| `features` | Ordered ``DatasetFeature`` declarations. Required and non-empty for ``calm.interface_learning.v1``. Default: ``()``. |
| `targets` | Ordered ``DatasetTarget`` declarations. Required and non-empty for ``calm.interface_learning.v1``. Default: ``()``. |
| `group_by` | Dotted lineage paths defining leakage-safe groups. Required for learning datasets. Default: ``()``. |
| `split` | Deterministic ``DatasetSplitSettings``. Required for learning datasets and otherwise omitted. Default: ``None``. |

**Key attributes:** `schema_version`, `duplicate_policy`, `failure_policy`, `require_complete_provenance`, `features`, `targets`, `group_by`, `split`, `schema`, `is_learning_dataset`

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## `CampaignCase` { #campaigncase }

Import: `calm.CampaignCase`. Declare one ordered surface pair, inputs, and overrides.

```text
calm.CampaignCase(
    name: str,
    surface_a: Any,
    surface_b: Any,
    dimensions: Mapping[str, str] = <factory>,
    initial_search: Any | None = None,
    initial_interfaces: tuple[Any, ...] = (),
    initial_relaxations: tuple[Any, ...] = (),
    search_settings: SearchSettings | None = None,
    build_selection: CampaignBuildSelection | None = None,
    build_settings: BuildSettings | None = None,
    strain_settings: StrainPartitionSettings | None = None,
    registry_settings: RegistrySettings | None = None,
    strain_convention: EnergyConvention | None = None,
    relax_settings: RelaxSettings | None = None,
    potential: Potential | None = None,
    energy_settings: EnergySettings | None = None,
    energy_convention: EnergyConvention | None = None,
    reference_settings: ReferenceEnergySettings | None = None,
    surface_relaxation: RelaxSettings | None = None,
    dataset_settings: DatasetSettings | None = None,
    dataset_source: str | None = None,
    dataset_name: str | None = None,
    initial_dataset_results: tuple[Any, ...] = (),
) -> None
```

**Key attributes:** `name`, `surface_a`, `surface_b`, `dimensions`, `initial_search`, `initial_interfaces`, `initial_relaxations`, `initial_dataset_results`, `dataset_settings`, `dataset_source`, `dataset_name`

## `CampaignSettings` { #campaignsettings }

Import: `calm.CampaignSettings`. Declare ordered campaign stages and their settings.

```text
calm.CampaignSettings(
    stages: tuple[str, ...],
    search_settings: SearchSettings = <factory>,
    build_selection: CampaignBuildSelection | None = None,
    build_settings: BuildSettings = <factory>,
    strain_settings: StrainPartitionSettings | None = None,
    registry_settings: RegistrySettings | None = None,
    strain_convention: EnergyConvention | None = None,
    relax_settings: RelaxSettings = <factory>,
    potential: Potential | None = None,
    energy_settings: EnergySettings = <factory>,
    energy_convention: EnergyConvention | None = None,
    reference_settings: ReferenceEnergySettings | None = None,
    surface_relaxation: RelaxSettings | None = None,
    on_error: str = 'record',
    enabled_stages: tuple[str, ...] = (),
    dataset_settings: DatasetSettings | None = None,
    dataset_source: str | None = None,
    dataset_name_template: str = '{campaign}_{case}_dataset',
) -> None
```

**Key attributes:** `stages`, `potential`, `dataset_settings`, `dataset_source`, `dataset_name_template`, `on_error`

## `CampaignBuildSelection` { #campaignbuildselection }

Import: `calm.CampaignBuildSelection`. Declare how candidate occurrences are selected for construction.

```text
calm.CampaignBuildSelection(
    mode: str,
    n: int | None = None,
    by: str = 'score',
    occurrence_ids: tuple[str, ...] = (),
) -> None
```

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
) -> Plot
```
