ML potentials on Apple Silicon
==============================

**Check a local worker**
   Run the doctor before sending structures to a separate model environment. :ref:`Doctor and benchmark <sec-workers-run-the-doctor-and-benchmark>`.

**Compare calculator evidence**
   Record the effective model and worker configuration with the calculation. :doc:`ASE calculators and potentials <calculators>`.

.. _sec-workers-purpose:

Purpose
-------

Run CALM in one Python session and keep each machine-learned interatomic potential (MLIP) in its own local Conda prefix. Start with **CHGNet on CPU**. The pinned package contains the checkpoint and the four-atom test took less time on CPU than on MPS on our Mac. Use your own system size to choose a device.

.. _sec-workers-what-ran:

What ran
--------

Supported here means that the named checkpoint passed the CALM tests below on an Apple M1 Max with 32 GiB, native arm64 macOS 27.3. Each passing case produced periodic energy and forces matching direct ASE, nonzero stress checked by finite differences, and converged fixed-cell Cu/Ni adhesion references. These checks establish interoperability on this fixture. Assess accuracy separately for your chemistry.

The six trained models were tested with the worker in revision ``394ebdd``. Adding FAIRChem changed the shared worker hash. Use the original revision for exact replay and rerun the doctor before making new comparisons.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Checkpoint and task
     - Worker package
     - CPU
     - Apple MPS
     - Weight source and terms
   * - MACE-MP-0a small, ``Default`` head
     - ``mace-torch==0.3.17``
     - float64
     - float32
     - `ACEsuit <https://github.com/ACEsuit/mace-foundations>`__, public MIT model and `MIT code <https://github.com/ACEsuit/mace>`__
   * - GRACE-1L-OMAT, ``segment_sum`` SavedModel
     - ``tensorpotential==0.6.2.2``
     - float64
     - Unsupported here
     - `Public inference weights <https://huggingface.co/AMS-ICAMS-RUB/grace-foundation-models>`__, :ref:`academic non-commercial terms <sec-workers-grace>` for code and weights
   * - CHGNet 0.3.0 MPtrj, ``efsm``
     - ``chgnet==0.4.2``
     - float32
     - float32
     - Packaged, `modified BSD terms <https://github.com/CederGroupHub/chgnet/blob/main/LICENSE>`__
   * - SevenNet-0, 11 July 2024, single fidelity
     - ``sevenn==0.13.0``
     - float32
     - float32
     - `Packaged checkpoint <https://sevennet.readthedocs.io/en/latest/user_guide/pretrained.html>`__, `MIT code <https://github.com/MDIL-SNU/SevenNet>`__
   * - `NequIP-OAM-S 0.1 <https://www.nequip.net/models/mir-group/NequIP-OAM-S%3A0.1>`__, ASE TorchScript
     - ``nequip==0.19.2``
     - float32 model
     - Unsupported here
     - Public CC BY 4.0 weights, `MIT code <https://github.com/mir-group/nequip>`__
   * - `Allegro-OAM-L 0.1 <https://www.nequip.net/models/mir-group/Allegro-OAM-L%3A0.1>`__, ASE TorchScript
     - Same stack with ``nequip-allegro==0.8.3``
     - float32 model
     - Unsupported here
     - Public CC BY 4.0 weights, `MIT code <https://github.com/mir-group/allegro>`__

No authentication was needed for these six checkpoints. The :ref:`experimental FAIRChem UMA worker <sec-workers-experimental-fairchem-uma-worker>` has a separate offline test with random weights. CALM distributes no weights. Retain attribution and review the terms of any artifact before redistribution. For `CC BY 4.0 <https://creativecommons.org/licenses/by/4.0/>`__ artifacts, credit the authors, link the license and indicate modifications when sharing. The packaged CHGNet and SevenNet tests use the files in their official wheels. We did not establish separate redistribution rights for those weights. Other checkpoints, heads, library versions and hardware remain unverified.

.. _sec-workers-install-and-run-the-first-calculation:

Install and run the first calculation
-------------------------------------

From the root of a checkout containing ``Potential.isolated``, use a native arm64 Conda installation and new prefix paths. The recipes use conda-forge and pip packages from PyPI. You can also activate your existing CALM environment and skip the host creation and installation steps. Keep the host active while creating workers. For a different model, stop after the host import check and choose a :ref:`tested worker <sec-workers-other-tested-workers>`.

.. code-block:: bash

   export ROOT="$HOME/calm-mlip"
   export PIP_INDEX_URL=https://pypi.org/simple
   mkdir -p "$ROOT"
   conda env create --platform osx-arm64 -p "$ROOT/host" -f environments/calm.yml
   conda activate "$ROOT/host"
   python -m pip install -e . --no-deps
   python -c 'import platform, calm; print(platform.machine(), calm.__file__)'

   conda env create --platform osx-arm64 -p "$ROOT/chgnet" -f environments/workers/chgnet-osx-arm64.yml
   "$ROOT/chgnet/bin/python" -m pip check
   export CHG="$ROOT/chgnet/lib/python3.11/site-packages/chgnet/pretrained/0.3.0/chgnet_0.3.0_e29f68s314m37.pth.tar"

Use the directory containing ``bin/python`` as ``prefix``. Find an existing prefix with ``conda env list``. CALM runs its interpreter directly, without activating it or installing CALM there.

