---
hide:
  - navigation
  - toc
description: Find coherent matches between crystal surfaces and build periodic atomistic interfaces in Python.
---

<div class="calm-intro" markdown>
<div markdown>

# Coherent interfaces between crystals

<p class="calm-lede">How much must two crystals stretch to share a periodic cell? CALM is a Python library for finding lattice matches, comparing strain against atom count and building atomistic models.</p>

[Install CALM](install.md){ .md-button .md-button--primary }
[First interface](learn/first-interface.md){ .md-button }

[From bulk to interface](understand/index.md) · [Python API](reference/public-api.md)

</div>
<figure class="calm-figure calm-registry" markdown>

[![LiF(100) and Li₂O(100) viewed down the surface normal. Small Li dots and larger F dots form a tilted net. Oxygen rings form a square net. The outline marks one common cell.](assets/figures/site/lif-li2o-registry.svg)](assets/figures/site/lif-li2o-registry.svg)

<div class="registry-controls" hidden>
  <button type="button">Play</button>
  <label for="registry-x">Shift Li₂O</label>
  <input id="registry-x" type="range" min="0" max="1" step="0.01" value="0">
  <output for="registry-x">0.00</output>
</div>
<figcaption>LiF(100) meets Li₂O(100), viewed from above. Moving the oxygen plane by one cell width restores the same registry.</figcaption>
</figure>
</div>

## A match for LiF and Li₂O

<div class="calm-example" markdown>
<div markdown>

The smallest pairing puts one surface cell on each side. It takes just **20 atoms** but requires a principal logarithmic strain of **0.131**. With five LiF cells against four Li₂O cells, the strain falls to **0.019**.

After [installing CALM](install.md), run the example to build the second match. It uses two crystals shipped with CALM and runs in memory without a calculator or project.

</div>
<div markdown>

```python
import calm

a = calm.generate_surfaces(
    calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4
).one(termination_top="LiF", termination_shift=0)
b = calm.generate_surfaces(
    calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
).one(termination_bottom="O", termination_shift=1)

search = calm.search_interfaces(a, b, max_principal_strain=0.15)
match = search.top(1)[0]
interface = match.build(alpha=0.5, gap=1.5)
print(interface.n_atoms, round(interface.area_A2, 2))
```

```text
88 42.49
```

</div>
</div>

## What's in the cell?

The area of **42.49 Å²** belongs to one contact. Inside the cell, oxygen faces LiF.
At the periodic boundary, lithium faces the next LiF slab. Both gaps start at
1.5 Å. The coordinates are unrelaxed. See [strain and registry](understand/strain-registry.md#registry-coordinates) for the meaning of the shift.

- [Compare candidates](learn/compare-candidates.md) to see how much mismatch you can remove with a larger cell.
- [Choose surface terminations](use/surfaces.md) when starting from your own crystals.
- [Save and reopen a project](use/projects.md) to recover the same geometry later.
- [Calculate adhesion for Cu/Ni](learn/refine-relax-evaluate.md) with a calculator and separate surface references.

The search ranks geometry. Predicting [which interface is stable](reference/supported-scope.md) requires a physical model and an energy comparison.
