# Optional snapshot projects

<p class="calm-lede">
Save and reopen exact scientific snapshots when persistence, campaigns, or datasets are useful. Standalone scientific operations do not require a project.
</p>

## Outcome

A project binds exact immutable names to supported scientific snapshots and their dependencies.

This chapter shows how to:

- create or reopen a project;
- inspect which workflow stages have been completed;
- use names and stable identifiers without guessing;
- trace the lineage of a result;
- recover safely when a project was created by an incompatible CALM version.

## When to use it

Use a project when saved snapshots, campaigns, or datasets help manage a study.
Standalone scientific operations and ASE exchange do not require persistence.

## Prerequisites

Choose a project directory that belongs to the study and is not used as a general output folder. The tutorial programs place their projects beneath `examples/work/`; a research project can live wherever your study data are managed.

```python
import calm

with calm.open_project("interface-study.calm") as project:
    project.save(interface, name="cu-ni-interface")
    restored = project.load("cu-ni-interface")
    print(project.names())
    print(project.lineage("cu-ni-interface").to_rows())
```

Opening the same path later reopens saved snapshots. New projects use
`calm.snapshot_project.v2`. Legacy databases are unsupported, including
earlier development projects. CALM rejects incompatible files without
migration or modification. Preserve the
original and rerun supported operations from retained scientific inputs into a
new snapshot project.

## Naming and lineage

Use names that communicate scientific role. Names are exact and immutable:
assign a new name when structures, operation settings, calculator, or reference
convention change. `lineage()` reports saved dependencies; it does not establish
physical correctness. Preserve external calculator model files and runtime
details separately.

### Inspect saved names and retrieve snapshots

```python
print(project.names())
material = project.load("Cu-EMT-optimized")
interface = project.load("cu-ni-interface")
```

`load()` uses exact saved names and returns the stored scientific object without rerunning calculations.

### Trace a result

```python
lineage = project.lineage(interface)
for row in lineage.to_rows():
    print(row)
```

Lineage describes the exact stored dependency graph for that object.

## Inspect the result

Project operations are intentionally explicit: `save`, `load`, `names`,
`lineage`, dataset construction, and campaign declarations. Scientific
operations themselves remain standalone.

## Interpretation

Project persistence communicates workflow continuity and lineage, not scientific correctness. Reopening a project does not establish that the termination, coherent cell, calculator, reference convention, or finite-size assumptions are physically appropriate.

## Common variations

### Export selected scientific objects

Export detached structures through ASE:

```python
atoms = project.load("Cu-EMT-optimized").to_ase()
atoms.write("exports/cu-optimized.extxyz")
```

Datasets provide a dedicated `export()` operation.

## Common problems

### A lookup matches multiple objects

Snapshot names are exact. Use `names()` and load the exact saved name; CALM does not silently choose an approximate match.

### The project is an older or incompatible project

Preserve the original directory unchanged. Create a new project with the current CALM version, then rerun the supported workflows from retained scientific inputs and exports. Do not edit project files in an attempt to convert the project manually.

### A project path exists but is not a CALM project

Choose an empty directory or the directory of an existing CALM project. Do not place a project inside a directory already used for unrelated files.

## Exact API

- [`open_project`, project state, and lineage](../reference/api/project.md)
- [Returned objects and lineage summaries](../reference/api/returned-objects.md)
- [Public exceptions](../reference/api/exceptions-utilities.md)
