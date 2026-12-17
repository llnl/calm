# Datasets and campaigns

<p class="calm-lede">Use optional snapshot-backed datasets for explicit scientific joins and campaigns for repeated, declared project workflows.</p>

## Dataset from explicit results

Datasets and campaigns require the optional project extra. A dataset declaration
specifies source population, schema, grouping, units, split, and failure policy.
The project checks every source against its fixed potential. These examples
reopen the EMT project saved in [Relax and evaluate](relax-evaluate.md).
Even a dataset with relaxed completeness requirements must have enough
calculator evidence to verify the project potential.

```python
import calm

with calm.open_project("cu-ni-emt.calm") as project:
    relaxation = project.load("relaxation")
    adhesion = project.load("adhesion")
    raw = adhesion.energy
    from calm.types import LearningSample
    sample = LearningSample(relaxation, raw, adhesion)
    settings = calm.DatasetSettings(
        schema_version="calm.interface_learning.v1",
        features=(calm.DatasetFeature("area", "thermodynamic.normalization_area_A2", units="angstrom^2"),),
        targets=(calm.DatasetTarget("adhesion_J_m2", "thermodynamic.value_J_per_m2", units="J/m^2"),),
        group_by=("lineage.prototype",),
        split=calm.DatasetSplitSettings(train_fraction=1.0, validation_fraction=0.0, test_fraction=0.0),
    )
    dataset = project.create_dataset("cu-ni-learning-demo", [sample], settings=settings)
    dataset.validate().raise_for_errors()
    dataset.export("exports/cu-ni-learning", include_structures=True)
```

The example uses one group and assigns it to training only; it is not a
held-out assessment. Define leakage groups from the scientific relationships
that must not cross partitions. Dataset settings, group identity, and split
policy are saved with the dataset.

## Campaigns

Campaigns execute declared stages synchronously and save campaign reports. Use
them when several cases share a workflow policy, not as a prerequisite for an
ordinary standalone calculation.

```python
with calm.open_project("cu-ni-emt.calm") as project:
    adhesion = project.load("adhesion")
    interface = adhesion.energy.interface
    case = calm.CampaignCase(
        "cu-ni",
        interface.surface_a,
        interface.surface_b,
        initial_dataset_results=("adhesion",),
    )
    declaration = project.create_campaign(
        name="cu-ni-study",
        cases=(case,),
        settings=calm.CampaignSettings(
            stages=("dataset",),
            dataset_source="explicit",
            dataset_settings=calm.DatasetSettings("calm.thermodynamic.v1"),
            on_error="raise",
        ),
    )
    report = declaration.run()
```

Campaign names are immutable for their declarations. Use a new name if the
ordered cases, stages, settings, or calculator changes. Check each case status
and failure before interpreting aggregate comparisons.

Inspect the latest attempt without loading the calculated structures.

```sh
calm inspect cu-ni-emt.calm campaigns --campaign cu-ni-study --limit 20
```

A case is `completed` only when every declared stage has a successful
checkpoint with output. An `interrupted` stage recorded an interruption.
An `unfinished` stage has no complete checkpoint. A process that exits
abruptly may leave the attempt marked `running`. Check whether the original
worker is still active. A `not_run` stage was explicitly left out after a
failure. The same case statuses appear in `report.to_rows()` and CSV output
from `report.write_table("cases.csv")`.

To recover an interrupted, failed or partial campaign, reopen the project,
load its declaration and call `declaration.run(resume=True)`. Inspect
`stage.reused` and `stage.source_run_id` on each case's stage outcomes.
Verified successful stages retain their original results. Changed inputs,
settings, software or unavailable evidence require a fresh calculation.
Calculator reuse currently covers built-in ASE calculations. Pass
`resume=True, reuse=False` to deliberately recompute the stages.
Use `declaration.reports()` to compare attempts after reopening.

## Exports and compatibility

Dataset export produces a table and optional structures with a manifest and
checksums. These files describe the export; retain the source snapshots and
calculator inputs needed to reproduce calculations. Older project database
formats are unsupported: CALM rejects them without migration or modification.
Create a new snapshot project and rerun from retained scientific inputs.
