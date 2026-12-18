# Local MLIP work plan

Base `develop/v1.1` at b0bfe4a888ddc2ed4f9a37ff0707bf103b8c77b5.
The scientific historical baseline remains v1.0.0 (682e096). Work only on
`feature/mlip-support`. No release, campaign, schema or remote execution changes.

## Audit and decisions

- `Potential.to_spec()` feeds `CalculatorSpec`, the provider registry and
  operation-scoped borrowed/owned ASE runtimes. Keep built-in EMT and direct
  ASE intact. CALM retains optimizers, constraints, references and storage.
- The five host providers and `environments/calm-*.yml` describe installation
  and construction. Named MACE and GRACE loaders can fetch files, GRACE
  ignores device and CHGNet resolves a packaged alias. These paths supply
  no local Apple inference evidence. Keep the host extras separate.
- Add explicit registration through `Potential.isolated`. Run a local
  interpreter probe, bind trusted paths only for this process and return an
  immutable Potential. Retain format, task, head, checkpoint SHA-256, settings,
  device, precision, adapter and package versions in its spec. Names, locations,
  timeout and display preferences are operational. Recheck on construction.
  A saved spec alone must never authorize executing an arbitrary interpreter.
- Scope one persistent JSON ASE worker per constructed calculator. Fail closed
  on startup, identity drift, unsupported properties, malformed output and
  deadlines. Compare direct and isolated triclinic ASE results and exercise
  fixed-cell work of adhesion through the public API.
- Put standalone worker recipes in a subdirectory separate from the host
  environment consolidation. Coordinate the single API signature, guide,
  navigation and environment links at integration. Preserve the release hold.

## Evidence and queue

Apple M1 Max, 32 GiB, native arm64 macOS 27.3. Baseline Python 3.12.16,
ASE 3.30.0, NumPy 2.5.5. With spglib exception mode, 92 passed in
`tests/unit/calculators tests/test_calculator_identity.py tests/test_calculators_*.py tests/public/test_potential_quiet.py tests/unit/interface/test_fixed_cell_adhesion.py`.

1. Isolation and EMT parity, failures, identity, cleanup and project round trip.
2. MACE, GRACE, CHGNet and SevenNet in separate osx-arm64 prefixes.
   CPU before optional acceleration. All checkpoint/device pairs unverified.
3. Inventory other frameworks and qualify additional bounded cases if viable.
4. Publish a dedicated install, doctor and timing guide with evidence by model.
   No variable-cell claim without stress derivatives. Rootstock and native
   LAMMPS deployment remain outside this local qualification.

Isolation passed 117 focused calculator, adhesion, architecture and generated
reference checks with native EMT CPU float64. Includes interrupted-request
cleanup, missing stress at call time, mismatched optimized sources, and a
disposable saved adhesion result. Local registrations keep independent
timeouts. Reconstructed specs use the latest matching local registration.

MACE-MP-0a small (Default, energy, 2ddb079cee0e131eaaf6912ba581b394551ead283e95c99cfe78c605d10b5736),
mace-torch 0.3.17, torch 2.8.0, ASE 3.26.0, Python 3.11.18.
Native CPU float64 and MPS float32 passed direct/CALM periodic energy and
force comparison and six centered stress derivatives. Maximum stress errors
1.03e-10 and 1.72e-5 eV/Å³ respectively. MPS requires conversion of doubles
before transfer. CPU Cu/Ni adhesion 0.19856559 eV/Å² and snapshot manifest
match. 128 focused tests passed. The original qualification-only location
was unsuitable for public installation. The source environment contract now
owns five exact paths under `environments/workers/` separately from the
four host recipes. Retain this list when integrating the base consolidation.

MACE MPS fixed-cell adhesion passed (0.19856565 eV/Å²). GRACE
TensorPotential 0.6.2.2 / TensorFlow 2.20.0 / tf-keras 2.20.1 resolved in
a Python 3.11 native pip dry run. CPU float64 segment_sum SavedModel adapter
tested with mocks only, 21 isolated and manifest tests passed. Package and
foundation weights use ASL. Local inference pending confirmation of eligible
use. No weights fetched, no TensorFlow Metal support.

CHGNet 0.4.2 with packaged MPtrj 0.3.0 only, float32 CPU and MPS,
torch 2.8.0. Direct ASE parity, six stress derivatives (max error
1.86e-5 eV/Å³) and fixed-cell adhesion (0.19093284 eV/Å²) passed on both.
Upstream warns about tensor-to-scalar conversion in volume setup. Doctor
now normalizes NumPy scalar energies for JSON. 16 focused tests passed.

SevenNet-0 11Jul2024 (sevenn 0.13.0, torch 2.8.0, e3nn 0.6.0,
torch-geometric 2.8.1) passed CPU and MPS float32 direct ASE parity, stress
derivatives (max error 1.57e-5 eV/Å³), fixed-cell Cu/Ni adhesion
(0.20696216 and 0.20696208 eV/Å²). Standard backend only. No D3,
CUDA tensor-product kernels or LAMMPS. 13 isolation checks passed.

Review found that TensorPotential 0.6.2.2 can substitute zeros for absent
model outputs. Guard raw per-call energy, forces and virial before caching
and reject incomplete cells for GRACE stress. Mock missing-output and real
EMT rank-deficient stress cases passed (7 focused).

Extended the CPU profile to locally compiled NequIP-OAM-S 0.1 and
Allegro-OAM-L 0.1, distinct CC BY 4.0 Zenodo artifacts. NequIP 0.19.2,
nequip-allegro 0.8.3 and matscipy 1.3.1 use ASE 3.30.0 after the 3.26.0
pin failed resolution. Both compiled for CPU TorchScript and passed
direct ASE parity plus stress derivatives, with float32 model metadata.
NequIP adhesion 0.18745726 eV/Å². No MPS or CUDA claim. 69 calculator,
manifest and import tests passed. Changing worker code during an initial
run correctly invalidated the registration. Reran on the fixed script.

Allegro CPU fixed-cell adhesion passed (0.20186226 eV/Å²). Quality
review follow-up protects the live worker spec from reassignment and
checks relocated and altered model bytes plus reading a manifest and
project in a fresh unregistered process. Two targeted checks passed.