.. code-block:: python

   import os
   from pathlib import Path
   import calm

   root = Path(os.environ["ROOT"])
   potential = calm.Potential.isolated(
       "chgnet", prefix=root / "chgnet", checkpoint=os.environ["CHG"],
       device="cpu", dtype="float32",
   )
   cu = calm.Material.from_ase(calm.tutorial_structure("cu"))
   result = cu.single_point(potential=potential, properties=("energy", "forces", "stress"))
   print(result["properties"]["energy"], result["units"])
   print(result["calculator"]["spec"])

For a model-free check, use ``calm.Potential.isolated("ase", prefix=sys.prefix)`` after importing ``sys`` in the host. Ordinary ``calm.Potential("ase", "EMT")`` runs in-process. Experts can still supply a live ASE instance with ``calculator=`` instead of ``potential=``.

.. _sec-workers-run-the-doctor-and-benchmark:

Run the doctor and benchmark
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

The checkout provides a small benchmark and an independent direct ASE invocation in the selected prefix. Run CPU first. Request MPS explicitly in a separate run.

.. code-block:: bash

   export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTORCH_ENABLE_MPS_FALLBACK=0
   python -m engineering.qualification.mlip_doctor chgnet --prefix "$ROOT/chgnet" --checkpoint "$CHG" --dtype float32 --stress --adhesion
   python -m engineering.qualification.mlip_doctor chgnet --prefix "$ROOT/chgnet" --checkpoint "$CHG" --dtype float32 --device mps --stress --adhesion

The doctor prints the resolved spec, maximum stress disagreement, total energy, largest force component, timings and adhesion in eV/Å². Omit ``--adhesion`` for a shorter check. ``--stress`` tests all six ASE components against centered cell derivatives at fixed fractional coordinates. The displacement gradients are 0.001 for float32 and 0.00001 for float64. Absolute stress limits of 0.0003 and 0.000001 eV/Å³ respectively allow for energy subtraction at each precision. Direct energy and force agreement limits are 0.00002 for float32 and 1e-9 for float64, in eV and eV/Å. A failed check stops the command. The packaged models use their official names for the direct cross-check.

For a four-atom sheared Cu₃Ni cell, cold time includes registration, hashing, process startup, model loading and the first energy and force call. Warm time is the median of five further evaluations with the ASE cache cleared on the same worker. The first few iterations can include compilation. The command reports each sample. Disk and OS caches may already be warm. Repeat in fresh processes before making speed comparisons. These are single-run observations. MACE uses different precisions across devices.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Model
     - CPU cold (s)
     - CPU warm (ms)
     - MPS cold (s)
     - MPS warm (ms)
   * - CHGNet
     - 1.59
     - 26.3
     - 2.04
     - 84.5
   * - MACE
     - 4.06
     - 32.8
     - 3.17
     - 54.5
   * - GRACE
     - 8.22
     - 7.1
     - —
     - —
   * - SevenNet
     - 3.81
     - 39.7
     - 4.42
     - 99.7
   * - NequIP
     - 3.34
     - 5.4
     - —
     - —
   * - Allegro
     - 4.34
     - 751.0
     - —
     - —

.. _sec-workers-other-tested-workers:

Other tested workers
--------------------

Install only the ones you need. Store checkpoints outside the checkout. Download explicitly while online and check the digest before loading. Use a trusted interpreter and trusted artifacts. Model loaders can execute code. The subprocess separates dependencies and provides no security sandbox.

.. _sec-workers-mace:

MACE
^^^^

.. code-block:: bash

   conda env create --platform osx-arm64 -p "$ROOT/mace" -f environments/workers/mace-osx-arm64.yml
   export MACE="$ROOT/small.model"
   curl -fL 'https://github.com/ACEsuit/mace-mp/releases/download/mace_mp_0/2023-12-10-mace-128-L0_energy_epoch-249.model' -o "$MACE"
   echo "2ddb079cee0e131eaaf6912ba581b394551ead283e95c99cfe78c605d10b5736  $MACE" | shasum -a 256 -c - &&
   python -m engineering.qualification.mlip_doctor mace --prefix "$ROOT/mace" --checkpoint "$MACE" --stress --adhesion

Use ``family="mace"`` and ``head="Default"``. Append ``--device mps --dtype float32`` for the MPS doctor. On MPS, the worker casts the published double-precision weights on CPU before transfer. Inference runs on the requested device. The upstream PyTorch loader warns about full model deserialization. A named host loader such as ``Potential.mace()`` can use an upstream download path. For offline work use ``Potential.isolated`` with the exact local file.

.. _sec-workers-sevennet:

SevenNet
^^^^^^^^

.. code-block:: bash

   conda env create --platform osx-arm64 -p "$ROOT/sevennet" -f environments/workers/sevennet-osx-arm64.yml
   export SEVEN="$ROOT/sevennet/lib/python3.11/site-packages/sevenn/pretrained_potentials/SevenNet_0__11Jul2024/checkpoint_sevennet_0.pth"
   python -m engineering.qualification.mlip_doctor sevennet --prefix "$ROOT/sevennet" --checkpoint "$SEVEN" --dtype float32 --stress --adhesion

