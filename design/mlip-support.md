# Local MLIP work plan

Base `develop/v1.1` at b0bfe4a888ddc2ed4f9a37ff0707bf103b8c77b5.
The scientific historical baseline remains v1.0.0 (682e096). The feature branch is
`feature/mlip-support`. No release, campaign, schema or remote execution changes.

## Audit and decisions

- `Potential.to_spec()` feeds `CalculatorSpec`, the provider registry and
  operation-scoped borrowed/owned ASE runtimes. Keep built-in EMT and direct
  ASE intact. CALM retains optimizers, constraints, references and storage.
- The five host providers and `environments/calm.yml` describe installation
  and construction. Named MACE and GRACE loaders can fetch files, GRACE
  ignores device and CHGNet resolves a packaged alias. These paths supply
  no local Apple inference evidence. Keep the host extras separate.
- Use explicit registration through `Potential.isolated`. Run a local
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
  environment consolidation. Keep the six exact worker paths in the source environment
  contract when integrating host changes. Reconcile the guide, navigation,
  installation links and generated Potential signature with concurrent docs.
  Preserve the release hold.

## Native evidence

Apple M1 Max, 32 GiB, macOS 27.3 arm64. Host Python 3.12.16, ASE 3.30.0,
NumPy 2.5.5. Baseline b0bfe4a passed 92 focused checks before editing.
Use the [worker guide](../docs/reference/mlip-workers.md) for exact installation,
model sources, licenses and doctor commands. Worker script SHA-256
`6e05f334439e9c6e42154a9fe753922d5c8ddbe95bc2467b71eb222018de70a4`
from df93f1a. All nine cases below ran direct ASE and CALM evaluation,
six stress derivatives, fixed-cell relaxation and both surface references.
OMP and OpenBLAS thread counts were one. PyTorch MPS fallback was disabled.

The energy, largest absolute force component and maximum stress error
belong to the four-atom sheared Cu₃Ni fixture. Adhesion uses a separate
matched Cu/Ni (100) pair, two contacts, 1.5 Å starting gaps and a 0.03 eV/Å
force threshold. These are integration checks only.

| Checkpoint | Device | Model dtype | Energy (eV) | Max force (eV/Å) | Stress error (eV/Å³) | Adhesion (eV/Å²) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| CHGNet 0.3.0 | cpu | float32 | -17.88169479 | 0.3091459 | 1.86e-05 | 0.19093284 |
| CHGNet 0.3.0 | mps | float32 | -17.88169479 | 0.3091486 | 3.01e-05 | 0.19093281 |
| MACE-MP-0a small | cpu | float64 | -17.90857288 | 0.3958031 | 1.02e-10 | 0.19856559 |
| MACE-MP-0a small | mps | float32 | -17.90857315 | 0.3958032 | 1.63e-05 | 0.19856550 |
| GRACE-1L-OMAT | cpu | float64 | -16.64262836 | 0.4359937 | 1.40e-10 | 0.20123960 |
| SevenNet-0 11Jul2024 | cpu | float32 | -17.87152672 | 0.4100316 | 1.44e-05 | 0.20696216 |
| SevenNet-0 11Jul2024 | mps | float32 | -17.87152481 | 0.4100327 | 1.56e-05 | 0.20696212 |
| Allegro-OAM-L 0.1 | cpu | float32 | -17.98291102 | 0.4268986 | 3.53e-05 | 0.20186226 |
| NequIP-OAM-S 0.1 | cpu | float32 | -17.93673745 | 0.3889683 | 0.000114 | 0.18745726 |

Local artifact SHA-256 values follow. The last two identify locally compiled
TorchScript files. Recompilation can change the bytes.

