CALM documentation figure tools
=================================

Getting started publishes six tutorial-owned SVG figures. Run these commands
to regenerate the images and check that the committed copies match.

    python engineering/documentation/figures/generate_tutorial_figures.py
    python engineering/documentation/figures/generate_tutorial_figures.py --check

Write the same figures to an explicit preview directory:

    python engineering/documentation/figures/generate_tutorial_figures.py \
      --output-dir /tmp/calm-tutorial-figures

The User guide publishes six static comparisons. Run

    python engineering/documentation/figures/generate_guide_figures.py
    python engineering/documentation/figures/generate_guide_figures.py --check

guide_views.py builds the conventional and primitive copper cells, three
oxide terminations, the Cu(111) stacking series, the Mg/ZnO correspondences
and both contact-gap settings. In the four-plane control, align Ni on the
same Cu top site before checking the boundary. For the fixed-cell view,
capture_cu_ni.py records the registry minimum before relaxation alongside
the relaxed target. Use minimum-image displacements for the arrows.
atom_views.py uses ASE to project the structures into the vector drawings.

Theory publishes twenty-two SVG figures, including manual comparisons.
crystal_diagrams.py projects the positive (100) face of the LiF cube, checks
two O–Li images with diagnose_molecular_cut and shows the two 88-atom
correspondences before strain sharing. The reference-state diagram reads
the strained conventional cells and freshly cleaved slabs captured in
cu_ni.json, alongside the relaxed structures. The displayed bulk totals
are weighted to the joined cell composition.
The static cut, paired grids with strain curves and two contact windows
are drawn by theory_views.surface_cuts, theory_views.strain_partition
and interface_views.contact_view. Run both generators above and below.
The cut panels align the same nine planes, the grid panels share a scale,
and the contact panels use the same normal and magnification.
Their public inventory and page ownership are defined by:

    engineering/documentation/figures/generate_understand_figures.py

Regenerate or validate the committed theory figures:

    python engineering/documentation/figures/generate_understand_figures.py
    python engineering/documentation/figures/generate_understand_figures.py --check

Write the same figures to an explicit preview directory:

    python engineering/documentation/figures/generate_understand_figures.py \
      --output-dir /tmp/calm-understand-figures

The lower-level scientific and lattice generators remain reusable source
recipes. They write to the ignored `build/documentation-figures/` tree by
default; the dedicated tutorial, guide, theory, and site generators are the only
owners of shared figure assets.

Preview the complete scientific recipe set:

    python engineering/documentation/figures/generate_scientific_figures.py

Generate or validate candidate lattice recipes in the build tree:

    python engineering/documentation/figures/generate_lattice_figures.py
    python engineering/documentation/figures/generate_lattice_figures.py --check

Generate a specific lattice recipe into an explicit directory:

    python engineering/documentation/figures/generate_lattice_figures.py \
      --only coupled-common-cell \
      --output-dir /tmp/calm-lattice-figures

List all maintained lattice recipes:

    python engineering/documentation/figures/generate_lattice_figures.py --list

The figure tools use repository-owned Python code and do not add runtime
requirements to CALM's public package.

Regenerate or validate the registry view in the strain and registry chapter:

    python engineering/documentation/figures/generate_site_figures.py
    python engineering/documentation/figures/generate_site_figures.py --check

LiF/Li₂O illustrations
----------------------

Use the environment in environments/calm.yml with the checkout installed.
interface_views.py builds the first example through the public CALM API. It
projects the two contacting planes along the normal for the registry view
and shows both contact windows along the second in-plane vector for the
first lesson. tutorial_structures.py renders the complete periodic cell
using ASE's image-plane projection. SVG circles are drawn from back to
front, with site order preserved within a depth plane. Radii distinguish species. The comparison plot and six square
nets use the second lesson's search. The two 224-atom matches coincide
on the plot. The grids show the first of those matches in rank order.

To experiment with Inkscape, write preview copies outside the public tree.

    python engineering/documentation/figures/generate_site_figures.py --output-dir /tmp/calm-site-figures
    inkscape /tmp/calm-site-figures/lif-li2o-registry.svg