Use ``family="sevennet"`` with float32 and optionally ``--device mps``. The standard `ASE backend <https://sevennet.readthedocs.io/en/latest/user_guide/ase_calculator.html>`__ warns that optional tensor product acceleration is off. No D3, CUDA extensions or native LAMMPS were tested. CHGNet warns when PyTorch converts its volume tensor to a scalar. Both models passed the independent stress check on this fixture.

.. _sec-workers-nequip-and-allegro:

NequIP and Allegro
^^^^^^^^^^^^^^^^^^

The two models share a `NequIP ASE loader <https://nequip.readthedocs.io/en/latest/integrations/ase.html>`__. Select **one** `Zenodo package <https://zenodo.org/records/18775904>`__ and compile on the target machine. To use Allegro, set ``MODEL=Allegro-OAM-L-0.1`` instead. The download sizes are 5.6 MB and 80.7 MB respectively. Keep the original package, compiler versions and compiled file.

.. code-block:: bash

   conda env create --platform osx-arm64 -p "$ROOT/nequip" -f environments/workers/nequip-osx-arm64.yml
   MODEL=NequIP-OAM-S-0.1
   case "$MODEL" in
     NequIP-OAM-S-0.1) SHA=63d4bafd872850a014fd21dedeea416b61173a17750dee0b2b8dd2b126f407aa ;;
     Allegro-OAM-L-0.1) SHA=3f0d3ca7bb136d4c2ee76278170fcbe756436f037e16c673a86e2c57d271c64e ;;
   esac
   curl -fL "https://zenodo.org/records/18775904/files/$MODEL.nequip.zip" -o "$ROOT/$MODEL.nequip.zip"
   echo "$SHA  $ROOT/$MODEL.nequip.zip" | shasum -a 256 -c - &&
   "$ROOT/nequip/bin/nequip-compile" "$ROOT/$MODEL.nequip.zip" "$ROOT/$MODEL.nequip.pth" --mode torchscript --device cpu --target ase &&
   python -m engineering.qualification.mlip_doctor nequip --prefix "$ROOT/nequip" --checkpoint "$ROOT/$MODEL.nequip.pth" --dtype float32 --stress --adhesion

Use ``family="nequip"`` with the compiled file in each case. CALM checks the embedded model precision and requires unique element symbols as type names. A different compiled digest creates a distinct identity, including when recompilation changes artifact bytes. This CPU route excludes CUDA-specific compiler options.

.. _sec-workers-grace:

GRACE
^^^^^

**Check eligibility before installing or downloading.** CALM's MIT license covers CALM. The `Academic Software Licence (ASL) <https://github.com/ICAMS/grace-tensorpotential/blob/master/LICENSE.md>`__ governs TensorPotential and the `GRACE weights <https://huggingface.co/AMS-ICAMS-RUB/grace-foundation-models>`__. Section 13 covers academic non-commercial research at qualifying institutions, including governmental institutions, and excludes fee-based services and commercial product or service development. Check the specific work with your institution. The model repository treats download or use as agreement. CALM bundles neither TensorPotential nor its weights.

For eligible users, the commands below fetch the pinned 26.8 MB inference archive. Use a fresh model directory. For offline use, point ``GRACE_DIR`` at an existing trusted, self-contained directory containing ``saved_model.pb``, variables and metadata, then run only the doctor command with your existing prefix.

.. code-block:: bash

   conda env create --platform osx-arm64 -p "$ROOT/grace" -f environments/workers/grace-osx-arm64.yml
   "$ROOT/grace/bin/python" -m pip check
   export GRACE_DIR="$ROOT/GRACE-1L-OMAT"
   archive="$ROOT/GRACE-1L-OMAT-model.tar.gz"
   curl -fL 'https://huggingface.co/AMS-ICAMS-RUB/grace-foundation-models/resolve/9b5fcdf4c84c3e9aae637697aea52c35a4654041/models/GRACE-1L-OMAT-model.tar.gz' -o "$archive" &&
   echo "cc72ebdfd18e9a5c58da4b6ce654b3ccb14074779a296e6419312e5b9f168a13  $archive" | shasum -a 256 -c - &&
   test ! -e "$GRACE_DIR" && tar -xzf "$archive" -C "$ROOT" &&
   python -m engineering.qualification.mlip_doctor grace --prefix "$ROOT/grace" --checkpoint "$GRACE_DIR" --stress --adhesion

Supply the extracted directory as ``checkpoint``. CALM hashes the files and relative paths inside that directory, so the recorded model digest differs from the archive checksum. Keep the directory free of symlinks and extra files.

.. code-block:: python

   import os
   from pathlib import Path
   import calm

   grace = calm.Potential.isolated(
       "grace", prefix=Path(os.environ["ROOT"]) / "grace",
       checkpoint=os.environ["GRACE_DIR"], device="cpu", dtype="float64",
   )
   cu = calm.Material.from_ase(calm.tutorial_structure("cu"))
   result = cu.single_point(potential=grace, properties=("energy", "forces", "stress"))
   print(result["properties"]["energy"], result["units"])

The worker uses TensorFlow 2.20.0 with tf-keras 2.20.1 and disables GPU visibility. TensorFlow Metal is unsupported here. The doctor checks the nonzero stress against all six energy derivatives. The worker also checks for actual model predictions because TensorPotential can substitute zeros for missing outputs. TensorFlow logged a type promotion warning on this Mac, including during direct ASE evaluation. The numerical checks passed. First use can take longer than the timing above while caches are built.

