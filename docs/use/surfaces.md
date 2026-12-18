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
)
surface_a = surfaces.one(termination_top="LiF", termination_shift=0)
print(surface_a.miller, surface_a.termination_top)
print(surface_a.generation["construction"])
```

`layers` selects the finite slab repeat count. `thickness` can be used instead
when a target normal span is preferable. They are alternative sizing modes.
By default CALM adds no vacuum. Read `thickness_A` for the actual atom span
and `cut_fractional` for the cut within one stacking step.
`parent_normal_repeat_order` counts the steps in the shortest exact normal
translation of the parent lattice. `parent_phase_steps` is the remainder
after dividing the slab's step count by that order. A zero remainder means
the parent lattice closes. It does not establish equivalent interface
chemistry or convergence with thickness.

For an A/B interface, CALM uses the selected **top face of A** and the selected
**bottom face of B** as one contact. Choose both faces explicitly:

```python
li2o = calm.Material.from_ase(calm.tutorial_structure("li2o"))
surface_b = calm.generate_surfaces(
    li2o, miller=(1, 0, 0), layers=4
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

## Build a dense periodic bicrystal

CALM keeps **c** perpendicular to
the **a–b** plane even for (111) layers that stack with a lateral offset.
The in-plane vectors **a** and **b** can meet at an oblique angle.

```python
import calm

cu = calm.generate_surfaces(calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=2).one()
ni = calm.generate_surfaces(calm.tutorial_structure("ni"), miller=(1, 1, 1), layers=2).one()
matches = calm.search_interfaces(cu, ni, max_principal_strain=0.07, max_supercell_index=3)
bicrystal = matches.best.build(alpha=0.5, gap=2.4, translation=(0.2, 0.35))
print(bicrystal.to_ase().cell)
```

Here the Cu top and Ni bottom are 2.4 Å apart. The Ni top and Cu bottom
are also 2.4 Å apart across the periodic boundary. Set `periodic_gap`
only to change the second spacing. For example, `cu` has two of the three
steps in an FCC (111) repeat. Its **c** axis is normal to the surface,
yet the parent stacking has not returned to its starting position.

## Export an isolated slab

Request padding explicitly for a separate surface calculation.

```python
isolated = calm.generate_surfaces(
    calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=2, vacuum=8.0
).one()
calm.export(isolated, "Cu111.POSCAR", metadata="json")
```

The POSCAR retains 8 Å on each side, giving 16 Å between periodic images.
The companion records the construction and exported atom order. With no
added padding, `surface.vacuum` can still include a natural interlayer
spacing across the cell boundary. Neither spacing sets the bicrystal gaps.

For work of separation or adhesion, CALM isolates the actual interface
blocks. [Set `reference_vacuum` when evaluating the references](relax-evaluate.md#choose-and-calculate-references).
It defaults to 10 Å per side, independent of surface generation.
