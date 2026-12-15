# Terminology

- **Material:** validated bulk structural state used to generate surfaces.
- **Surface:** finite oriented slab with an explicit Miller orientation,
  thickness, vacuum, and ordered top/bottom terminations.
- **Search:** bounded calculation over an ordered pair of surfaces.
- **Candidate:** one admitted coupled supercell correspondence; it is not yet
  an atomistic interface.
- **Candidate occurrence:** one candidate in one search population, identified
  by `occurrence_id`. Use this identifier for exact selection and joins.
- **Pareto candidate:** candidate not dominated under the search's saved
  geometric objectives. Pareto membership is not a thermodynamic ranking.
- **Interface:** fully periodic atomistic bicrystal constructed from one exact
  candidate occurrence and explicit strain, contact-gap, and registry settings.
- **Contact gap:** normal separation at one of the two junctions in the
  periodic bicrystal. The two gaps need not be equal.
- **Surface vacuum:** spacing between periodic images of an isolated surface;
  it is not the interface contact gap.
- **Raw energy:** calculator total potential energy for one exact structure.
- **Interfacial excess energy:** raw interface energy minus compatible strained
  bulk references, normalized by area and declared interface multiplicity.
- **Work of separation:** energy to cleave into compatible unrelaxed isolated
  surface references, under its declared convention.
- **Work of adhesion:** energy relative to independently relaxed fixed-cell
  isolated surfaces. It is distinct from excess energy and work of separation.
- **Project:** optional snapshot persistence and study-management object.
- **Termination:** explicit atomic composition and shift of one surface face.
- **Refinement:** finite search over declared strain partitions or registries.
- **Relaxation:** local optimizer evolution under a declared calculator and degrees of freedom.
- **Reference calculation:** compatible bulk or isolated-surface calculation used in a declared energy convention.
- **Derived quantity:** normalized energetic result calculated from raw and reference energies.
- **Dataset:** ordered validated population assembled from exact result evidence.
- **Campaign:** named declaration of cases and synchronous calculation stages.
- **Occurrence identifier (`occurrence_id`):** identifies one candidate's occurrence in one search population.
- **Built interface:** a constructed but unrelaxed interface; it is a starting geometry, not a stable-structure prediction.
- **Snapshot name:** immutable exact label bound to one stored scientific
  snapshot; use a new name when defining inputs change.
- **Export:** detached structure, CSV, or dataset bundle for use outside CALM;
  it does not replace the source object or snapshot.
- **Legacy database:** an older or incompatible project store. It is unsupported;
  CALM rejects it without migration or modification.