.. _sec-workers-experimental-fairchem-uma-worker:

Experimental FAIRChem UMA worker
--------------------------------

**CPU only, float32.** The native arm64 installation and offline CALM integration passed with a small, randomly initialized FAIRChem network. Trained UMA performance, memory use, stress and adhesion remain unverified. The worker rejects MPS. No CUDA or UMA Nitro acceleration is used.

For Cu/Ni the first candidate is `UMA-S-1.2.1 <https://facebookresearch.github.io/fairchem/uma/>`__ with the ``omat`` task for inorganic materials. Spin polarization effects are included in that training target, but you cannot select the magnetic state. Use fully periodic cells of nonzero volume and leave charge and spin unset or zero. The worker accepts no head override. It uses `single_point inference <https://facebookresearch.github.io/fairchem/ase-calculator/>`__, one worker and seed 41. It returns raw energies without external isolated-atom or formation-energy tables.

.. _sec-workers-install-and-check-without-model-access:

Install and check without model access
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Keep the host active and set ``ROOT`` as in :ref:`the first calculation <sec-workers-install-and-run-the-first-calculation>`. Skip the first line if the worker is already installed. FAIRChem needs a writable cache even when offline. The test generates a new file and refuses to overwrite it.

.. code-block:: bash

   conda env create --platform osx-arm64 -p "$ROOT/uma" -f environments/workers/uma-osx-arm64.yml
   export FAIRCHEM_CACHE_DIR="$ROOT/fairchem-cache"
   "$ROOT/uma/bin/python" -m pip check
   "$ROOT/uma/bin/python" -B -m engineering.qualification.mlip_uma_fixture "$ROOT/untrained.pt"
   python -m engineering.qualification.mlip_doctor uma --prefix "$ROOT/uma" --checkpoint "$ROOT/untrained.pt" --dtype float32 --stress --untrained

This checks direct ASE, the persistent calculator and ``Material.single_point`` on the same sheared cell. The doctor also checks all six stress derivatives. Use the generated file only for testing. The ``--untrained`` option suppresses prediction and timing output and excludes ``--adhesion``.

.. _sec-workers-use-a-trained-checkpoint:

Use a trained checkpoint
^^^^^^^^^^^^^^^^^^^^^^^^

The `FAIRChem library <https://github.com/facebookresearch/fairchem>`__ is MIT-licensed. The `UMA model repository and FAIR Chemistry terms <https://huggingface.co/facebook/UMA>`__ require separate access and sharing account information with the provider. Review authority to accept for your institution, attribution, redistribution and acceptable use, including restrictions concerning military, nuclear and ITAR-related applications. Noncommercial or open-source status alone does not establish eligibility.

After approval, obtain ``checkpoints/uma-s-1p2p1.pt`` through the model repository. Keep the trusted file outside CALM. Record the source revision and verify its SHA-256 against the selected artifact before loading. Set ``UMA`` to that local path. A model name alone is insufficient. The worker uses a path-only loader with Hugging Face offline mode enabled. A checkpoint can execute code.

.. code-block:: bash

   export UMA="$ROOT/uma-s-1p2p1.pt"
   shasum -a 256 "$UMA"
   python -m engineering.qualification.mlip_doctor uma --prefix "$ROOT/uma" --checkpoint "$UMA" --dtype float32 --stress --adhesion

.. code-block:: python

   import os
   from pathlib import Path
   import calm

   uma = calm.Potential.isolated(
       "uma", prefix=Path(os.environ["ROOT"]) / "uma",
       checkpoint=os.environ["UMA"], device="cpu", dtype="float32",
   )
   cu = calm.Material.from_ase(calm.tutorial_structure("cu"))
   result = cu.single_point(potential=uma, properties=("energy", "forces", "stress"))
   print(result["properties"]["energy"], result["units"])

Use the same ``uma`` throughout the bulk, interface and separated-surface calculations. Check every relaxation for convergence. A successful test with random parameters cannot establish whether a trained checkpoint is suitable for a particular interface.

.. _sec-workers-reuse-a-calculation-safely:

Reuse a calculation safely
--------------------------

* The host passes atom order, atomic numbers, positions in Å, ASE cell rows, periodic flags and tags. It applies constraints once. Other metadata stays on the host. Nonzero initial charges and magnetic moments are rejected. CHGNet requires full periodicity.
* Registration probes the prefix and hashes the checkpoint. ``potential.validate()`` checks construction. Test actual structures and requested properties separately. Use ``timeout=240`` for a longer per-exchange deadline in seconds. The default is 120. Missing stress or failed inference raises an error. Never infer variable-cell reliability from an advertised property or a single structure.
* For a host versus worker comparison, fix the starting geometry. Registry search derives its effective seed from the requested seed and the calculation inputs, including calculator identity. Even host and isolated EMT can sample different shifts. Record the selected translation and rebuild it for each potential before comparing relaxation or adhesion.
* Use **one potential** for optimized bulks, interface relaxation, raw energy and both independently relaxed surfaces. For work of adhesion check convergence, fixed cells, composition, vacuum and the number of contacts. The doctor uses two periodic contacts and 10 Å of vacuum padding on each isolated face. Its numerical result is a workflow check.
* Each scoped CALM operation owns a worker. To keep one model loaded across repeated standalone calls, use ``with contextlib.closing(potential.calculator()) as calc:`` after importing ``contextlib``, then pass ``calculator=calc``. Switching models means constructing another calculator. Close the first to release memory.
* After restarting Python, register the same model again before computing. Saved evidence contains the checkpoint digest, adapter hash, runtime versions, device, dtype and task settings. The local paths stay in memory. Names and paths alone cannot establish identity. Preserve the original worker recipe, ``pip freeze`` output, compiled model, working CALM revision and full result spec. A changed adapter, environment or model can require a separate study.
* For :doc:`snapshot projects <projects>`, pass the potential at creation. A saved standalone result can lack the execution record needed for full manifest verification. Use ``project.calculate(interface)`` to record a managed calculation. Worker-backed requests recompute even with ``reuse=True``. A recovered project declaration cannot launch an interpreter until you register it locally.
* The worker sets PyTorch MPS fallback off. CPU preprocessing and data transfer can still occur. For unavailable devices, request CPU explicitly and keep the results separate. A missing package requires fixing that prefix. No worker installs packages or fetches weights during evaluation.

