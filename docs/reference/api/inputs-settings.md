# Inputs and settings

These top-level objects describe structures, calculators, bulk relaxation, search bounds,
construction choices, relaxation, energies, datasets, and campaigns.
Every import shown here comes from `calm`.
{: .calm-lede }

```python
from calm import Material, BulkOptimizationSettings, SearchSettings
```

The exact constructor signatures below come from the installed CALM source.
Use the linked workflow chapters to decide which values are scientifically
appropriate; the reference only defines accepted inputs and defaults.

## Object index

| Object | Purpose | Related workflow |
| --- | --- | --- |
| [`calm.Material`](#material) | Immutable validated snapshot of one periodic bulk-material state. | [Materials](../../use/materials.md); [Calculator support](../calculator-support.md) |
| [`calm.Potential`](#potential) | Calculator or machine-learned interatomic-potential input. | [Materials](../../use/materials.md); [Calculator support](../calculator-support.md) |
| [`calm.BulkOptimizationSettings`](#bulkoptimizationsettings) | Control calculator-backed bulk relaxation and cell optimization. | [Materials](../../use/materials.md); [Calculator support](../calculator-support.md) |
| [`calm.SearchSettings`](#searchsettings) | Control coherent-interface search bounds and candidate admission. | [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md) |
| [`calm.StrainPartitionSettings`](#strainpartitionsettings) | Control strain-partition sampling and objective selection. | [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md) |
| [`calm.BuildSettings`](#buildsettings) | Control periodic bicrystal construction, including both normal contact gaps. | [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md) |
| [`calm.RegistrySettings`](#registrysettings) | Control in-plane registry refinement. | [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md) |
| [`calm.RelaxSettings`](#relaxsettings) | Control structural relaxation and convergence limits. | [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md) |
| [`calm.EnergySettings`](#energysettings) | Control raw total-energy evaluation. | [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md) |
| [`calm.EnergyConvention`](#energyconvention) | Declare the formula and normalization for a derived interfacial quantity. | [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md) |
| [`calm.ReferenceEnergySettings`](#referenceenergysettings) | Supply explicit thermodynamic reference energies with named units. | [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md) |
| [`calm.RelaxationResult`](#relaxationresult) | Store terminal or converged interface geometry with optimizer evidence. | [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md) |
| [`calm.EnergyResult`](#energyresult) | Associate a raw total potential energy with one exact interface state. | [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md) |
| [`calm.StrainedBulkReference`](#strainedbulkreference) | Store a calculated strained-bulk reference with deformation and formula-unit evidence. | [Energy and reference conventions](../../understand/energetics.md); [Relax and evaluate](../../use/relax-evaluate.md) |
| [`calm.SurfaceReference`](#surfacereference) | Store an isolated surface-reference slab with effective vacuum and optional relaxation evidence. | [Energy and reference conventions](../../understand/energetics.md); [Relax and evaluate](../../use/relax-evaluate.md) |
| [`calm.ReferenceEnergySet`](#referenceenergyset) | Bind calculated bulk or isolated-surface references to one exact interface and convention. | [Energy and reference conventions](../../understand/energetics.md); [Relax and evaluate](../../use/relax-evaluate.md) |
| [`calm.ManualReferenceEvidence`](#manualreferenceevidence) | Provide typed target, actual reference structures, calculator identity, deformation, composition, and applicable convergence evidence for declared manual energies. | [Energy and reference conventions](../../understand/energetics.md); [Relax and evaluate](../../use/relax-evaluate.md) |
| [`calm.InterfacialEnergyResult`](#interfacialenergyresult) | Report a convention-bound interfacial energy density and normalization. | [Energy and reference conventions](../../understand/energetics.md); [Relax and evaluate](../../use/relax-evaluate.md) |
| [`calm.DatasetFeature`](#datasetfeature) | Declare one named feature in a learning dataset. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`calm.DatasetTarget`](#datasettarget) | Declare one named supervised-learning target. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`calm.DatasetSplitSettings`](#datasetsplitsettings) | Configure group-preserving train, validation, and test assignment. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`calm.DatasetSettings`](#datasetsettings) | Configure dataset schema, validation, splitting, and export behavior. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`calm.CampaignCase`](#campaigncase) | Declare one named system and workflow case in a campaign. | [Datasets and campaigns](../../use/datasets-campaigns.md) |
| [`calm.CampaignSettings`](#campaignsettings) | Configure campaign stages and shared workflow controls. | [Datasets and campaigns](../../use/datasets-campaigns.md) |

## Structure, calculator, and bulk optimization inputs

**Related workflow:** [Materials](../../use/materials.md); [Calculator support](../calculator-support.md)

### `calm.Material` { #material }

Immutable validated snapshot of one periodic bulk-material state.

Use the supported constructors and factories below.

**Key attributes:** `formula`, `scientific_id`, `optimization`, `state`, `standardization`

**Public operations**

- `from_ase(atoms: Atoms) -> Material`
- `to_ase() -> Atoms`
- `conventional_atoms() -> Atoms`
- `primitive_atoms() -> Atoms`
- `single_point(*, calculator: Any = None, potential: Any = None, properties: tuple[str, ...] = ('energy', 'forces')) -> dict[str, Any]`

### `calm.Potential` { #potential }

Calculator or machine-learned interatomic-potential input.

Use the supported constructors and factories below.

**Public operations**

- `grace(model: str = 'GRACE-1L-OMAT', *, device: str = 'cpu', quiet: bool = False, **kwargs) -> Potential`
- `mace(model: str = 'medium-mpa-0', *, device: str = 'cpu', quiet: bool = False, **kwargs) -> Potential`
- `from_ase(calculator: Any, *, name: str = 'ase-calculator', quiet: bool = False) -> Potential`
- `available()`
- `info(name: str) -> dict[str, Any]`
- `calculator()`
- `check(structure: Any | None = None, *, elements: list[str] | None = None) -> bool`
- `validate(structure: Any | None = None, *, elements: list[str] | None = None) -> Potential`
- `supports(structure: Any) -> bool`
- `unsupported_elements(structure: Any) -> tuple[str, ...]`
- `fingerprint() -> str`

### `calm.BulkOptimizationSettings` { #bulkoptimizationsettings }

Control calculator-backed bulk relaxation and cell optimization.

```python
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

## Matching, construction, and refinement settings

**Related workflow:** [Searches and candidates](../../use/searches.md); [Build and refine interfaces](../../use/build-refine.md)

### `calm.SearchSettings` { #searchsettings }

Control coherent-interface search bounds and candidate admission.

```python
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

**Public operations**

- `from_dict(value: Mapping[str, Any]) -> SearchSettings`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

### `calm.StrainPartitionSettings` { #strainpartitionsettings }

Control strain-partition sampling and objective selection.

```python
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

**Public operations**

- `resolve_metric() -> str`
- `resolve_alphas() -> tuple[float, ...]`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

### `calm.BuildSettings` { #buildsettings }

Control periodic bicrystal construction, including both normal contact gaps.

```python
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

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

### `calm.RegistrySettings` { #registrysettings }

Control in-plane registry refinement.

```python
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

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## Relaxation and energy settings

**Related workflow:** [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md)

### `calm.RelaxSettings` { #relaxsettings }

Control structural relaxation and convergence limits.

```python
calm.RelaxSettings(fmax: float = 0.05, steps: int = 500, relax_cell: bool = False) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `fmax` | Required maximum residual force for convergence, in eV/Å. Default: ``0.05``. |
| `steps` | Maximum optimizer steps per target. Default: ``500``. |
| `relax_cell` | ``False`` selects ionic/position-only relaxation. ``True`` additionally permits the in-plane ``xx``, ``yy``, and ``xy`` cell components to relax. Default: ``False``. |

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

### `calm.EnergySettings` { #energysettings }

Control raw total-energy evaluation.

```python
calm.EnergySettings(mode: str = 'single_point') -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `mode` | Calculation protocol. The current public API supports exactly ``"single_point"``. Default: ``"single_point"``. |

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

### `calm.EnergyConvention` { #energyconvention }

Declare the formula and normalization for a derived interfacial quantity.

```python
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

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

### `calm.ReferenceEnergySettings` { #referenceenergysettings }

Supply explicit thermodynamic reference energies with named units.

```python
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

**Key attributes:** `bulk_a_eV_per_formula_unit`, `bulk_b_eV_per_formula_unit`, `n_formula_units_a`, `n_formula_units_b`, `surface_a_total_energy_eV`, `surface_b_total_energy_eV`, `metadata`, `reference_evidence`

**Public operations**

- `validate_for(convention: EnergyConvention, *, require_typed_evidence: bool = False) -> None`
- `to_dict() -> dict[str, Any]`

## Standalone relaxation and raw energy results

**Related workflow:** [Relax and evaluate](../../use/relax-evaluate.md); [Energy and reference conventions](../../understand/energetics.md)

### `calm.RelaxationResult` { #relaxationresult }

Store terminal or converged interface geometry with optimizer evidence.

A relaxation result's `terminal_interface` is the actual returned geometry; `interface` is non-None only when converged. Calculator execution failures raise rather than masquerading as nonconvergence.

```python
calm.RelaxationResult(
    input_interface: Any,
    interface: Any | None,
    terminal_interface: Any,
    converged: bool,
    settings: RelaxSettings,
    calculator_evidence: dict[str, Any],
    n_steps: int,
    max_force_eV_per_A: float,
    optimizer_residual_eV_per_A: float,
    optimizer_reported_converged: bool,
    termination_reason: str,
    constraints: dict[str, Any],
    status: str,
    optimizer_protocol: dict[str, Any],
) -> None
```

**Key attributes:** `input_interface`, `interface`, `terminal_interface`, `converged`, `settings`, `calculator_evidence`, `n_steps`, `max_force_eV_per_A`, `optimizer_residual_eV_per_A`, `optimizer_reported_converged`, `termination_reason`, `constraints`, `status`, `optimizer_protocol`

### `calm.EnergyResult` { #energyresult }

Associate a raw total potential energy with one exact interface state.

This result is a raw total energy tied to its exact interface.

```python
calm.EnergyResult(
    interface: Any,
    total_energy_eV: float,
    settings: EnergySettings,
    calculator_evidence: dict[str, Any],
    status: str = 'completed',
) -> None
```

**Key attributes:** `interface`, `total_energy_eV`, `settings`, `calculator_evidence`, `status`

## Calculated thermodynamic references and excess

**Related workflow:** [Energy and reference conventions](../../understand/energetics.md); [Relax and evaluate](../../use/relax-evaluate.md)

### `calm.StrainedBulkReference` { #strainedbulkreference }

Store a calculated strained-bulk reference with deformation and formula-unit evidence.

**Stored values:** `atoms`

### `calm.SurfaceReference` { #surfacereference }

Store an isolated surface-reference slab with effective vacuum and optional relaxation evidence.

```python
calm.SurfaceReference(
    side: str,
    total_energy_eV: float,
    structure_fingerprint: str,
    calculator_evidence: Mapping[str, Any],
    vacuum_padding_A: float,
    cell_height_A: float,
    relaxation_settings: Mapping[str, Any] | None,
    convergence_evidence: Mapping[str, Any] | None,
    _atoms: Any,
) -> None
```

**Key attributes:** `side`, `total_energy_eV`, `structure_fingerprint`, `calculator_evidence`, `vacuum_padding_A`, `cell_height_A`, `relaxation_settings`, `convergence_evidence`, `atoms`

### `calm.ReferenceEnergySet` { #referenceenergyset }

Bind calculated bulk or isolated-surface references to one exact interface and convention.

`evaluate_reference_energies()` constructs the reference geometry required by the selected supported convention. Surface separation uses the target's actual atom blocks and source-surface vacuum; relaxed adhesion additionally requires independent converged fixed-cell relaxations of both isolated slabs.

**Stored values:** `interface`, `target_interface_id`, `convention`, `references`, `calculator_evidence`, `compatibility`, `origin`, `status`, `reference_a`, `reference_b`

### `calm.ManualReferenceEvidence` { #manualreferenceevidence }

Provide typed target, actual reference structures, calculator identity, deformation, composition, and applicable convergence evidence for declared manual energies.

```python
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

### `calm.InterfacialEnergyResult` { #interfacialenergyresult }

Report a convention-bound interfacial energy density and normalization.

`derive_interfacial_energy()` validates a matching raw `EnergyResult` and calculated `ReferenceEnergySet`; it performs no calculator work.

**Stored values:** `energy`, `references`, `convention`, `quantity`, `numerator_eV`, `normalization_area_A2`, `n_interfaces`, `denominator_A2`, `value_eV_per_A2`, `value_J_per_m2`, `components`

## Dataset declarations

**Related workflow:** [Datasets and campaigns](../../use/datasets-campaigns.md)

### `calm.DatasetFeature` { #datasetfeature }

Declare one named feature in a learning dataset.

```python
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

**Public operations**

- `from_value(value: Any) -> DatasetFeature`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

### `calm.DatasetTarget` { #datasettarget }

Declare one named supervised-learning target.

```python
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

**Public operations**

- `from_value(value: Any) -> DatasetTarget`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

### `calm.DatasetSplitSettings` { #datasetsplitsettings }

Configure group-preserving train, validation, and test assignment.

```python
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

**Public operations**

- `from_value(value: Any) -> DatasetSplitSettings`
- `validate() -> None`
- `to_dict() -> dict[str, Any]`

### `calm.DatasetSettings` { #datasetsettings }

Configure dataset schema, validation, splitting, and export behavior.

```python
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

**Key attributes:** `schema`, `is_learning_dataset`

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`

## Campaign declarations

**Related workflow:** [Datasets and campaigns](../../use/datasets-campaigns.md)

### `calm.CampaignCase` { #campaigncase }

Declare one named system and workflow case in a campaign.

```python
calm.CampaignCase(
    name: str,
    search_name: str,
    surface_a: str | None = None,
    surface_b: str | None = None,
    search_settings: SearchSettings = <factory>,
    build_top: int | None = None,
    build_settings: BuildSettings | None = None,
    strain_settings: StrainPartitionSettings | None = None,
    registry_settings: RegistrySettings | None = None,
    relax_settings: RelaxSettings | None = None,
    relax_backend: str | None = None,
    energy_settings: EnergySettings | None = None,
    energy_backend: str | None = None,
    energy_convention: EnergyConvention | None = None,
    energy_references: ReferenceEnergySettings | None = None,
    dataset_settings: DatasetSettings | None = None,
    dataset_name: str | None = None,
    dimensions: Mapping[str, str] = <factory>,
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `name` | Unique case label within the campaign specification. |
| `search_name` | Exact saved search name to reuse or create. |
| `surface_a` | Exact saved surface-A selector used when creating a search. Default: ``None``. |
| `surface_b` | Exact saved surface-B selector used when creating a search. Default: ``None``. |
| `search_settings` | Search controls for this case. Default: ``SearchSettings()``. |
| `build_top` | Optional case-specific number of ranked candidates to build. Default: ``None``. |
| `build_settings` | Optional case-specific construction settings. Default: ``None``. |
| `strain_settings` | Optional case-specific strain-partition settings. Default: ``None``. |
| `registry_settings` | Optional case-specific registry settings. Default: ``None``. |
| `relax_settings` | Optional case-specific relaxation settings. Default: ``None``. |
| `relax_backend` | Optional case-specific relaxation backend identifier. Default: ``None``. |
| `energy_settings` | Optional case-specific energy settings. Default: ``None``. |
| `energy_backend` | Optional case-specific energy backend identifier. Default: ``None``. |
| `energy_convention` | Optional case-specific thermodynamic convention. Default: ``None``. |
| `energy_references` | Optional case-specific manual reference values. Default: ``None``. |
| `dataset_settings` | Optional case-specific dataset settings. Default: ``None``. |
| `dataset_name` | Optional exact output dataset name. Default: ``None``. |
| `dimensions` | Stable string labels exposed in grouping and comparison columns. Default: an empty mapping. |

**Public operations**

- `validate() -> None`
- `resolved_settings(settings: CampaignSettings) -> CampaignSettings`
- `variant(label: str, *, search_settings: SearchSettings | None = None, build_top: int | None = None, build_settings: BuildSettings | None = None, strain_settings: StrainPartitionSettings | None = None, registry_settings: RegistrySettings | None = None, relax_settings: RelaxSettings | None = None, relax_backend: str | None = None, energy_settings: EnergySettings | None = None, energy_backend: str | None = None, energy_convention: EnergyConvention | None = None, energy_references: ReferenceEnergySettings | None = None, dataset_settings: DatasetSettings | None = None, dataset_name: str | None = None) -> Any`
- `grid(base: CampaignCase | Sequence[CampaignCase], *, axes: Mapping[str, Sequence[Any]], separator: str = '__', unique_searches: bool | None = None) -> tuple[CampaignCase, ...]`
- `to_dict() -> dict[str, Any]`
- `from_dict(value: Mapping[str, Any]) -> CampaignCase`

### `calm.CampaignSettings` { #campaignsettings }

Configure campaign stages and shared workflow controls.

```python
calm.CampaignSettings(
    stages: tuple[str, ...] = ('search', 'build', 'refine', 'relax', 'energy', 'dataset'),
    build_top: int = 1,
    build_settings: BuildSettings = <factory>,
    strain_settings: StrainPartitionSettings = <factory>,
    registry_settings: RegistrySettings = <factory>,
    relax_settings: RelaxSettings = <factory>,
    relax_backend: str = 'real',
    energy_settings: EnergySettings = <factory>,
    energy_backend: str = 'real',
    energy_convention: EnergyConvention | None = None,
    energy_references: ReferenceEnergySettings | None = None,
    dataset_settings: DatasetSettings | None = None,
    dataset_name_template: str = '{campaign}_{case}_dataset',
    on_error: str = 'record',
) -> None
```

**Fields**

| Field | Meaning |
| --- | --- |
| `stages` | Ordered subsequence of ``search``, ``build``, ``refine``, ``relax``, ``energy``, and ``dataset``. Default: all six stages. |
| `build_top` | Number of ranked candidates built per case. Default: ``1``. |
| `build_settings` | Campaign-wide interface-construction settings. Default: ``BuildSettings()``. |
| `strain_settings` | Campaign-wide strain-partition settings. Default: the default potential-energy-density objective. |
| `registry_settings` | Campaign-wide registry settings. Default: ``RegistrySettings()``. |
| `relax_settings` | Campaign-wide relaxation settings. Default: ``RelaxSettings()``. |
| `relax_backend` | Exact relaxation backend identifier. Default: ``"real"``. |
| `energy_settings` | Campaign-wide raw-energy settings. Default: ``EnergySettings()``. |
| `energy_backend` | Exact energy backend identifier. Default: ``"real"``. |
| `energy_convention` | Optional derived thermodynamic convention. Default: ``None``. |
| `energy_references` | Optional manual reference values paired with ``energy_convention``. Default: ``None``. |
| `dataset_settings` | Optional explicit dataset settings. When omitted, CALM selects the raw-energy or thermodynamic schema from the campaign. Default: ``None``. |
| `dataset_name_template` | Format string accepting ``{campaign}`` and ``{case}``. Default: ``"{campaign}_{case}_dataset"``. |
| `on_error` | Case-failure policy: ``"raise"``, ``"record"``, or ``"skip"``. Default: ``"record"``. |

**Key attributes:** `resolved_dataset_settings`

**Public operations**

- `validate() -> None`
- `to_dict() -> dict[str, Any]`
- `from_dict(value: Mapping[str, Any]) -> CampaignSettings`
