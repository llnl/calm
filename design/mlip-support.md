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