.. _sec-workers-linux-x86-64-worker-families:

Linux x86-64 worker families
----------------------------

MatterSim, Orb and MatGL are registered worker families with recipes under
``environments/workers/``. They are named for Linux x86-64 because that is the
platform their loaders were built against; no recipe claims another platform.

Six ``mlip_doctor`` runs against adapter ``d7871788...``, each comparing the
registered worker with an independent calculator built in the same prefix, with
the independent stress check and the adhesion workflow check enabled. All six
exited 0.

.. list-table:: CPU, Linux x86-64, float32
   :header-rows: 1
   :class: calm-table

   * - Family
     - Max stress error (eV/A^3)
     - Energy (eV)
     - Adhesion (eV/A^2)
   * - ``mattersim``
     - 3.7958e-05
     - -17.9652
     - 0.1956784764215166
   * - ``orb``
     - 3.9236e-06
     - -16.6261
     - 0.20920031393724073
   * - ``matgl``
     - 3.5449e-05
     - -44.1258
     - 0.24426466750426182

.. list-table:: AMD Instinct MI300A, float32, ROCm 6.3 through the cuda device
   :header-rows: 1
   :class: calm-table

   * - Family
     - PyTorch
     - Max stress error (eV/A^3)
     - Adhesion (eV/A^2)
     - CPU - GPU adhesion
   * - ``mattersim``
     - 2.7.0+rocm6.3
     - 4.0003e-05
     - 0.19567813869688616
     - 3.4e-07
   * - ``matgl``
     - 2.7.0+rocm6.3
     - 2.4956e-05
     - 0.24426451740442606
     - 1.5e-07
   * - ``orb``
     - 2.9.1+rocm6.3
     - 1.7451e-05
     - 0.20920067980559034
     - -3.7e-07

ROCm presents the AMD device through the ``torch.cuda`` namespace, so these
rows are what the ``cuda`` device string drives on this host. The GPU rows come
from two prefixes: MatterSim and MatGL from one carrying PyTorch 2.7.0+rocm6.3
with mattersim 1.2.3, and Orb from one built for this check with PyTorch
2.9.1+rocm6.3, because orb-models 0.7.0 requires PyTorch 2.8 or newer. All six
runs were taken on a shared login node rather than inside a scheduler
allocation; the host is recorded with each run.

MatGL's GPU row exists only because of a defect this run found: ``load_model``
returns a CPU model and ``PESCalculator`` takes no device argument, so the
requested device was ignored. On CPU the guard passed because the requested
device matched by accident. No CPU run could have found it.

Orb needs two settings before it runs on an AMD GPU, and CALM sets both. Its
default graph builder routes through nvalchemiops, whose warp backend resolves a
torch device by indexing its own CUDA device list; ROCm reports device type
``cuda`` with that list empty, so the default raises ``IndexError: list index
out of range`` inside a neighbour-list helper, naming no device and no vendor.
CALM selects ``knn_brute_force`` when ``torch.version.hip`` is set, which is
pure torch and, measured on CPU, reproduces the default builder's energy to
every printed digit. Orb also defaults to ``precision="float32-high"``, which is
inert on CPU but selects reduced-precision matmul on an accelerator: on one
MI300A it moved the energy of a 32-atom fcc cell by 2.9e-03 eV, inflated the
stress trace by 3.8%, and raised the maximum force on a perfect crystal from
1.5e-06 to 1.3e-04 eV/angstrom where symmetry requires zero. CALM pins
``float32-highest``. Neither setting is observable from a CPU run.

The oracle each run compares against had the same device defect as the worker:
it built the MatGL model without moving it to the requested device, so an
accelerator worker was compared with a CPU reference. Both sides now honour the
requested device.

Put ``HOME`` and the cache variables on node-local storage rather than a
parallel filesystem. With both on Lustre one ``import mattersim`` cost 412.8 s
and every default deadline expired; with both node-local it cost 15.5 s. Each
worker pays that cost again, so ``mlip_doctor`` takes ``--timeout`` for the
worker exchanges and for the oracle subprocess it spawns.

