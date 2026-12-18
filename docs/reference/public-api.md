# Public API

The supported API is imported from top-level `calm`. Scientific operations
accept standalone immutable objects; a snapshot project is optional.

```python
import calm

lif = calm.Material.from_ase(calm.tutorial_structure("lif"))
li2o = calm.Material.from_ase(calm.tutorial_structure("li2o"))
surface_a = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4).one(
    termination_top="LiF", termination_shift=0,
)
surface_b = calm.generate_surfaces(li2o, miller=(1, 0, 0), layers=4).one(
    termination_bottom="O", termination_shift=1,
)
search = calm.search_interfaces(surface_a, surface_b)
```

To [follow a long calculation](../use/searches.md#follow-a-calculation),
use `calm.set_verbosity("progress")` in a script or
`with calm.verbosity("progress"):` around a single operation.

Generated references document exact constructors and returns:

- [Inputs and settings](api/inputs-settings.md)
- [Optional project operations](api/project.md)
- [Returned scientific objects](api/returned-objects.md)
- [Exceptions and utilities](api/exceptions-utilities.md)

Use [workflow guidance](../use/materials.md) for executable sequences and
[scientific interpretation](../understand/coherent-matching.md) for model
assumptions. Package implementation paths are not supported user import APIs.

Learn the complete progression with [Projects](../use/projects.md), which
explains optional persistence after standalone operations.