- CHGNet 0.3.0 `d14ab7c0f093efe64b60a7bcd540bca10e74fb7f46c86108a079af60524659d1`
- MACE-MP-0a small `2ddb079cee0e131eaaf6912ba581b394551ead283e95c99cfe78c605d10b5736`
- GRACE-1L-OMAT inference archive `cc72ebdfd18e9a5c58da4b6ce654b3ccb14074779a296e6419312e5b9f168a13`
- GRACE-1L-OMAT SavedModel directory `d9fa56ff801fcd44fdd4bfd60a0d8878004e2b15657a01b16b92a6f553aa1f49`
- SevenNet-0 11Jul2024 `7052cb42b7b3be42b40b97fa0d21077a48c54b5548948fc4dcf346629f813c36`
- Allegro-OAM-L 0.1 `fd3d6452677f6c595ee893f737c1c5c216e4f5802e9fa64fe80c1d2366c36972`
- NequIP-OAM-S 0.1 `86bc5702b22c4368e374bc3cd598f51217c881ad5f3a11127a8080129f56bc0e`

Workers used NumPy 2.2.6 and SciPy 1.15.3. The PyTorch workers used torch 2.8.0.
MACE, CHGNet, SevenNet and GRACE used Python 3.11.18 and ASE 3.26.0.
MACE used e3nn 0.4.4. CHGNet used pymatgen 2026.10.24 and pymatgen-core
2026.10.31. SevenNet used e3nn 0.6.0 and torch-geometric 2.8.1.
GRACE used TensorPotential 0.6.2.2, TensorFlow 2.20.0, tf-keras 2.20.1
(Keras 3.16.0 also installed) and matscipy 1.2.0.
NequIP and Allegro used Python 3.12.16, ASE 3.30.0, e3nn 0.6.0 and
matscipy 1.3.1. The original ASE 3.26.0 pin failed the matscipy solve.
Both models use compiled CPU artifacts. No CUDA or MPS claim for this stack.

## Experimental FAIRChem integration