The energies are not comparable across rows, and the adhesion figures are a
workflow check on one fixture. Warm medians are not quoted: the fixture is two
atoms, so the CPU-to-GPU ratio measures launch overhead. MatterSim reproduced
bit-identically between CPU runs; Orb and MatGL varied at the 1e-07 level.

Register them with ``device="cpu"`` or ``device="cuda"`` only. Apple MPS is not
offered, because no MPS evidence exists for these three. ROCm builds of PyTorch
present AMD GPUs through the ``torch.cuda`` namespace, so one device string
covers both vendors; the builds differ by ``torch.version.hip``, never by the
device string.

Each takes a trusted local path and never a model name, so no loader reaches the
network. Every ``orb_v3_*`` factory otherwise defaults ``weights_path`` to a
public URL, and CALM passes the verified local file explicitly.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Family
     - Checkpoint
     - Required settings
   * - ``mattersim``
     - a single checkpoint file
     - float32 or float64, no head
   * - ``orb``
     - a single checkpoint file
     - float32, and the architecture as ``head``, for example ``orb_v3_conservative_inf_omat``
   * - ``matgl``
     - a model **directory**
     - float32, no head

MatterSim loads with ``load_training_state=False``, so optimizer state in a
training checkpoint cannot change the evaluated model. MatGL reports stress in
eV/angstrom^3 rather than its calculator default of GPa, and its identity is the
recursive digest of the model directory, which refuses symlinks.

.. _sec-workers-other-frameworks-to-evaluate:

CHGNet, MACE and SevenNet on Linux x86-64
-----------------------------------------

These three were registered worker families whose recipes shipped only for ``osx-arm64``. They now have ``linux-x86_64`` recipes for CPU and for ROCm, and measurements on both.

Until this change ``register()`` accepted only ``cpu`` or ``mps`` for them and rejected ``cuda`` before any backend was reached. That restriction recorded where upstream qualified, not what the code could do: the worker already constructs all three with the device it is handed and then checks that the loaded parameters landed on it. Admitting ``cuda`` was therefore the whole change. ``_worker.py`` is untouched, so ``adapter_sha256`` is unchanged and the earlier receipts remain valid.

The CPU recipes pin ``torch==2.8.0+cpu`` and the ROCm recipes ``torch==2.8.0+rocm6.3``: the same torch version, differing only in build vendor, so a difference between a CPU and a GPU row is not a version difference. A bare ``torch==2.8.0`` is not used on ``linux-x86_64`` because it resolves to the default index's CUDA wheel, letting the index rather than the recipe name a vendor.

Eight ``mlip_doctor`` runs against adapter ``d7871788...``, all exited 0, with the same fixture and checks as the other families (Python 3.11.18, ASE 3.26.0, NumPy 2.2.6, SciPy 1.15.3, glibc 2.28).

.. list-table:: CPU, torch 2.8.0+cpu
   :header-rows: 1

   * - Family
     - dtype
     - Max stress err. (eV/Å³)
     - Energy (eV)
     - Adhesion (eV/Å²)
     - Warm median (s)
   * - ``chgnet``
     - float32
     - 2.5672e-05
     - -17.8817
     - 0.1909328449646011
     - 7.139
   * - ``sevennet``
     - float32
     - 1.6470e-05
     - -17.8715
     - 0.20696215652392808
     - 7.133
   * - ``mace``
     - float32
     - 4.5311e-05
     - -17.9803
     - 0.2055268268445912
     - 5.324
   * - ``mace``
     - float64
     - 3.7337e-11
     - -17.9803
     - 0.20552651840808256
     - 4.591

.. list-table:: AMD Instinct MI300A through ``cuda``, torch 2.8.0+rocm6.3
   :header-rows: 1

   * - Family
     - dtype
     - Max stress err. (eV/Å³)
     - Energy (eV)
     - Adhesion (eV/Å²)
     - GPU - CPU adhesion
     - Warm median (s)
   * - ``chgnet``
     - float32
     - 1.5095e-05
     - -17.8817
     - 0.19093307011435473
     - 2.3e-07
     - 0.0327
   * - ``sevennet``
     - float32
     - 2.8283e-05
     - -17.8715
     - 0.2069620814740102
     - -7.5e-08
     - 0.0512
   * - ``mace``
     - float64
     - 4.1081e-11
     - -17.9803
     - 0.205526518408082
     - -5.6e-16
     - 0.0365
   * - ``mace``
     - float32
     - 1.9512e-05
     - -17.9803
     - 0.2055269018945091
     - 7.5e-08
     - 0.0317

CPU and MI300A adhesion agree to 2.3e-07 eV/Å² or better at float32. At float64 MACE agrees to 5.6e-16, so the float32 spread is the precision, not the device. Warm evaluation is 126 to 218 times faster on the accelerator; the cold figure is dominated by import and model loading and is not a device measurement.

Checkpoints are the CHGNet 0.3.0 file packaged with ``chgnet``, the SevenNet-0 ``11Jul2024`` file packaged with ``sevenn``, and ``mace-mpa-0`` medium (``75428afe...``). ``register()`` pins CHGNet and SevenNet identity to an exact digest and both packaged files match it.

The two MACE dtypes are one model. The published file stores float64; at float32 the two routes differ by 4.5e-05 eV/Å³ and at the checkpoint's own precision by 3.7e-11. Read a float32 stress error for this family as a floor set by the dtype rather than as a defect.

