---
name: calm-ui
description: Inspect or design CALM visual presentation for scientific plots, interactive selection, atomic structures, rich notebook output, tables and terminal displays.
---

# Check what the display communicates

Use the relevant renderer, its source data and actual output where available.
Start with `calm/viz/` or `examples/with_project/04_compare_saved_searches.py`.
Consult `sphinx-manual/source/conventions.rst` for scientific meaning and S09
in `design/project-redesign.md` for proposed features.

- **Figures.** Compare plotted values and population with the underlying
  rows. Distinguish sampled and interpolated values, missing observations,
  Pareto scope, reference conventions and units. Verify the selected point
  remains identifiable without color alone.
- **Interactions.** Follow a coincident point or lasso selection through a
  linked table. Compare exact occurrence identities and order with a mask on
  the full dataset. Zoom, binning and display sampling must preserve the
  underlying scientific population.
- **Structures.** Check orientation, element legend, periodic image choices
  and which faces meet at both contacts. Equal gaps can have different
  termination chemistry.
- **Presentation.** Check labels, contrast, clipping and readable typography
  at notebook, publication and narrow terminal sizes as applicable. Check
  user-provided axes, static headless output and vector or raster exports.
  Empty and failed states should explain what data is unavailable.

Inspect supplied renders visually. When rendering is authorized for the lead,
use disposable output and compare against the data. A source review cannot
establish pixel-level correctness or interactive behavior. Identify each
inspected view, the observed defect, its consequence and a reproduction step.