The dedicated native arm64 recipe built from conda-forge and PyPI in a
fresh prefix. Python 3.12.16, fairchem-core 2.27.0, PyTorch 2.13.0,
torchtnt 0.2.4, e3nn 0.6.0, ASE 3.30.0, NumPy 2.2.6 and SciPy 1.15.3
passed `pip check`. This profile accepts only local CPU float32 inference
checkpoints with `omat` and `single_point`. MPS is rejected. The
[worker guide](../docs/reference/mlip-workers.md#experimental-fairchem-uma-worker)
gives the setup, license links and repeat commands.

- Native integration used a **random one-layer eSCNMD test network** with
  the public FAIRChem loader. OMP and MKL used four threads, OpenBLAS and
  Accelerate one. The doctor with `--stress --untrained` agreed with direct
  ASE for energy, ordered forces and stress through both CALM paths. The
  maximum stress derivative error was 1.65e-6 eV/Å³. The direct ASE helper
  emitted a deprecated seed argument warning. Its defaults match the
  predictor's seed 41 and one worker.
- The same 100-atom Cu/Ni twist interface and occurrence used in the
  394ebdd benchmark ran two fixed-cell BFGS steps. It stopped at the step
  limit. Cell, PBC and atom order were preserved. A managed single point
  exported a path-free manifest. Verification matched the checkpoint and
  rejected a different serialization. No trained inference, convergence,
  speed, memory, adhesion or variable-cell claim follows from this test.
- An authorized local `uma-s-1p2p1.pt` remains necessary. Run the trained
  doctor, including stress and both adhesion references, before timing
  the 100-atom interface. No access request, credentials or model download
  were used. Keep this case out of the six-model comparison until tested.
- The shared worker script at 1885d29 has SHA-256
  `65be444acf069553f555749f8c9016386e82eb4ae868254242bb78eb6a23b298`.
  This changes all worker fingerprints. Use the original revision to replay
  earlier evidence. The six trained checkpoints above were tested with
  the prior worker hash. No trained checkpoint was retested for this change.

## Verification and remaining work

- CHGNet example and doctor passed from a fresh host. Managed calculation
  recomputed under `reuse=True` and its manifest matched. A standalone
  adhesion result reopened offline with the same value. Its missing managed
  software record correctly produced `unverifiable`, with matching weights.
- The worker rejects runtime drift, including a script edit between stages,
  missing or changed models and interrupted replies. Tests cover a moved
  checkpoint and an unregistered reader. The host-only ASE reuse check
  excludes all workers, including EMT.
- The user authorized local GRACE testing. The ASL still applies. The first
  run exposed late tf-keras selection. The repeat set `TF_USE_LEGACY_KERAS=0`
  on the host and verified `tf_use_legacy_keras=true` in the GRACE spec.
  The worker and direct ASE subprocess select tf-keras before importing
  TensorFlow. The reported results were unchanged and the backend warning
  cleared. TensorFlow still logged type promotion and CPU frequency warnings.
  The guide reports the repeat timing after cache creation. The exploratory
  first call took 53.92 s including initial imports and font cache setup.
  Retain the raw prediction checks for missing energy, forces and virial.
- In a separate GRACE check on the same four atoms, all 12 force components
  agreed with negative centered energy derivatives to 1.68e-10 eV/Å
  (displacements ±1e-5 Å, absolute limit 1e-6 eV/Å). A Hookean constraint
  between atoms 0 and 1 with `k=1.3` and `rt=1.0` matched one host-side
  force adjustment exactly. One worker served all calls and closed on exit.
- A managed GRACE Cu/Cu energy calculation exported a manifest without local
  paths. In a fresh process the manifest was unverifiable without registration,
  matched after re-extraction elsewhere and mismatched after adding a file.
  Construction also rejected the altered directory before model loading.
- TensorFlow Metal, native LAMMPS, Rootstock and remote deployment are outside
  this qualification. The guide lists the remaining upstream candidates.

## Integration notes

The integration of `feature/mlip-support` at 58d2957 with `develop/v1.1`
at 858308b retains the single `environments/calm.yml` host recipe and six
optional worker recipes. The installation guide links to the worker guide.
The site contract includes 27 authored pages and four generated API pages.
The merged calculator constructs the exact specification used for identity
evidence. Tests exercise host and isolated EMT with a conflicting calculator
override. The newer reference rules still require the converged interface
and both surface references to share the same potential. The release hold
remains in place. Trained UMA benchmarking is deferred.

For a repeat run from this checkout, use the guide's doctor commands,
`CALM_RUN_CALCULATOR_TUTORIAL=1 SPGLIB_OLD_ERROR_HANDLING=False python -m pytest -q --tb=short`,
`python -m mkdocs build --strict -d <temporary-site>`, Ruff on the changed
Python paths and the source environment and public API consistency checks.

## Local changes by commit

| Scope | Commits |
| --- | --- |
| Baseline and isolated ASE execution | `b36b588`, `b003232` |
| MACE, GRACE, CHGNet and SevenNet | `ea0f673`, `b7e4e4c`, `d44d8bc`, `39b6f20` |
| Missing GRACE predictions and NequIP/Allegro | `a08176b`, `df93f1a` |
| Live and saved identity, host-only reuse | `6c90d7a`, `472756b` |
| Worker recipe ownership and tests | `253631c`, `0501125` |
| Installation and native evidence for the first five models | `7b67b32` |
| GRACE backend selection and identity, native evidence | `5813058`, `394ebdd` |
| FAIRChem recipe, offline adapter and untrained check | `2252e96`, `1885d29` |

After GRACE qualification, all 2,835 tests passed including the opt-in EMT
tutorial. The strict MkDocs build, changed-path Ruff and both consistency
checks passed. The GRACE guide's Python example returned energy, forces and
stress from the new prefix. The worker prefix passed `python -m pip check`.
An earlier broken API fragment and incomplete disposable recipe fixture
were corrected before the clean run. The guide's first example and CHGNet
doctor ran from a new native science prefix. Repeated borrowed calculator
calls retained exact checkpoint evidence across a MACE to NequIP switch.

After the FAIRChem addition, 51 focused checks, 41 documentation and
packaging checks and all 2,837 suite tests passed with the tutorial enabled.
Strict MkDocs, Ruff and both consistency checks passed. The initial full run
saw Conda's temporary requirements file during installation and failed two
ownership checks. Rerunning after installation cleared both. The fixture
example now uses module execution to meet the public documentation contract.
FAIRChem's default cache was unwritable in a restricted session. The guide
selects a dedicated writable cache and that setup passed the offline check.
The fixture generator refused overwrite and the doctor rejected concurrent
`--untrained` and `--adhesion` options.