``register()`` defaults the MACE head to ``Default``, but this checkpoint names its only head ``default`` in lower case and the worker compares the two exactly. Pass ``--head default`` for ``mace-mpa-0``: the head name is a property of the file, and the default is not portable across MACE releases.

PET on Linux x86-64
-------------------

PET is registered as the ``pet`` family and read through ``upet`` 0.4.0. It takes a published checkpoint file under its published name, because ``upet`` reads the model, size and version from the name; float32 or float64; and no head. It is CPU only.

Three ``mlip_doctor`` runs on a Linux x86-64 login node (PyTorch 2.9.1+rocm6.3, ASE 3.29.0, NumPy 2.4.6, SciPy 1.18.0, Python 3.12), each against an independent calculator in the same prefix, exited 0:

.. list-table::
   :header-rows: 1

   * - Model
     - dtype
     - Max stress error (eV/Å³)
     - Energy (eV)
     - Max force (eV/Å)
     - Adhesion (eV/Å²)
   * - PET-MAD S 2.0.0
     - float32
     - 1.2049e-05
     - -16.1405
     - 0.4096
     - 0.2711224814
   * - PET-MAD S 2.0.0
     - float64
     - 4.2642e-08
     - -16.1405
     - 0.4096
     - 0.2711225137
   * - PET-OAM L 0.1.1
     - float32
     - 1.2905e-05
     - -17.9621
     - 0.4204
     - 0.2067000447

Digests are ``60d9eaba...`` for PET-MAD S 2.0.0 (r2SCAN) and ``d0323ca9...`` for PET-OAM L 0.1.1 (PBE). Both files are BSD-3-Clause. The adhesion figures are a workflow check on one fixture, not a physical result, and the two models are trained to different functionals.

Forces and stress are energy derivatives. The direct-prediction heads are not used, because they do not conserve energy.

**PET is only approximately rotation invariant.** Turning the two-atom fixture through 20 random orientations moved the energy by 0.18 meV/atom (standard deviation) for PET-MAD S and 0.06 for PET-OAM L. Do not read energy differences of that size between interfaces at different twist angles. The stress check now applies a symmetric strain: its earlier one-sided shear also rotated the crystal, and at float64 PET-MAD S failed the 1e-6 limit by exactly the derivative under that rotation (2.6e-05). With pure strain the error is 4.3e-08. MACE and MatterSim give the same errors as before.

No accelerator result exists. On ``cuda`` the neighbour list goes through ``nvalchemiops`` and warp, which has no AMD support, so a ROCm run is expected to need the list built on the CPU. That has not been tested.

On a node whose GPU driver is slow to answer, importing the neighbour-list library can outlast the worker timeout even for a CPU run. Set ``HIP_VISIBLE_DEVICES=-1`` to skip the query.

Nequix, newer SevenNet files and MACE-MP-0
------------------------------------------

``mlip_doctor`` on a Linux x86-64 login node, CPU, float32, each against an independent calculator in the same prefix. All exited 0:

.. list-table::
   :header-rows: 1

   * - Model
     - Head
     - Max stress error (eV/Å³)
     - Energy (eV)
     - Max force (eV/Å)
     - Adhesion (eV/Å²)
   * - Nequix OAM-1 PFT
     - -
     - 3.5050e-05
     - -17.9805
     - 0.4171
     - 0.2024346577
   * - SevenNet-l3i5
     - -
     - 2.8899e-05
     - -17.9353
     - 0.4819
     - 0.2050413289
   * - SevenNet-Omni
     - mpa
     - 3.0476e-05
     - -17.9670
     - 0.4313
     - 0.2021365969
   * - SevenNet-Omni
     - matpes_r2scan
     - 3.9925e-05
     - -44.2618
     - 0.4017
     - 0.2435459895
   * - SevenNet-Omni-i12
     - mpa
     - 1.6130e-05
     - -17.9631
     - 0.4269
     - 0.2067515665
   * - MACE-MP-0 medium
     - Default
     - 2.7923e-05
     - -17.8583
     - 0.3349
     - 0.1943995508

MACE-MP-0 medium at float64 gave 1.0e-10. SevenNet-0 through the changed code still passes (1.5e-05). The energies are not comparable across rows and the adhesion figures are a workflow check on one fixture.

Nequix is the ``nequix`` family: a published ``.nqx`` file (``4ce693d6...`` for OAM-1 PFT), CPU, float32, no head. It runs through JAX, which reads that file as it is; the PyTorch route converts it, writes a copy beside it and picks its own device.

``sevennet`` accepts four files by content: SevenNet-0 11Jul2024, l3i5 (``a7ff190d...``), Omni (``ca81bd3a...``) and Omni-i12 (``77154338...``). The two Omni files answer for one of thirteen training sets, and the head must name it, for example ``mpa`` (PBE+U) or ``matpes_r2scan``. The new files have no accelerator row yet.

MACE-MP-0 medium (``01bfe221...``) names its head ``Default``; MACE-MPA-0 medium names it ``default``. The worker compares them exactly.

GRACE on Linux x86-64
----------------------

GRACE now has a ``linux-x86_64`` recipe alongside the macOS one, with the same pins. It stays CPU-only and has no accelerator recipe: CALM accepts ``cpu`` with ``float64`` for this family, and the worker disables GPU visibility. On an AMD host TensorFlow still probes for a CUDA device during import and logs ``cuInit: CUDA_ERROR_NO_DEVICE``; the run is unaffected and exits 0.

