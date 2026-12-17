# Surfaces and terminations

<p class="calm-lede">Generate finite slabs from a bulk Material, inspect available face terminations, and explicitly choose the ordered contact surfaces for matching.</p>

## Generate and select

```python
import calm

material = calm.Material.from_ase(calm.tutorial_structure("lif"))
surfaces = calm.generate_surfaces(
    material,
    miller=(1, 0, 0),
    layers=4,
    vacuum=15.0,
)
surface_a = surfaces.one(termination_top="LiF", termination_shift=0)
print(surface_a.miller, surface_a.termination_top)
print(surface_a.vacuum_per_side, surface_a.vacuum)
```

`layers` selects the finite slab repeat count. `thickness` can be used instead
when a target normal span is preferable. They are alternative sizing modes.
Here `vacuum=15.0` adds 15 Å on each side. The last line reports that
padding and the 30 Å total gap between periodic slab images. Check that
the gap is sufficient for your calculator and calculated property.

For an A/B interface, CALM uses the selected **top face of A** and the selected
**bottom face of B** as one contact. Choose both faces explicitly:

```python
li2o = calm.Material.from_ase(calm.tutorial_structure("li2o"))
surface_b = calm.generate_surfaces(
    li2o, miller=(1, 0, 0), layers=4, vacuum=15.0
).one(termination_bottom="O", termination_shift=1)
```

`SurfaceCollection.one()` requires exactly one match and raises on no match or
ambiguity. Enumeration order is not a surface-stability ranking. CALM does not
infer the physically preferred cleavage or termination.

For a molecular crystal, [check which bonds the selected cut preserves](../understand/molecular-cuts.md).

If termination classification exhausts the stacking search, CALM could
not establish a periodic stacking translation within 96 repeats at
a fractional tolerance of 10⁻⁸. The error identifies the Miller indices
and the closest repeat, which still exceeds the tolerance. A finite
slab may still be geometrically possible. Check `miller` against the
standardized conventional basis in `material.conventional_atoms().cell`
before considering another orientation. Increasing the slab
thickness or vacuum does not change the classification bound.

## Use surfaces directly or save them

Standalone surfaces are ready for matching:

```python
search = calm.search_interfaces(surface_a, surface_b)
```

For a study that must be reopened, save the exact inputs:

```python
with calm.open_project("interface-study.calm") as project:
    project.save(material, name="lif")
    project.save(surface_a, name="lif-100-top-lif")
    project.save(li2o, name="li2o")
    project.save(surface_b, name="li2o-100-bottom-o")
```

You can omit `vacuum` when preparing slabs for matching. The default of 10 Å
per side applies to the standalone slab. The interface builder sets both
contact separations independently. For isolated energy references, choose
[`reference_vacuum` when evaluating the references](relax-evaluate.md#choose-and-calculate-references).

Setting `vacuum=0` retains the oriented bulk repeat. For some orientations
its third vector is tilted, and CALM requires a normal third vector for
interface construction. Keep the default padding in that case.
