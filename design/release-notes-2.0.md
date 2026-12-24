# CALM 2.0 release notes

CALM 2.0 builds coherent periodic solid–solid interfaces from two ordered
crystal surfaces. New workflows can generate surfaces, search for matches,
and build exact selections in memory or persist them in a snapshot project.
The periodic bicrystal has two contacts with independently specified gaps.
Project selections retain the exact match occurrence, including ties.
POSCAR companions support verification of cell, structure and atom order.

## Highlights

- Prepare signed crystallographic cuts and select an explicit cut phase when
  automatic termination grouping does not expose the intended cut.
- Search individual and multiple orientation pairs, compare exact atom counts
  and mismatch, and filter candidates or visualize their Pareto front.
- Build the selected ordered bicrystal, partition strain, refine periodic
  registry and relax the model using a compatible calculator.
- Evaluate interfacial excess energy and work of separation with explicit
  compatible reference states and the two-contact area convention.
- Store named searches, exact occurrences, calculations and structure exports
  in a snapshot project, then reopen and extend the study without losing
  the recorded source identities.
- Follow the self-contained numbered lessons, workflow recipes and Sphinx
  manual. Geometric modeling, projects, tables and plots are included in
  the standard installation; optional energy providers have separate
  runtime requirements.

## Compatibility

The project API and workflow have changed since 1.0. Legacy databases
remain in their original format. Use the original CALM version to reopen
and export them, then start a separate 2.0 project if needed.
See the [migration guide](../sphinx-manual/source/migration.rst).

## Qualification scope

CPython 3.11–3.12 on macOS arm64 and Linux x86-64 passed fresh pip wheel
and source distribution installs on current and minimum dependency tracks.
Fresh Conda package installs passed on macOS arm64. Fresh Linux Conda
installs are deferred and unverified for 2.0. The Conda recipe and source
environment instructions remain available.

ASE EMT passed on both platforms. Native serial LAMMPS fixtures on macOS
arm64 covered LJ, EAM, a Cu ML-IAP single point and fixed-cell Cu/Ni EAM
adhesion. Linux ASE adapter checks passed. Native Linux LAMMPS execution
is deferred and unverified for 2.0. These fixture results establish
interoperability within the tested configurations. See the
[installation guide](../sphinx-manual/source/install.rst) and
[calculator support](../sphinx-manual/source/calculators.rst).

The Cu/Ni study reopened in both directions between macOS and Linux.
Both Linux interpreters reopened the Mac-created study. The Linux-created
study reopened in the four qualified macOS wheel and Conda installations.
All recovered the exact selected occurrence and verified the POSCAR
and companion. The return replay preserved the database and reproduced
both exported files byte for byte without matching or calculations.

The independent first-time scientist walkthrough is deferred until after
2.0. Installed example replays and technical review are complete.
Release approval, tagging and publication are separate decisions.