**Check eligibility before installing or downloading.** The Academic Software Licence governs TensorPotential and the GRACE weights, and the model repository treats download or use as agreement. CALM bundles neither.

One ``mlip_doctor`` run against adapter ``d7871788...``, exit 0, ``GRACE-1L-OMAT`` at the pinned revision (archive ``cc72ebdf...``, verified before extraction).

.. list-table::
   :header-rows: 1

   * - Family
     - dtype
     - Max stress err. (eV/Å³)
     - Energy (eV)
     - Max force (eV/Å)
     - Adhesion (eV/Å²)
     - Warm median (s)
   * - ``grace``
     - float64
     - 1.3218e-10
     - -16.6426
     - 0.4360
     - 0.20123960026337362
     - 0.0202

The model digest CALM records is the recursive digest of the extracted directory, so it differs from the archive checksum above.

NequIP and Allegro on MI300A
-----------------------------

``register()`` previously accepted only ``cpu`` for this family. It now accepts ``cuda`` as well, and ROCm presents AMD GPUs through that name.

This family differs from the others in one way that matters. Its checkpoint is a *compiled* artifact, and the compile target is baked in: a file built for one device is a different artifact from one built for another, and upstream says to keep the original package and compiler versions with the compiled file. The embedded metadata records ``model_dtype``, ``r_max``, ``num_types`` and ``type_names`` but **not the device**, so registration cannot confirm the pairing from the file. The two builds hash differently, so they are distinct identities, and the worker checks the constructed calculator's device; supply the artifact compiled for the device you are requesting.

For the same reason ``nequip-linux-x86_64-rocm.yml`` pins older versions than the macOS recipe: it names the environment the artifact in hand was compiled against, not the newest available. Recompile before raising them.

One ``mlip_doctor`` run against adapter ``d7871788...``, exit 0, with ``Allegro-OAM-L 0.1`` compiled for ``cuda`` against ``torch 2.7.0+rocm6.3``.

.. list-table::
   :header-rows: 1

   * - Family
     - Model
     - dtype
     - Max stress err. (eV/Å³)
     - Energy (eV)
     - Adhesion (eV/Å²)
     - Warm median (s)
   * - ``nequip``
     - Allegro-OAM-L 0.1
     - float32
     - 3.0532e-05
     - -17.9829
     - 0.20186233101578363
     - 0.0200

The same artifact run in a separate prefix carrying the identical pins gave 0.20186247920752260 eV/Å², so the figure reproduces across prefixes to 1.5e-07.

No CPU row is reported here. The CPU artifacts available were in the ``torch.export`` ``.pt2`` form, which registration does not accept; it requires a TorchScript ``.nequip.pth``. Compiling one for CPU is the remaining step for a cross-device comparison on this family.

Other frameworks to evaluate
----------------------------

These are upstream entry points with **no tested CALM worker profile**. CPU, MPS, stress and eligibility for each checkpoint remain unverified. Check model terms independently of package licensing.

.. list-table::
   :header-rows: 1
   :class: calm-table

   * - Framework and example
     - Upstream ASE route
     - Remaining checks
   * - `Orb <https://github.com/orbital-materials/orb-models>`__, ``orb_v3_conservative_inf_omat``
     - ``ORBCalculator``
     - Apache-2.0 code. Worker family registered; see :ref:`sec-workers-linux-x86-64-worker-families`. Review model terms and native neighbor-list dependencies, then record a doctor run.
   * - `MatterSim <https://github.com/microsoft/mattersim>`__, v1.0.0 1M
     - ``MatterSimCalculator``
     - MIT code. Worker family registered; see :ref:`sec-workers-linux-x86-64-worker-families`. Check the exact weight, then record a doctor run.
   * - `MatGL <https://github.com/materialyzeai/matgl>`__, TensorNet-PES-MatPES-r2SCAN-2025.2
     - ``matgl.load_model`` and ``PESCalculator``
     - BSD-3-Clause code. Worker family registered with eV/angstrom^3 stress; see :ref:`sec-workers-linux-x86-64-worker-families`. Pin the model revision and backend, then record a doctor run.
   * - `UPET <https://github.com/lab-cosmo/upet>`__, ``pet-mad-s`` 1.6.0
     - ``upet.ase.UPETCalculator``
     - BSD-3-Clause code. Check the model card and native metatomic dependencies.
   * - `DeePMD/DPA <https://docs.deepmodeling.com/projects/deepmd/en/latest/model/pretrained.html>`__, DPA-3.2-5M
     - `deepmd.calculator.DP <https://docs.deepmodeling.com/projects/deepmd/en/stable/autoapi/deepmd/calculator/index.html>`__
     - `LGPL-3.0 code <https://github.com/deepmodeling/deepmd-kit>`__. Select a materials head and verify its terms, model format and runtime.

AIMNet2 is outside this periodic solid-interface comparison. No external worker or HPC service is required.

.. _sec-workers-canonical-api-links:

Canonical API links
-------------------

See :doc:`Potential and settings <inputs>`, :doc:`host calculator support <calculators>` and :doc:`relaxation and references <relaxation>`. ``Potential.available()`` reports host providers. It does not probe worker prefixes.