The Layers panel separates LiF, the oxygen plane and the common cell. Test
line weights or label positions on the copy. Apply refinements in Python
and regenerate the committed SVG so --check can reproduce it.

The registry figure uses the linked SVG as its static and print view. When served
over HTTP, sphinx-manual/source/_static/figures.js translates the oxide layer by the
slider fraction times its data-period in SVG units. Keep the oxide ID,
period and neighboring images together. Check shifts 0, 0.25 and 1 with
the HTTP preview in sphinx-manual/README.md. The first and last views should coincide. Motion
starts on request only. In reduced-motion mode the slider remains available.

The Cu/Ni structure views and energy diagram use the same recorded
lesson 03 calculation. See “Reproduce the Cu/Ni walk” below. Project
the joined cell and both relaxed references with ASE at the same scale.
The 4 × 3 in-plane repeats help expose the stacking. Keep energies per
original cell. Compare the sum of the slab energies minus the joined
energy, divided by twice the contact area, to work-of-adhesion.csv.
Regenerating SVGs never runs an atomistic calculator.

Theory and algorithm sequences
------------------------------

Run generate_understand_figures.py in the installed CALM environment. The
generator uses theory_views.py and interface_views.py. It runs the geometry
examples and the small integer, metric and matching kernels locally.

The eight frames of lif-li2o-build.svg come from worked_example.py. The
first two project the packaged bulk cells and the selected four-step
slabs. Frame 4 enumerates the two winning indices and highlights the
representative HNFs in the candidate’s source provenance. The plan views
use the chosen integer matrices to tile the contact planes. Boundary
images close each square. The side view draws the 88 atoms of the exact
build once and adds a pale copy of the next plane. The drawing scale
changes between views. Atom radii distinguish species.

The browser reads data-summary for the captions. On the last three
forward steps it animates the rotations, strain sharing and stacking
using data-from and data-pivot. These transitions illustrate construction
and do not represent a relaxation trajectory. Static exports and reduced
motion show the endpoint of each operation.
The SVG filenames retain existing links from earlier versions of the manual.

* Compare the Li₂O projection with both shifts of the four-step slab. Check
  the positions of the two outer cuts against half the interplane distance.
  The carbonate view uses the declared bonds of the synthetic example on
  sphinx-manual/source/molecular.rst. Keep those inputs together.
* The six index-five LiF patterns use the column HNF enumeration. The last
  two frames compare the selected form with its Gauss-reduced basis on the
  same lattice before rotation. The separate rectangle example reads
  correspondence kernel counts and checks them against the column bands.
* The Pareto plot follows all 60 matches in lesson 01 by size. The square
  and rectangle each cost 88 atoms. The strain plot uses 21 builds of that
  square. The contact comparison builds both occurrences at the endpoints
  and midpoint. It rotates the rectangle for display and includes repeated
  sites on the far edges. No calculator runs in these examples.
* oblique.py selects one of the three 136-atom cells by both integer maps
  in lesson 01. The edge comparison and stretch ellipse use the unstrained
  bases in the aligned frame. The angle sweep includes both cell edges, the
  two diagonals and both principal directions. The contact views use 21
  separate builds. Compare each A direction with its mapped B direction.
  The two sets of singular vectors live in different reference planes.
  In square-oblique-strains.svg a single layer holds both contact views
  and the markers on all four plots at one alpha. Select both pairs by
  their ordered matrices. Keep the length and strain scales identical.
  Plot the square's coincident modes once. Preserve the full A-to-B
  correspondence for the other two traces even as their signs change
  between slabs.
* square-oblique-registry.svg uses the same two occurrences at alpha 0.5.
  Each contact supplies its own column basis in Å and tiled atoms from
  the zero-shift build. The static view uses q = (0, 0.25). On the served
  page the two sliders translate the oxide layers and the displacement
  markers together. Check the periodic images at both endpoints and at
  (0, 0.5), where only the square oxygen pattern repeats. A half-step
  along the first vector restores both patterns. The lower diagrams show
  Xq before wrapping. For a static frame use oblique.compare_registry(q1, q2).
* registry-energy-landscapes.svg reuses the two contact layers. Each
  marker selects a single energy-grid node. The map tiles have 32 colours
  and the embedded readouts use integer micro-eV per square Å, rounded
  after subtracting each cell's sampled minimum and dividing by twice
  its own area. The axes meet periodically at the seams.
* The Cu/Ni registry walk and energy comparisons use cu_ni.json. This small data
  file contains the evaluated proposals and scores, acceptance evidence,
  saved states and CALM energy components from lesson 03. It contains no
  project snapshots or calculator settings from the local machine.

Reproduce the LiF/Li₂O energy maps
-----------------------------------

Routine site builds and tests read lif_li2o_registry.json without loading
TensorFlow or the model. To repeat the calculation, use a separate CALM
environment with the science and grace extras. Match the versions recorded
in the file, including tensorpotential 0.6.2.2. The provider downloads the
GRACE-1L-OMAT SavedModel on first use if missing. Check its terms and the
recorded SHA-256 digests. Never substitute a differently named model.

    PYTHONPATH=. SPGLIB_OLD_ERROR_HANDLING=False TF_NUM_INTRAOP_THREADS=4 \
      TF_NUM_INTEROP_THREADS=1 python engineering/documentation/figures/capture_registry_energy.py \
      /tmp/lif_li2o_registry.json

The integer triples in samples_eV and checks_eV use column index i, row
index j and the raw single-point total in eV. Divide i and j by grid to get
q1 and q2. The separate minimum_patch_q1_q2_eV rows use actual fractional
coordinates. They test finer spacing near a sampled minimum and do not
change the displayed grid. Compare the ordered maps, geometry digests,
calculator, direct checks and energy differences before replacing data.
The capture records occurrence identifiers for provenance. Rendering
matches the ordered cells and zero-shift atom geometry, since numerical
libraries can change the search record without moving an atom appreciably.
The square scan retains its capture digest and recorded energies. Its
canonical geometry digest binds rendering to the newer in-plane image
convention. The cell, species order, slab membership and positions modulo
in-plane lattice translations were checked against the captured geometry.
Keep model files outside the repository.

Reproduce the Cu/Ni walk
------------------------

To reproduce cu_ni.json, install the project extra and use fresh paths.
The calculation uses ASE EMT and requires no external weights. The capture
command opens the example project read-only. It evaluates all three
conventions on the same relaxed target and checks the saved adhesion.
The relaxed_structures entries store species, cell vectors and positions
in Å from the saved adhesion result. Keys joined, a and b identify the
bicrystal, Cu slab and Ni slab respectively.

    python examples/recipes/scan_partition.py
    python engineering/documentation/figures/capture_cu_ni.py \
      examples/recipes/outputs/refine-relax-evaluate/refine-relax-evaluate.calm /tmp/cu_ni.json
    diff -u engineering/documentation/figures/cu_ni.json /tmp/cu_ni.json

Inspect any changes in the walk, convergence and reference values before
updating the record and captions. Floating-point details and the registry
sequence can depend on the calculator version. The manual records one run.

Each stepwise SVG has a named layer per frame. Exactly one is visible in
the static image. The others have display="none". On a served page,
sphinx-manual/source/_static/figures.js selects layers using data-frame and supplies
the slider value description from data-summary. Use the calm-steps class
on the Sphinx figure for manual stepping. Verify the first and last states,
keyboard stepping and print. Do not add timers or animated transitions.
Keep a meaningful default frame, caption and alt text for static viewing.

Export a single frame with Inkscape
-----------------------------------

In the Layers and Objects panel, hide the visible frame layer and show
the one you want. Leave the common axes and legend visible. The following
Inkscape 1.4.4 command exports the rejected Cu/Ni proposal at step 6.
Run it from the checkout root. It changes visibility in memory and writes
only the PNG to a fresh directory.

    preview=$(mktemp -d)
    inkscape docs/assets/figures/understand/registry-translation-torus.svg \
      --actions='select-by-selector:[data-frame];object-set-attribute:display,none;select-clear;select-by-selector:[data-frame="Step 6"];object-set-attribute:display,inline;select-clear;export-filename:'"$preview"'/step-6.png;export-do'

For a different sequence, use its SVG path and the exact layer label in
place of Step 6. Keep the generated SVG as the source for the manual.
An exported PNG shows the selected state without the browser controls.
