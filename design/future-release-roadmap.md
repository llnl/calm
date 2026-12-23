# CALM future releases

**Proposed after 2.0.** Plan four compatible feature releases, 2.1 through 2.4, and then decide whether the integrated workflow warrants 3.0. No dates or version numbers are reserved. The [release readiness checklist](release-readiness-roadmap.md) alone governs 2.0, including its existing provider, platform, packaging and scientific gates. Only an explicit maintainer decision brings a proposal into scope. Nothing here expands or postpones current work.

The first question is **which atoms at a coherent interface have different local environments, and can we resolve those differences in their X-ray absorption spectra (XAS)?** Start with one interface, one absorber edge and one external solver. Then compare relaxed structures, test which differences matter, scale the validated comparisons and finally ask which candidate structures remain plausible.

[How to select work](#execution) · [2.1](#v21) · [2.2](#v22) · [2.3](#v23) · [2.4](#v24) · [3.0](#v30) · [Feature inventory](#features) · [Research](#research) · [Scientific sources](#sources)

## Release matrix

| Proposed release | Scientist's decision and deliverable | Enabling work | Independent release test | Outside the core |
| --- | --- | --- | --- | --- |
| **2.1** Interface characterization and XAS pilot | Relate local geometry to one real site-resolved spectral series in a reproducible lesson. | [F12a–f](#f12) with narrow F01, F02, F04, F06, F08 and F10 checks | Recover exact sites and image offsets, reproduce the direct solver spectrum and converge a matched reference series. | MLIPs, general cleavage, approximate site reduction |
| **2.2** Energetics, MLIPs and validated spectra | Choose an evidenced model and compare relaxed ensemble energies and spectra. | [F03](#f03), [F07](#f07), [F11](#f11) and F12g on separate tracks | Match direct provider outputs, reproduce reference energies and benchmark spectral sensitivity against independent cases. | Universal accuracy, every model or device |
| **2.3** Symmetry-guided interface and spectroscopy optimization | Decide where to search and which environments are spectrally distinctive. | F08, F11, F12h and [R02](#r02) controls | Recover minima against exhaustive controls and matched-budget Metropolis. Bound spectral error against full site data. | Automatic default changes, unique inversion |
| **2.4** Scalable, linked structure–energy–spectra datasets | Extend, restart and reanalyse a multi-material study. | [F09](#f09), F10, F12i and the bounded [R03](#r03) use case | Recover identical selections after interruption, count recomputations and measure cost and accuracy across platforms. | Generic scheduler, unvalidated sampling |
| **3.0** Spectroscopy-informed interface discovery | Return a defensible shortlist with alternatives and uncertainty. | Integrated F01, F08–F12 results and external references | Blindly test ranking, exclusion errors and ambiguity on held-out interfaces. | Unconditional phase stability, kinetics or a guaranteed unique structure |

<a id="execution"></a>

## Selecting and closing a sprint

The [public contract](../public_api.md) describes existing calls. The additional operations below are proposals with no approved signatures. Existing characterization, orientation studies, refinement plans and stored selections are starting points. A prototype, an evaluation result, an opt-in method and qualified support have different status. No future row is complete by inclusion here.

1. Start after the 2.0 handoff. Pin the base commit and source digest. Read the relevant F or R entry for the scientific contract. The tables assign work to releases, while the inventory owns its scope. Each row has one accountable domain. Keep the ID when a task moves.
2. In the earliest open release, take the first ready core (**C**) or evaluation (**E**) task on the path to delivery. Break ties by row order after starting any long external dependency. **E** requires a measured evaluation and disposition, even if the method is rejected. **S** is stretch work and never a prerequisite for core work. A dash means no technical predecessor beyond the baseline. Commas require all listed exits. Predecessors constrain work, not the order of publication.
3. Record the question, fixture, independent oracle, error metric, tolerance, cost limit and failure rule **before** evaluation. Exact IDs, labels and integer maps require equality. Give dimensional tolerances, convergence criteria and a numerical justification for floating-point comparisons. Missing evidence is blocked or unavailable, never a pass. Keep dependent tasks blocked and advance another ready row. One integration writer incorporates independently prepared evidence in dependency order.
4. Append the decision, commands, data rights, environment, digests, results, reviewer and remaining limitations to the release evidence. Publish in order only after the release gate and the recurring checks below. A failed core task holds the claim until corrected or explicitly rescoped by maintainers. A rejected evaluation may close with a documented, verified baseline.

### Recurring qualification tasks

On approval of each baseline, complete Q1 before any numbered task in that release. Apply the same protocol to any additional fixture before using it. After the delivery task, Q2 and Q3 independently check the same candidate. Both must pass before promotion. The table shows which investigations can proceed independently when their listed inputs are available. The critical paths follow scientific dependencies. Record elapsed times before making schedule estimates. A single writer integrates the results.

| Release | First task | Delivery | Required after delivery | Paths to delivery |
| --- | --- | --- | --- | --- |
| 2.1 | V21-Q1 | V21-12 | V21-Q2, V21-Q3 | Join site mapping and solver access at V21-08. Join the descriptor comparison to the lesson at V21-12. |
| 2.2 | V22-Q1 | V22-11 | V22-Q2, V22-Q3 | Start V22-01 and V22-06 independently. Combine the ensemble and spectroscopy at V22-10, then include the physical validation from V22-09. |
| 2.3 | V23-Q1 | V23-10 | V23-Q2, V23-Q3 | Run symmetry, elasticity and site sampling separately. Join the search, strain and rare-site tests at V23-09. |
| 2.4 | V24-Q1 | V24-12 | V24-Q2, V24-Q3 | Develop recovery before batching. Split linked views and export after V24-07, then rejoin for platform tests at V24-11. |
| 3.0 | V30-Q1 | V30-11 | V30-Q2, V30-Q3 | Join independent energy and spectral evidence at V30-06. Review compatibility separately and combine both decisions at V30-11. |

| ID and owner | Predecessors | Question and artifact | Exit and fallback |
| --- | --- | --- | --- |
| Q1 · Science lead | Approved baseline | What distinguishes a regression? Freeze independent fixtures, negative cases, budgets and holdout groups. | A second reader reproduces the expected values and checks units. Replace circular or inaccessible controls before use. |
| Q2 · Quality lead | Q1 and delivery | Does the same science survive each supported path? Record standalone, saved, reopened and exported results. | Independent replay meets the declared limits and rejects mismatches. Isolate the first divergent stage and hold affected claims. |
| Q3 · Release engineering | Q1 and delivery | Can another user reproduce it? Supply install, lesson, API, data compatibility, timing and platform reports under [F10](#f10). | Required configurations pass on the exact candidate. Label unavailable optional configurations, rerun affected checks after late changes and hold on required gaps. |

<a id="v21"></a>

## 2.1 · Interface characterization and XAS pilot

**Entry and workflow.** Start with a supported oriented pair and an independently available relaxed structure with a verified site map and relaxation record, or obtain it with an already qualified calculator. Use `calm.generate_surfaces`, `calm.search_interfaces`, the selected candidate's `build`, `interface.characterize()` and `interface.to_ase()`. Follow that occurrence into an absorber table, a solver request, an imported site spectrum and a depth plot. The geometry work runs without a project or MLIP. Select the edge, beam frame and site convention at Q1 so both tracks use the same experiment.

**Critical path.** V21-01 → V21-02 → V21-03 → V21-06 joins the solver track at V21-08. Start V21-07 immediately alongside V21-01 because obtaining real output may dominate elapsed time. V21-04 and V21-05 can proceed while the solver is being qualified. Only isolate code that obstructs this path.

Start the [Python compatibility evaluation](#f14) after Q1 in parallel with the pilot. Inventory the [ASE geometry boundary](#f13) as soon as V21-01 is available. Both tracks have separate promotion criteria and can continue after the pilot.

| Task · class · owner | Predecessors | Scientific question and output | Pass condition | Risk and fallback |
| --- | --- | --- | --- | --- |
| V21-01 · C · Structure | — | Which identities exist? Trace one occurrence from signed cuts through build, relaxation, ASE export and reload. List missing fields under F01/F08. | Reconcile side indices, atom counts, maps, cell conventions and two gaps against an independent Cartesian build. | Restrict the pilot to proven settings. Resolve any missing identity before proceeding. |
| V21-17 · S · Crystallography | V21-01 | Along which directions does each crystal stretch or contract? Deliver the [F15](#f15) comparison for one saved occurrence. | Independent line lengths and angular residuals agree for skew and rotated cells. Degenerate subspaces and reference settings survive export and reopen. | Report unresolved directions when maps or axes are unavailable. Carry to 2.3 if the checks remain open. |
| V21-02 · C · Geometry | V21-01 | Which atom and contact? Produce the F12a absorber and reference correspondence table. | Permuting rows, wrapping and changing basis preserve mapped sites, phase, layers and both signed depths. A swapped contact or ambiguous relaxation mapping fails. | Retain unresolved sites explicitly and require an external map. |
| V21-03 · C · Neighbors | V21-02 | Which images contribute? Return exact neighbor tuples and canonical local coordinates with reversible transforms. | A brute-force image expansion agrees on skew and repeated cells, unequal gaps, cutoff ties and an open slab. No vacuum images enter the open axis. | Use exhaustive enumeration for the small fixture. Reject unsupported boundaries. |
| V21-04 · C · Descriptors | V21-03 | Which bonds changed? Deliver the interpretable F12b features and a matched-reference difference table. | Hand-built shells, distorted polyhedra and cross-contact bonds give the expected counts, lengths, angles and signs. | Mark undefined reference fits and show raw features. |
| V21-05 · E · Representation | V21-04 | Does multiscale SOAP add information? Compare descriptor distances and convergence against V21-04. Evaluate directional terms if needed. | Report basis and cutoff sensitivity, invariance tests and chemically distinct counterexamples on the same sites. | If the local implementation is unavailable, verify an external SOAP matrix with identical sites, settings and code provenance. Hold the comparison if unavailable. Retain simpler features if sufficient. |
| V21-06 · C · Symmetry | V21-03 | Which absorbers are exactly equivalent for this measurement? Produce F12c orbits, inverse indices and counts. | Check the action on all species, both contacts and the specified beam. Weights sum to the absorber count. Symmetry breaking splits the expected orbit. | Use singleton orbits when proof fails. Never merge by descriptor distance. |
| V21-07 · C · Spectroscopy | — | Which solver can supply real data? Compare FEFF and QE XSpectra for the selected edge and assess Lightshow as an input writer under F12d. Archive one independently run bulk case. | Record the chosen engine, version, rights, execution route, input, output, settings and a reproducible numerical spectrum for one edge. Independently verify the absorbing site and reference geometry. | Seek an authorized external run. If none exists, record the missing requirement and hold the pilot. |
| V21-08 · C · Interoperability | V21-06, V21-07 | Can the solver address the intended site? Export a cluster or cell, absorber, edge, beam and inverse site map. | Independently parse the deck and reconstruct the original site, relative vectors, image offsets, boundary, handedness and polarization within declared precision. | Refuse site loss, transposition or inadequate precision. Narrow to one checked format. |
| V21-09 · C · Spectrum I/O | V21-08 | Can the result be traced back? Import raw and processed site spectra with F12d metadata. | For the same absorber and settings, match the raw energy grid and intensities from a separately prepared direct solver calculation within the Q1 tolerances. Recover a known rigid offset and distinguish it from broadening alone. Reopen without rerunning. Reject a wrong absorber, edge, orientation, units or checksum. | Keep the raw files and quarantine ambiguous imports. |
| V21-10 · C · XAS validation | V21-09 | What changes with strain, cleavage, joining and relaxation? Compute the F12e series for every inequivalent absorber. | Converge cluster size or periodic repeats and electronic settings in the declared windows. Compute all sites on the low-symmetry fixture. Check a known equivalent pair separately with the beam transformed consistently and recover the full site sum. | Reduce system size or choose a simpler material. Missing states or unconverged spectra hold the comparison. |
| V21-11 · C · Analysis | V21-04, V21-10 | Which local changes coincide with spectral differences? Deliver site spectra, paired changes, depth profiles and a quantitative residual table under F12f. | Independently recompute one site difference, both contact profiles and a normalized aggregate. Require a shared energy zero for shifts. Otherwise compare normalized line shapes only. | Keep contacts separate and report sensitivity limits if no contrast resolves. |
| V21-12 · C · Workflow | V21-05, V21-11 | Can a scientist repeat the pilot? Deliver a native lesson from selection to the final plot with run, import and skip paths. | Fresh execution or verified import reproduces the site table, curves and metrics. Reopening needs zero solver calls. A skipped example cannot qualify the release. | Provide a redistributable real fixture or authorized retrieval instructions. Hold if neither is reproducible. |
| V21-13 · S · Crystallography | V21-03 | Does a second oblique or molecular fixture require broader F02/R01 support? Publish a coverage decision. | Independent net and cleavage controls pass for each advertised extension. | Retain diagnostics and exclude unresolved cuts. |
| V21-14 · S · Architecture | V21-01 | Which geometry operations need ASE? Map dependencies and agree on the numerical contract under F13a–b. | Classify every importer and reproduce cell, coordinate and ordered site-image conventions on a skew-cell fixture. | Keep disputed operations at their current boundary. |
| V21-15 · S · Geometry | V21-03, V21-14 | Can a geometry kernel run without ASE? Isolate one F13c slice and add an import guard. | Independent periodic geometry and saved identity checks pass with the current adapters. Kernel tests pass with ASE absent. | Retain the existing implementation if parity fails. |
| V21-16 · S · Release engineering | — | Which of CPython 3.13 and 3.14 can CALM support? Produce the F14 platform and installation matrix. | Qualify each advertised interpreter on both target platforms before changing support declarations. | Record dependency or runtime gaps and keep the current supported range where needed. |

**Go only with V21-12 and the recurring checks.** Agreement with a direct solver run establishes computational parity for that case. Controlled, converged state differences establish the pilot's scientific scope. Neither establishes general predictive accuracy. No registry research, model registry, bulk refactor or campaign engine is required.

<a id="v22"></a>

## 2.2 · Energetics, MLIPs and validated spectra

**Entry and workflow.** Begin model qualification with an authorized checkpoint and a direct ASE reference run. In parallel, extend the working 2.1 spectral route. Select a resolved model explicitly, use `calm.optimize_bulk`, `calm.scan_strain_partition`, `calm.search_registry` and `calm.relax_interface`, then `calm.evaluate_energy`, `calm.evaluate_reference_energies` and `calm.derive_interfacial_energy`. Compare within-model differences and link each relaxed state to its own spectra. Keep separate project bindings for distinct potentials.

| Task · class · owner | Predecessors | Question and output | Pass condition | Risk and fallback |
| --- | --- | --- | --- | --- |
| V22-01 · C · Model curation | — | Which model can I use? Draft F11a discovery and local registration for one named checkpoint and one live ASE route. | Resolve version, license, task, training domain, supported properties and byte digests offline. Reject alias/file substitution. | Keep unknown capabilities explicit and require another approved model. |
| V22-02 · C · Runtime | V22-01 | Must the environment be isolated? Build a pinned CPU recipe and a same-node worker comparison under F03. | A fresh interpreter identifies identical model bytes and device. Conflicting packages stay isolated and no silent fallback occurs. | Qualify only the mode that passes. Keep unsupported modes explicit. |
| V22-03 · C · Execution | V22-02 | What survives a failure? Exercise F07 staging, cache reset, cancellation, timeout and restart. | Parallel jobs preserve files. Changed settings or weights invalidate results. A killed worker resumes without accepting a partial result. | Disable reuse or quarantine the backend until repeatable. |
| V22-04 · C · Provider verification | V22-03 | Does CALM execute the selected model? Compare energy, forces and supported stress with direct provider calls. | Match units, signs, ordering and declared tolerances for bulk, slab and interface before and after reopen. | Withhold unsupported stress and cell relaxation. A failed energy or force check blocks model promotion. |
| V22-05 · C · Thermodynamics | V22-04 | Are the reference states comparable? Produce a fixed-cell relaxation and independent two-contact energy ledger. | Recompute the three supported formulas on suitable fixtures. Reject wrong resource, count, area, units, state or nonconvergence. | Report raw totals only where reference evidence is missing. |
| V22-06 · C · Spectroscopy | V21-12 | Can the pilot adapter support repeated use? Version the import, provenance and failure contracts for one engine. | Reproduce the direct case in a clean process and refuse altered files, partial sites and inconsistent axes. | Keep external execution with checked import if local execution cannot qualify. |
| V22-07 · C · Electronic structure | V22-06 | Which changes arise at fixed geometry? Vary one electronic or processing assumption at a time against an independent spectral reference. | Report spectral error and sensitivity for each edge, frame and window, including a control that changes only broadening. | Narrow the validated observable when electronic effects dominate. |
| V22-08 · C · Interface science | V22-05, V21-12 | Which candidates relax differently? Generate a matched ensemble over strain, registry and neighbor chemistry. | Preserve each occurrence, initial and terminal geometry, forces, convergence decision and reference relationship. Reopen with identical accepted members. | Expose failed members and restrict comparisons to the compatible cohort. |
| V22-09 · C · Model validation | V22-08 | Are energy differences and rankings credible? Compare with independent converged data under F11d. | Report force errors, rank reversals, relaxation differences and model disagreement in the benchmark domain. | Report unknown suitability outside evidence. Do not promote an unvalidated accuracy claim. |
| V22-10 · C · Spectral analysis | V22-07, V22-08 | How do local changes track spectra across the ensemble? Supply the F12g matched comparisons. | Hold settings and beam convention fixed within each series. Reproduce site, strain and chemistry contrasts with clear residuals. | Separate incompatible reference or polarization groups. |
| V22-11 · C · Workflow | V22-09, V22-10 | Can a user repeat the comparison? Publish a concise lesson and exact support matrix. | Clean install, standalone and project runs agree for one qualified MLIP and spectral engine. Wrong environments fail clearly. | Continue the spectral route without the MLIP. Hold the combined release if either core capability lacks evidence. |
| V22-12 · S · Provider onboarding | V22-04 | Does an additional provider, GPU or asymmetric polar oxide extend coverage? Document one incremental qualification. | Independent runtime and physical controls pass for the new configuration. | Retain the qualified CPU and metallic baseline. |
| V22-13 · S · Provider interoperability | V21-15, V22-05 | Does the F13 geometry boundary preserve existing calculator and relaxation behavior? Replay qualified adapter paths. | Direct provider parity, convergence, ordered geometry and exact reopened provenance agree with the baseline. | Retain the current adapter path where evidence is incomplete. |

**Go only with V22-11 and the recurring checks.** The provider and spectroscopy tracks join at the ensemble comparison. V22-06 and V22-07 need no MLIP. Installation success alone does not qualify an engine, a checkpoint or a material.

<a id="v23"></a>

## 2.3 · Symmetry-guided interface and spectroscopy optimization

**Entry and workflow.** Pin the qualified evaluator, the existing fractional-translation Metropolis protocol, the sampled domain and the reference spectra. Start from a saved occurrence or the same standalone model. Compare `calm.search_registry` and `calm.scan_strain_partition` with opt-in proposals, rebuild selected minima and inspect their site spectra. The search and sampling experiments share the validated ensemble and can run independently until V23-09.

| Task · class · owner | Predecessors | Question and output | Pass condition | Risk and fallback |
| --- | --- | --- | --- | --- |
| V23-01 · C · Symmetry | V21-06, V22-08 | Which operations preserve the strained, terminated, chemically decorated pair? Derive the induced action on relative registry. | Map both slabs, periodic images and both contacts onto themselves or prove an allowed exchange. Species, termination and low-symmetry negatives remove false operations. | Use the identity action for unresolved cases. |
| V23-02 · C · Registry geometry | V23-01 | Which discrete shifts are distinct? Return an irreducible grid and a full inverse map. | Exhaustive enumeration recovers every point exactly once with correct stabilizers, multiplicities, seams and corners. Compare a wedge only on grids closed under the group. | Fall back to the full torus grid if closure fails. |
| V23-03 · E · Optimization | V23-02, V22-04 | Does a continuous search recover better minima? Benchmark proposals against Metropolis using the R02 replay controls. | Match starts, seeds where meaningful, evaluator calls and stopping rules. Report hit rate, energy regret and cost over repeated trials against a dense grid plus independently refined minima. | Retain Metropolis if gains or boundary behavior are uncertain. |
| V23-04 · E · Elasticity | V22-05 | Can elastic constants guide the strain partition? Compare a stiffness-based proposal to a full scan. | Recover analytic limiting cases and compare the minimum and curvature with computed energies. Test rotated tensors and thickness dependence. | Use the measured scan when tensors or linear elasticity are unreliable. |
| V23-05 · S · Contact mechanics | V23-02, V23-04 | Is variable separation meaningful? Map the two gaps independently under fixed mechanical constraints. | Verify positive spacing, no overlaps, both contact distances and a bounded minimum with consistent work normalization. | Retain specified separations. |
| V23-06 · C · Spectroscopy | V22-10, V23-01 | Which registry, strain or termination changes survive a change of representation? Produce paired spectra at fixed chemistry. | Equivalent orientations agree under joint beam rotation. Resolve or bound the changes for inequivalent terminations and both contacts. | Report unresolved contrasts and keep physically distinct states. |
| V23-07 · E · Sampling | V22-10 | Can medoids replace full site calculations? Fit clusters on training interfaces and evaluate F12h on withheld interfaces. | Report per-window and aggregate errors, maximum site error and within-cluster spread against full spectra. | Use exact orbits if the preset bounds fail. |
| V23-08 · C · Validation | V23-06, V23-07 | Which rare sites or spectral contrasts would we miss? Deliver a rare-site audit and detection limits. | Retain every designated rare class or require exact evaluation. Estimate false positives and missed contrasts under specified noise, resolution and broadening. | Flag ambiguity and evaluate unresolved strata in full. |
| V23-09 · C · Interface science | V23-03, V23-04, V23-08 | Which low-energy and spectrally distinctive candidates merit follow-up? Return a traceable shortlist. | Replay exact occurrences, minima and spectral contrasts. Show energy ties, distinct local motifs and distinguishability limits separately. | Use full sites and baseline searches if either approximation fails. |
| V23-10 · C · Methods review | V23-09 | Which methods can be offered? Publish an opt-in example, cost comparison and promotion decision per method. | Independent benchmark reproduces the selected domain, minimum recovery, rare-site retention and error bounds. Preserve historical trajectories. | Keep unqualified methods experimental. A default change requires separate compatibility approval. |
| V23-11 · S · Stack geometry | V21-01 | Can three ordered constituents share one coherent lattice? Produce the bounded [F16](#f16) feasibility oracle and prototype. | Recover the hand-classified A/B/C and A/B/A cases, the N=2 control and an infeasible case within stated bounds. | Publish bounds and failed cases. Keep the two-constituent workflow if the prototype remains unresolved. |

**Go only with V23-10 and the recurring checks.** Require a verified symmetry map and spectral sensitivity analysis. A negative optimizer or clustering result is useful evidence. Neither improvement nor a unique spectral inverse is assumed.

<a id="v24"></a>

## 2.4 · Scalable, linked structure–energy–spectra datasets

**Entry and workflow.** Choose one real study spanning multiple materials, orientations and terminations under [R03](#r03). Extend `project.orientations(name).extend(pairs)`, `study.compare(pairs)`, `project.plan_refinement()`, `project.progress()` and `project.check_reuse()` with a versioned plan for linked measurements. Keep geometry selection usable in memory. One dataset may index separate calculator-bound projects without weakening their scope.

| Task · class · owner | Predecessors | Question and output | Pass condition | Risk and fallback |
| --- | --- | --- | --- | --- |
| V24-01 · C · Data model | V22-11 | What constitutes one observation? Define F09 keys for material, cut, occurrence, geometry, model, calculation, absorber and spectrum. | Distinguish aliases, repeated positions, settings and missing observations on a hand-enumerated dataset. | Represent unlinked evidence explicitly. Never guess joins. |
| V24-02 · C · Planning | V24-01 | What must run? Resolve a plan with dependency edges, budgets and expected cache hits. | Preview makes zero provider calls. The dependency order and selected occurrences match the independent plan. | Reject cycles, ambiguous sources or unresolved requirements. |
| V24-03 · C · Recovery | V24-02 | Can a study resume immediately before or after a write? Produce interruption fixtures and a restart log. | Reopening reproduces committed selections, outputs and failed attempts with no repeated valid calculation. Test competing writers. | Quarantine incomplete outputs and retry only uncommitted work. |
| V24-04 · C · Provenance | V24-03 | Which descendants change? Record the exact invalidation set for a new pair, model, geometry, polarization or processing kernel. | Predicted and observed call sets match. Changing broadening reuses raw spectra. Reweighting calls neither matcher nor solver. | Invalidate uncertain descendants conservatively and report the reason. |
| V24-05 · C · Screening | V24-04, V23-09 | Can several cohorts be evaluated together? Supply bounded batch execution with per-member status. | Match serial energies, spectra, order, selections and failure records. Honor device and memory budgets. | Use smaller batches or the qualified serial path. |
| V24-06 · C · Sampling | V24-05, V23-08 | How should populations be represented? Supply F12i site weights, uncertainty and a full-site audit subset. | Reconstruct exact counts by phase and contact. Enforce spectral and rare-site bounds on each held-out cohort. | Expand affected strata to all sites when coverage is insufficient. |
| V24-07 · C · Queries | V24-06 | Which structures trade strain, energy and spectral agreement? Publish linked filters, conditional fronts and a comparable global front. | Apply eligibility before ranking. Independently recover front IDs and ties. Refuse incomparable objectives and incomplete populations for global claims. | Report the observed subset with its missing, failed and truncated counts. |
| V24-08 · C · Visualization | V24-07 | Which sites explain an outlier? Link a plot point to signed maps, both contacts, energies and site spectra. | Clicking a tie and selecting exact positions recover the intended occurrences after reranking and restart. | Provide the same links in a table if interactive rendering is unavailable. |
| V24-09 · C · Exchange | V24-07 | Can another lab reproduce the dataset? Export ordered structures, spectral arrays and manifests with units. | Verify checksums and mappings after relocation. Repeated members round-trip in order and substitutions fail at the correct member. | Withhold unsupported formats and retain the portable subset. |
| V24-10 · C · Performance | V24-05, V24-09 | Where does scaling break? Profile cold, warm, extended and interrupted campaigns at fixed populations. | Record wall time, throughput, peak memory, storage, I/O and calls per stage with variance versus serial execution. Meet declared budgets at a reported scale. | Publish the measured operating range and bottleneck. |
| V24-11 · C · Portability | V24-08, V24-10 | Does the study travel? Exchange and resume on macOS and Linux with F10. | Both directions reproduce supported data, ranking, selective restart and refusal paths. | Hold portability if required configurations disagree. |
| V24-12 · C · Workflow | V24-11 | Can a scientist add a material without scripting orchestration? Deliver the R03 case and a reproducible study lesson. | A new user extends the campaign, explains costs and exports the same shortlist as an independent full rerun without repeating valid work. | Limit the supported study shape to the demonstrated case. |
| V24-13 · S · Throughput | V24-10 | Would additional parallel evaluation help? Measure one alternate execution strategy. | Same quality and accounting with a reproducible cost improvement. | Keep the simpler path. |
| V24-14 · S · Stack workflows | V23-11 | Can an ordered multilayer occurrence be selected, transferred and screened with exact provenance? Qualify a bounded F16 workflow. | Check the full contact list, site mapping, exact reopened selection and independent energy arithmetic on the supported fixtures. | Defer to a later release if any check fails. Retain geometry-only support if energetics remains unqualified. |

**Go only with V24-12 and the recurring checks.** Report the tested scale and actual restart costs. A partial campaign may be inspected without claiming an exhaustive front. No distributed task framework is implied.

<a id="v30"></a>

## 3.0 · Spectroscopy-informed interface discovery

**Entry and workflow.** Start from a qualified linked dataset, an independently specified decision problem and a held-out test set. Use the existing search, comparison and fixed selection APIs to record a geometric baseline. Link the approved shortlist to energies, external calculations and spectra, then show which alternatives survive each filter. Experimental data are optional. A meaningful independent spectral reference is required.

| Task · class · owner | Predecessors | Question and output | Pass condition | Risk and fallback |
| --- | --- | --- | --- | --- |
| V30-01 · C · Benchmark design | V24-12 | What decision will be tested? Freeze target materials, constraints, reference sources, independent families and baseline policies. | Audit data rights, reference convergence and leakage across equivalent structures, absorbers and repeated runs. | Replace compromised cases before fitting. |
| V30-02 · C · Screening | V30-01 | Which structures survive geometry and energetic screening? Record multi-fidelity decisions from coherent matches through selected MLIPs. | Trace every exclusion, cost and promoted occurrence. Compare recall of independently plausible structures against geometry alone. | Restore candidates excluded by unsupported extrapolation. |
| V30-03 · C · Reference science | V30-02 | Which energy orderings and minima survive higher-fidelity checks? Link converged external results, including DFT where available. | Verify composition, strain, contacts, reference convention and energy differences. Report model-dependent rank reversals. | Withhold unsupported orderings and preserve alternatives. |
| V30-04 · C · Spectroscopy | V30-01 | Which observations can constrain the shortlist? Define independent spectral targets and a forward measurement model. | Verify edge, geometry, weights, normalization, resolution and error model on an independent reference case. | Use an authorized external computational reference and label the comparison accordingly. |
| V30-05 · S · Experiment | V30-04 | Can measured data discriminate these structures? Supply an authorized measured series with calibration and uncertainty. | Reproduce specimen composition, probe geometry and documented preprocessing. Account for background and instrument uncertainty. | Omit experimental claims if data or metadata are inadequate. |
| V30-06 · C · Model assessment | V30-03, V30-04 | Which candidates are jointly plausible? Report energy, spectrum and model sensitivities with an ambiguity set. | Vary weights, alignment, interfaces, models and priors within declared limits. Preserve indistinguishable candidates and demonstrate abstention. | Return ranges and alternatives when point estimates lack support. |
| V30-07 · E · Calibration | V30-06 | Are uncertainty estimates defensible? Assess calibration on a separate validation split. | Compare observed interval coverage with nominal coverage by domain and report sample sizes. | Suppress probabilities or intervals where calibration fails. |
| V30-08 · C · Independent validation | V30-07 | Does spectroscopy improve decisions? Unblind the reserved families once and compare geometry, energy and joint policies. | Report shortlist recall, false exclusions, ranking, minimum recovery, spectral residuals, ambiguity and cost against frozen criteria. | Restrict claims to defensible domains. A failed primary endpoint holds the discovery claim. |
| V30-09 · E · Compatibility | V24-12 | Does integration require a breaking contract? Produce an API and data impact decision with a compatible alternative. | Demonstrate a user benefit and inventory every affected reader, writer and workflow. | Prefer a compatible feature release if no break is justified. |
| V30-10 · C · Persistence | V30-09 | How do existing users retain their evidence? Supply a version policy and, only for approved breaks, a migration and recovery rehearsal. | Unchanged projects remain readable as promised or receive explicit refusal. Verify copies, rollback, counts, identities, references and spectra. Never rewrite originals implicitly. | Block incompatible promotion without a tested transition. |
| V30-11 · C · Workflow | V30-08, V30-10 | Can an independent scientist explain a shortlist? Deliver a reproducible decision record and end-to-end lesson. | Reopen from constraints to alternatives, reproduce sensitivities and audit one accepted and one rejected candidate without private orchestration. | Keep the workflow experimental until decisions are reproducible. |

**Go only with V30-11 and the recurring checks.** Require a new, validated decision capability and a separate maintainer decision on major-version compatibility. Otherwise continue compatible releases or hold the proposal. Spectra can constrain candidates without uniquely identifying a structure. Neither a geometric optimum nor a zero-temperature model ranking alone establishes equilibrium, kinetics, temperature dependence or environmental stability.

<a id="features"></a>

## Feature inventory and ownership

The F and R identifiers are permanent. The V rows are the executable work breakdown against these contracts. An F entry may span releases. Scheduling one part does not approve every change in it. For maintenance outside a release's critical path, choose one unchecked subtask, record its predecessor and apply Q1–Q3 to that change.

<a id="f01"></a>

### F01 · Candidate comparison

**First use in V21-01 and V21-12.** Start from the existing notebook, plot and selection APIs. Link size and strain to the two cells, signed integer maps, strain on each side, both contacts and build settings. Identify the original search and occurrence separately from rank and a shared candidate key. Keep this comparison calculator-free.

**Exit.** A new user explains two contrasting choices beyond LiF/Li₂O and exports the exact intended model. Verify both independently. Sharing a candidate across searches, tying a plot point or changing sort order must preserve the chosen occurrence. No new solver, general GUI or universal plotting method is needed.

<a id="f02"></a>

### F02 · Documented oblique-cut support

**Pilot guard in V21-01–03, broader coverage conditional in V21-13.** Keep broader work after F01 by default. Declare the supported class of cuts without assuming a short lattice vector normal to the surface. Compare the albite/anorthite research with the current base before adopting any part. Check the input and standardized settings, signed normals, termination shifts, surface nets from independent Cartesian enumeration, seams, asymmetric two-contact builds, restart and export. Refuse unresolved cases. General termination classification, prototype storage and automatic molecular cleavage remain outside this claim. See [R01](#r01).

<a id="f03"></a>

### F03 · Isolated calculator interoperability

**Provider onboarding in V22-01–04, one configuration at a time.** Work in parallel only with independent staffing. Begin on CPU. Compare an in-process ASE calculation with a pinned same-node worker on a representative interface. Include a fresh install, checkpoint, version, task, device, process restart and actionable missing-dependency errors. Compare energy and forces directly. Qualify stress, variable cells, native LAMMPS, each additional provider and any Apple GPU performance claim separately. F07 owns lifecycle rules and F11 owns the model-facing workflow. No shared ML environment is required.

<a id="f04"></a>

### F04 · Remove compatibility scaffolding and consolidate search settings

Post-release maintenance. In 2.1 review only callers affecting V21-01 and V21-08. Queue broader changes alongside V22-05 or later, each with an independent reviewer. Separate the registry sampler outcome from the scientific record of settings, structures and provenance. A shared name alone is insufficient reason to combine them.

- [ ] **F04a · Retire `_CallableArea` and `_LiveCallableArea`.** The API owner inventories documented and actual callers of numeric and callable `Interface.area`. Prefer `Interface.area_A2` and disclose compatibility effects. Verify one-contact area in Å² for skew and rebuilt cells, normalization and snapshot round trips. Require an approved transition before removing a supported spelling.
- [ ] **F04b · Consolidate `PrototypeSearchConfig` into `SearchSettings`.** The search owner maps fields, validation and defaults. Keep a small internal record only for genuinely derived matcher inputs. Compare boundary values, refusals, ordered matches, admitted and retained populations, persisted settings and IDs on pinned reference cases.
- [ ] **F04c · Review `InterfaceBuildConfig` and `BuildSettings` separately.** The interface owner distinguishes requested settings from resolved geometry. This is a review only. If equivalents are consolidated, preserve asymmetric contacts, gaps, fractional registry, strain partition and persisted builds.
- [ ] **F04d · Remove the two confirmed dead-code candidates.** At `25fc1ab` the reference search found only definitions of `_material_fingerprint_key` in `calm/interface/model.py` and `_effective_settings` in `calm/interface/search.py`. The former contained unreachable fingerprint methods. The maintenance owner must reconfirm at the working revision before removing either helper and any newly unused imports. Keep live `InterfacePrototype` fingerprint methods and `_resolve_effective_settings`. Check lint, search, candidate identity and snapshots.
- [ ] **F04e · Run a repeatable, scoped dead-code audit.** The maintenance owner records revision and scan command for changed search, build, storage and compatibility paths. Scan unreachable blocks and unused private definitions with an AST or static analyzer. Check findings against calls, tests, examples, lazy and public exports, CLI, plugin registration and saved readers. Classify each as live, uncertain or confirmed dead with evidence. Independently review removals and run affected tests and installed-entry-point smoke checks. Retain uncertain code and repeat after significant refactoring.

<a id="f05"></a>

### F05 · Audit and reduce the Markdown footprint

Independent post-release maintenance. The documentation lead owns F05a → F05b → F05c. At `25fc1ab`, 337 of 415 tracked Markdown files were archived. At `b8fecc37` the corresponding count was 337 of 418. Recount before action. Success means a reader can find the authoritative guidance and retrieve the evidence. No moves or deletions are approved here.

- [ ] **F05a · Inventory and classify.** Group historical trees where justified. Include overlapping non-Markdown sources. Record audience, authority, revision, consumers, conflicts, essential sections and disposition. Include navigation, CI, tests, packaging, agent guidance and benchmark reproduction.
- [ ] **F05b · Review candidate decisions.** Obtain scientific, workflow and repository review. Start with the seven P01 reports versus the [storage decision](project-storage-decision.md), completed documentation and refactoring plans, release planning overlaps and historical MkDocs/API trees. Record canonical destinations, links and unique evidence. Keep both manuals and the checked inventory until coverage and URL migration are understood. Preserve live contracts, derivations and baselines or provide verified replacements.
- [ ] **F05c · Apply approved changes in small batches.** Redirect references first. Distinguish historical guidance from active instructions, including the proposal in `design/public-api.md` versus [the tested inventory](../public_api.md). Check relevant strict builds, redirects, examples, API consistency, readiness instructions and archived evidence retrieval. Report active and tracked counts, corrected conflicts and outstanding decisions.

Recheck the guards in `test_documentation_external_library_boundaries_contract.py` before touching `archive/documentation-notes/`. Keep its provenance and adapter note separate from public guidance. Repoint `AGENTS.md` and the milestone skill before moving any roadmap they use, and run `test_coding_agents.py`. Preserve links from [benchmarks](../benchmarks/README.md), the storage decision and [redesign qualification](project-redesign-qualification.md). Correct any misleading supported guidance under the current checklist without expanding it into this audit.

<a id="f06"></a>

### F06 · Strengthen dependency boundaries and isolate scientific kernels (post-v2.0)

**Owner and entry.** The architecture owner starts with an actual caller that cannot be tested independently. Review with the scientific owner. Apply only the necessary slice to V21-01–04, then revisit calculator ownership in V22-03–05, search in V23-02 and data access in V24-01. Keep the public façade and compatible stored records.

- [ ] **F06a · Trace ownership.** Inventory static, lazy and dynamic import edges and strongly connected components. Compare actual calls with the [ownership contract](../engineering/architecture/current-package-ownership.json) and [proposed architecture](target-architecture.md). At `b8fecc37`, `project_layers` and `public_layers` are empty. Name allowed edges, violations, owners and justified exceptions.
- [ ] **F06b · Review one responsibility at a time.** After F06a, record callers, coupling, cohesion, testability and the reason to retain, split, consolidate or remove. Use F04 for compatibility and deletion decisions. The inventory below ranks inspections, without imposing size quotas.
- [ ] **F06c · Isolate the affected calculation.** After F06b, pass explicit arrays, settings, units and result records into mathematical, structure, symmetry, matching, strain, construction, registry and energy kernels. Workflow code calls kernels. Project, plotting and optional provider adapters consume records. Geometry imports must work without a session, backend initialization or plotting. F03 owns provider interoperability.
- [ ] **F06d · Enforce and measure.** Add submodule ownership and reverse-import guards with failing fixtures, lazy-import tests and a required CI check. Compare cycles before and after. Reduce them or document the remaining reasons. Repeat independent ordered search, exact identity, both-contact build, energy and provenance oracles, installed-package and project round trips. Measure edit-to-focused-test time and relevant throughput before and after on the same workload. Revert unhelpful abstraction.

**Ranked inspection list.** Counts were measured at `b8fecc37` with Python's AST and physical source lines. Class counts include direct property definitions. Function lengths span the definition through its last statement. Recheck the inventory at entry.

| Priority | Source under `calm/` | Boundary to investigate |
| --- | --- | --- |
| 1 | `interface/model.py`, 2,852 lines | Separate prototype and candidate values, identity, validation, construction-facing behavior, queries and serialization where callers differ. |
| 2 | `interface/energy/standalone.py`, 1,991 | Separate reference geometry, execution, compatibility evidence and thermodynamic derivation. |
| 3 | `project/storage/codecs.py`, 2,438 | Divide domain conversions while retaining shared metadata validation, wire schemas and supported historical readers. |
| 4 | `interface/matching/_orchestrator.py`, 1,544 | Distinguish planning, traversal, deduplication and ranking. Preserve order, finite bounds, populations, identity and performance. |
| 5 | `viz/pareto.py`, `plot_pareto_2d` spans 533 lines | Separate point data and Pareto geometry from grouping, rendering and output. Preserve the public plot and tied selection behavior. |

Review `InterfaceCandidate` (63), `InterfaceSearchResult` (33), `Interface` (44), `SnapshotStore` (35) and `Slab` (16) for distinct responsibilities. Keep coherent types intact. Retain `SnapshotProject` (38) as a high-level façade and delegate internals where useful.

Trace proposal and evaluation boundaries in `search_registry` (274 lines), `scan_strain_partition` (228) and `optimize_bulk` (231). Separate reference validation from execution in `evaluate_reference_energies` (230) and `_assemble_manual_references` (217). Review `_canonical_registry_payload` (319) for trace validation and identity ownership. Exit with unchanged public signatures, canonical IDs, deterministic order and numerical results unless separately approved, plus reproducible development-cycle evidence.

<a id="f07"></a>

### F07 · Unified calculator lifecycle and provenance

**Runtime owner, V22-01–05.** F03 qualifies integrations. F07 defines the shared contract behind them. Start from observed failures in staging, cache state, alias resolution and retained evidence.

- [ ] **F07a · Resolve once.** Distinguish discovery, adapter construction, execution and verified evidence. Record requested and resolved settings, supported tasks, checkpoint and auxiliary digests, versions, dtype, device, units and ownership. A file relocation must preserve actual file loading and bytes. An alias cannot inherit them.
- [ ] **F07b · Control execution.** Track requested, running, completed, converged when applicable, failed and interrupted outcomes. Isolate staging, release owned resources and reset supported borrowed caches. Test competing processes, changed auxiliaries, timeouts, stale caches and retry without silent fallback.
- [ ] **F07c · Validate results and reuse.** Centralize finite energy, force and stress shape, units, sign and convergence checks. Reject Python and NumPy flags as energies and finite but unconverged relaxation claims. Reopen in a new process and compare standalone and project paths. Preserve historical inspection without granting unsupported verification. Disable reuse when identity is incomplete. No universal calculator driver.

<a id="f08"></a>

### F08 · Authoritative scientific records and values

**Scientific data owner, V21-01–03 and V22-05.** Inventory immutable records and dictionary reconstruction before changing one boundary. Apply the [conventions](../sphinx-manual/source/conventions.rst) to every path.

- [ ] **F08a · Specify the value.** Bind exact occurrence, ordered species, coordinates, periodic cell, signed Miller setting and integer maps. CALM mathematics uses column vectors and ASE stores cell rows. Keep the map back to the original gauge and the exact source geometry fingerprint separately from descriptors of local similarity. Record dimensionless principal Hencky strains, units, fractional translation and each gap. At `alpha=0` A is unstretched and at `alpha=1` B is unstretched.
- [ ] **F08b · Validate at creation and loading.** Apply the same typed rules to in-memory and reopened records with explicit compatibility decoding. Keep serialization separate. Distinguish scientific identity from labels, ranks, provenance and runtime. Keep detached data safe from mutation. No parallel value hierarchy.
- [ ] **F08c · Prove preservation.** Test rotations, unimodular basis changes, skew cells, repeated sites, tied occurrences, atom counts, both contacts, reference states, wrong scalars and units. Compare schemas, exact original identities and mapped physical equivalence separately. Support or explicitly refuse each historical version. Hold conversions that lose evidence.

<a id="f09"></a>

### F09 · Explicit workflow plans and execution

**Workflow owner, V24-01–05.** Start from orientation studies, refinement plans and verified reuse. [R03](#r03) supplies the scientific case only if promoted.

- [ ] **F09a · Resolve a plan.** Describe operations as a directed acyclic graph over immutable inputs, settings, geometry, actual calculator resources and spectra. Keep occurrence and rank independent. Expose complete, empty, partial, truncated, failed and absent states.
- [ ] **F09b · Resume and extend.** Retain a standalone path and optional project adapter. Count calls and bytes when a study adds orientations, changes a descendant or resumes after failure. A repeated submission preserves selection and attempt evidence without duplicate results.
- [ ] **F09c · Reanalyse.** Verify that filtering, reweighting and reranking need no matching or provider calls on a complete population. Test mixed valid and failed pairs, storage reuse and in-memory parity. Refuse unsupported completeness claims. Exclude a generic task queue or workflow manager.

<a id="f10"></a>

### F10 · Continuous scientific qualification and architecture regression

**Quality owner, Q1–Q3 in every release.** Retain all current 2.0 gates. Incrementally automate the following work after release.

- [ ] **F10a · Fast checks.** Run independent small kernel oracles, property and transformation tests, negative fixtures, API and ownership guards and affected public examples on changes. Include asymmetric, low-symmetry and failure cases.
- [ ] **F10b · Deep matrix.** Separate nightly and release tests for supported macOS/Linux, Python, pip and conda combinations. Build wheel and sdist, install in clean environments, test portable reopening both ways, exercise resource races and isolate optional dependencies. Record exact versions, artifacts, digests, numerical tolerances and repeatability.
- [ ] **F10c · Evidence policy.** Publish passed, failed, unavailable, skipped and unsupported cells separately. Require direct runtime and trusted resource evidence for native and MLIP support. Measure elapsed time and compute costs. Hold required failures and scope optional claims to the tested matrix. This plan authorizes no CI deployment.
- [ ] **F10d · Fresh Linux Conda installs.** On Linux x86-64, build or transfer the exact release candidate’s Conda artifact and verify its digest. Resolve fresh conda-forge environments on Python 3.11 and 3.12. Verify the installed artifact record, recipe smoke and fresh-process study reopen. Record resolved dependencies and artifact hashes. Add CI coverage when a reproducible runner is available.
- [ ] **F10e · Native Linux LAMMPS.** Pin an official supported Linux x86-64 runtime and ASE version, and record potential file digests. Compare energies, forces and supported stress against direct native runs on the same structures. Verify execution provenance, staged resource identity, changed-resource refusal, and fresh-process replay of a saved calculation. Record runtime-specific coverage and add CI when the runner and fixtures are available.
- [ ] **F10f · Independent first-time scientist walkthrough.** After 2.0, have a computational materials scientist unfamiliar with CALM use the preserved reader bundle and public manual to select, explain and export the Mg/ZnO hollow-site match. Record elapsed time, pages consulted, misunderstandings, extra steps and blockers. Compare the reported occurrence, signed maps, both contacts and verified POSCAR against the review key. Address any observed workflow gaps before closing the task.

<a id="f11"></a>

### F11 · First-class MLIP integration and interface energetics

**Model workflow owner, V22-01–11.** Begin with actual provider qualification findings. At `b8fecc37`, adapter and input checks alone did not establish native execution or MLIP inference. Keep 2.0 qualification in its own checklist. Here the goal is to help a scientist choose and compare a machine-learned interatomic potential (MLIP).

- [ ] **F11a · Discover and register.** Offer a live ASE calculator or a named, resolved local checkpoint. Record provenance, rights, elements, training domain, limitations and energy, force and stress capabilities. Support explicit offline installation and optional environments. Never select by availability or elemental coverage alone.
- [ ] **F11b · Select execution.** Use F03 recipes and F07 evidence for in-process ASE and isolated same-node workers. Evaluate a rootstock pilot if available. Start with one independently runnable GRACE, MACE or CHGNet configuration, without predeclaring support. Compare CPU/GPU cost, device, dtype, startup, throughput and failure recovery. Only consider LAMMPS MLIPs for a distinct tested capability. No bundled frameworks or reimplemented inference.
- [ ] **F11c · Compare like with like.** Bind each model to its own bulk, strain scan, registry, fixed-cell relaxation and references. Record force and stress tolerances, achieved residuals and stopping reasons. At one-contact area A, use joined minus composition-scaled strained-bulk totals for excess, or separated minus joined totals for work, divided by 2A for the periodic pair. Preserve frozen cleavage versus converged relaxed adhesion. Recompute model-specific references. Compare differences with common conventions, never arbitrary energy zeros across models. Benchmark batch or symmetry reuse before adoption.
- [ ] **F11d · Establish suitability.** Distinguish direct-provider agreement from physical validation against independent converged calculations or authorized published data. Bound chemistry, local environments, strain and separation. Compare energy differences, ranks, registry ordering, forces, stress, displacement and interfacial quantities on metallic, ionic or polar and low-symmetry controls as available. Flag unsupported domains, unknowns, disagreement and calibration limits.
- [ ] **F11e · Qualify one recipe at a time.** Record exact model, configuration, OS, device and version support with fresh-process restart, direct parity, setup usability and end-to-end costs. Keep provider-independent checks and concise per-provider lessons. Defer untested configurations.

<a id="f12"></a>

### F12 · Interface-sensitive structural fingerprints and XAS-ready environments

**First scientific priority, V21-01–12.** CALM owns the link from a selected interface to the absorber and back to one measured or computed curve. Reuse established descriptor implementations, input writers and external spectroscopy solvers. Keep the pilot independent of F11 and the campaign work in F09.

- [ ] **F12a · Site and depth record.** Preserve source structure, exact search occurrence, originating phase, original site and image, species, layer, reference state and geometry revision. Store explicit correspondences through relaxation and export, including inverse permutations. Define each contact plane from specified terminating layers in an unwrapped cell. With a recorded unit normal from A toward B at the internal contact, store signed normal distances to the nearest periodic image of **each** plane. Identify A-top/B-bottom and B-top/A-bottom separately. Specify the half-period tie rule, plane convention after relaxation and whether a depth is material-relative or spatial. Bulk has no physical contact depth.
- [ ] **F12b · Neighborhood and descriptors.** Enumerate each neighbor as a source site plus integer lattice offset. Include all images within the stated cutoff in periodic directions, excluding only the central self-image. Record cutoff equality and tolerance. An isolated physical boundary, a periodic slab containing vacuum and a periodic bicrystal need distinct boundary declarations. Retain original and canonical frames with invertible transforms. Start with species-resolved shells, radial coordination, bond lengths, angles, anisotropy, cross-interface bonds and polyhedral distortion. Fit local deformation to mapped reference neighbors where identifiable and report a scalar residual.

    Compare against multispecies smooth overlap of atomic positions (SOAP) at several radii. Vary smoothing and radial and angular basis resolution. Test translations, site permutations, unimodular gauges, repeats, joint structure–polarization rotation and distinct chemistry. Compare per-absorber environments under repetition with multiplicity accounted for. Scalar invariants can support powder comparisons but lose orientation. Retain beam and normal components for polarized spectra. Evaluate equivariant descriptors only for demonstrated gains. No descriptor guarantees uniqueness. See [descriptor precedents](#sources).
- [ ] **F12c · Exact reduction.** Find orbits on the actual decorated geometry in its current strained or relaxed state. Require operations to preserve boundary conditions, chemical labels and the measurement, including the polarization response. For a fixed beam use only the appropriate subgroup. A rotated beam defines a transformed experiment. Keep the map to all original sites and multiplicities by phase and contact. An exact reduction must match direct spectra on a positive symmetry control and separate intentionally broken sites. For a dipole response tensor diag(1, 1, 3), a beam polarized along z gives 3. A joint 90° rotation about y also gives 3, while rotating only the structure at fixed z polarization gives 1. The isotropic mean stays 5/3. Verify these distinctions after import, reopen and cache lookup, including representative sites with identical scalar SOAP descriptors. Keep approximate sampling in F12h.
- [ ] **F12d · One complete external interface.** Compare [FEFF](https://feff.phys.washington.edu/feffproject-feff.html) for cluster multiple scattering with [Quantum ESPRESSO XSpectra](https://www.quantum-espresso.org/Doc/user_guide/node2.html) for periodic absorption. Assess [Lightshow](https://github.com/AI-multimodal/Lightshow) against a direct input for the selected site. Reuse its writers where they preserve the required settings and mappings. Consider FDMNES or OCEAN only if a justified case and resources exist.

    Select by actual access, licensing, edge, polarization, physical approximation, output traceability and convergence cost. At the planning check on `b8fecc37`, `feff`, `feff10`, `pw.x` and `xspectra.x` were absent from the active path, and Lightshow was absent from the checked Python environment. This local observation leaves the choice open. Do not install or bundle software, models or inputs without authorization.

    Export absorber index and edge, cluster or periodic cell, site and image map, orientation, polarization and full geometry. Archive engine version, exact inputs, outputs, digests, settings, relevant pseudopotentials, electronic method, core-hole treatment and convergence evidence. Run an explicitly selected qualified solver or reproducibly import an authorized external run. Keep raw spectra, axis and intensity units, energy reference, normalization, interpolation, broadening kernel and processing order. Preserve run, imported, failed, skipped and unsupported states. An input file alone provides no spectrum.
- [ ] **F12e · Controlled series.** Start with one feasible edge and system. Cu/Ni is a possible mechanics control, subject to solver and reference access. For the same absorber species compare unstrained bulk → coherently strained bulk → isolated strained slab → unrelaxed junction → relaxed junction. Record termination, registry, strain partition and both initial gaps. Hold all applicable settings fixed except the variable under study. Track changes on relaxation. Map each reference to its physical counterpart. Compute every inequivalent site and audit exact reduction on a small all-site case. Converge cluster radius or periodic supercell, boundary effects, electronic settings and energy grid against the selected observable. Include a low-symmetry geometry. Add a chemically richer oxide only with adequate evidence.
- [ ] **F12f · Quantitative lesson.** For X-ray absorption near-edge structure (XANES), specify an energy window and compare normalized absorption on a shared energy grid. Keep raw intensities. Prespecify a common energy reference, normalization, alignment and broadening protocol. Independent peak alignment can erase a physical shift. For extended X-ray absorption fine structure (EXAFS), separately define the threshold, photoelectron wave number in Å⁻¹, window and weighting of χ(k). Qualifying one does not qualify the other. Plot and quantify per-site and signed-depth changes in coordination, peak position where meaningful, integrated intensity and windowed root-mean-square spectral difference. Compare descriptor distance with spectral distance for matched pairs. Show the two contacts before aggregation. Verify the population mean by summing multiplicity times intensity and dividing by the represented absorber count.
- [ ] **F12g · Reference sensitivity, V22-06–10.** Expand to a documented ensemble of sites, strains and chemistries with a metallic control and asymmetric oxide or polar controls where feasible. Record whether polarization is laboratory-fixed or follows the interface frame. Contrast geometry changes at fixed electronic protocol with electronic and core-hole changes at fixed geometry. Use independent reference calculations or authorized observations. Geometry alone cannot establish charge, oxidation state or spectral accuracy.
- [ ] **F12h · Selection experiment, V23-06–08.** Vary registry, strain, termination and equivalent orientations. Fit clusters and pick actual medoid sites on training families only. Hold out whole interfaces and symmetry-related copies together. Compare population sums, worst-site and window errors against the full site-resolved calculation, including rare motifs, within-cluster spread and an explicit broadening and noise model. Expand clusters or revert to full evaluation on failure.
- [ ] **F12i · Campaign and inference, V24-06 through V30-08.** Preserve multiplicities and probe-dependent weights separately. Normalize by the relevant population and document which sites are represented. Propagate sampling, alignment, instrument and model sensitivity. Verify uncertainty on independent cases before using it to reject a candidate. Report multiple compatible structures when the data cannot separate them.

<a id="f13"></a>

### F13 · Separate numerical geometry from ASE adapters

**Architecture owner.** Start with V21-14 and one V21-15 slice under [F06](#f06) and [F08](#f08). Extend only after parity and revisit the provider boundary in V22-13 with [F07](#f07).

- [ ] **F13a · Inventory imports.** Count direct ASE imports by module at the pinned baseline, including type-only imports. Trace lazy and dynamic imports. Classify each use as numerical geometry, file I/O, `Atoms` interoperability, calculator execution or relaxation. Record callers, ownership and migration order.
- [ ] **F13b · Specify numerical records.** Define units, CALM column and ASE row cell conventions, Cartesian and fractional coordinates, periodic axes, handedness, species and ordered sites with integer image offsets. State how signed maps and both contacts survive conversion. Reuse F08 identity and provenance contracts.
- [ ] **F13c · Isolate and check one kernel at a time.** Move coordinate transforms, periodic neighbors and construction calculations behind numerical records. Keep ASE I/O, `Atoms` conversion, calculators and relaxation at adapter boundaries. Test kernels in a clean environment with ASE absent and guard against direct and indirect imports. Compare skew and mixed-periodicity cases against independently enumerated images, including order, offsets and unequal contacts. Verify exact occurrence IDs, signed maps, saved identity and provenance on build, export and reopen.
- [ ] **F13d · Verify provider paths.** Recheck energy, forces, supported stress and relaxation convergence for existing qualified configurations against direct ASE/provider results. Keep public ASE interoperability and the installed ASE dependency. Any change to that dependency requires a separate compatibility decision.

<a id="f14"></a>

### F14 · Qualify newer CPython versions

**Release engineering owner, early in 2.1.** Start V21-16 with CPython 3.13 and 3.14 independently of MLIP onboarding. Extend the [F10](#f10) matrix. The 2.0 support range remains Python 3.11–3.12.

- [ ] **F14a · Check stack availability.** Record actual compatible versions and distributions on macOS arm64 and Linux x86-64 for pinned spglib, NumPy, SciPy, ASE, SQLAlchemy, pandas and Matplotlib. Inventory optional provider stacks separately, including MLIPs. Escalate a blocked pin or dependency for an explicit compatibility decision.
- [ ] **F14b · Qualify each interpreter.** Build wheel, sdist and Conda artifacts from an exact candidate and verify clean installs on both target platforms. Run current and supported minimum dependency tracks, deterministic scientific controls, exact project and export reopening, numbered lessons and strict documentation checks. Record versions, results and artifact digests by cell.
- [ ] **F14c · Promote passing versions.** Update package and Conda metadata, CI and documentation only after both required platform cells pass for that interpreter. Publish provider-specific restrictions from actual runtime evidence. Defer unsupported cells and evaluate newer stable CPython releases when the required stack is available.

<a id="f15"></a>

### F15 · Resolve strain directions in each crystal's direct lattice

**Crystallography owner, 2.1 stretch (V21-17).** Give each constituent its own strain directions for interpreting local geometry, [F12](#f12) fingerprints and spectra, and the V23-04 elasticity study. Carry this work to 2.3 if unqualified in 2.1. It requires neither an MLIP nor an XAS solver and is independent of the XAS pilot and the 2.0 release gates.

- [ ] **F15a · Recover each reference frame.** Use the stored signed maps from each original or standardized conventional direct-lattice basis to its aligned reference slab frame. For each side, obtain the reference principal directions from the right singular vectors of the in-plane deformation gradient `F_i`, equivalently the eigenvectors of `U_i = sqrt(F_i^T F_i)`. Report the signed principal Hencky strains as the natural logarithms of the principal stretches. Optionally report the normalized current direction from `F_i n` separately. The two-dimensional construction supplies no out-of-plane relaxation.
- [ ] **F15b · Express directions and define resolution.** Map each Cartesian reference direction back with the stored frame transform and inverse direct-lattice basis. Identify the reference setting. Preserve the nonorthogonal metric when comparing angles. Present normalized continuous coordinate ratios. Label a low-index integer `[uvw]` only within a documented angular tolerance over a declared index range. Otherwise give continuous ratios, a nearest direction with its angular residual, or an unresolved result. Use direct directions `[uvw]` rather than reciprocal plane indices `(hkl)`. Treat principal axes as unoriented lines and report a subspace at a repeated stretch, including the full in-plane subspace for isotropic strain. Defer optional hexagonal four-index display.
- [ ] **F15c · Evaluate a specified line.** Convert a finite nonzero in-plane `[uvw]` to a Cartesian reference vector `n` in the declared setting. Report line Hencky strain as `ln(||F_i n|| / ||n||)`. The directional projection of the tensor, `n^T log(U_i) n` for unit `n`, is a distinct quantity in general. Refuse out-of-plane inputs and missing or incompatible reference maps. Earlier records remain readable and can report unavailable directions when the evidence is insufficient.
- [ ] **F15d · Qualify and present the comparison.** Check analytical diagonal and rotated uniaxial cases, shear in a skew reference cell, anisotropic A and B in different settings, repeated stretches and both alpha endpoints. Compare directions and stretches against independent Cartesian line lengths and angular residuals. Test common-lattice reparameterization, conventional rebasing and proper rigid rotation with transformed signed maps, including an incorrect orientation control. Export a native A/B table or plot with the exact occurrence, reference settings, maps, strain signs, degeneracy status and approximation residuals under [F08](#f08). Reopen and verify the same ordered comparison. Choose public signatures only after qualification.

<a id="f16"></a>

### F16 · Coherent multilayer crystal stacks

**Stack geometry and workflow owners.** Evaluate bounded trilayers as 2.3 stretch work (V23-11). Qualify an ordered multilayer structure and a bounded campaign in 2.4 or later (V24-14) if independent scientific and workflow checks pass. This track is independent of the XAS pilot and the 2.0 gates. Supported layer counts and scale follow measured evidence.

- [ ] **F16a · Define joint feasibility.** Choose signed orientations, terminations and thicknesses for the ordered layers. Find one common in-plane lattice with an exact integer correspondence map per crystal. Apply each constituent's strain bounds to its deformation into that lattice. Distinguish an exhausted bounded search from an unresolved one. Independently matched pairwise cells do not establish joint feasibility.
- [ ] **F16b · Evaluate joint strain partition.** Compare a stated geometric objective with thickness- and elasticity-weighted objectives using the actual per-layer reference frames. Evaluate anisotropic stiffness only over its justified domain. Avoid imposing a sum of pairwise strain partitions. Report each layer's realized strains and, when [F15](#f15) is qualified, their crystallographic directions. Keep frame and strain evidence when the direction display is unavailable.
- [ ] **F16c · Build ordered contacts.** Track upper and lower faces, species, ordered sites and each signed gap. Distinguish all internal gaps and the periodic last-to-first contact from an open normal with vacuum. Store per-layer registry offsets in the common fractional lattice with one global translation fixed. The remaining N−1 offsets determine adjacent differences, and differences around a periodic ring must close modulo the common lattice. Test seam offsets and unequal gaps. Canonicalize only under transformations that preserve decorated geometry and contact identities. A cyclic relabeling or reversal needs an explicit physical equivalence check.
- [ ] **F16d · Establish independent controls.** Enumerate small candidate maps and calculate stack coordinates, composition, integer site lifts, atom counts, distances, gaps and registry closure independently. Include skew bases, unimodular rebasing, ordered A/B/C and A/B/A trilayers, a chemically broken equivalence, N=2 parity, and infeasible and exhausted-bound cases. Measure cost and retained populations within the tested domain before extending limits.
- [ ] **F16e · Validate energy meaning.** Define total stack excess from composition-balanced, same-provider reference states at the specified lattice. Document units, common contact area and the contact count for any reported average. Compare with independent subtraction and area arithmetic for open and periodic fixtures. A single total generally cannot determine separate contact energies. Qualify convergence and reference provenance independently before offering energetics.
- [ ] **F16f · Qualify a scientist's workflow.** Preview bounds, inspect feasibility and exact selections, build and export an ordered POSCAR with site mapping, and reopen the selected occurrence in a fresh process. Record each layer's source, orientation, termination, maps, offsets, gaps and ordered contacts under [F08](#f08). Test interrupted and incomplete campaigns, wrong-source refusal, and exact recovery without rerunning matching. Use a small reproducible lesson and an independent reader before promoting the workflow. Choose public signatures and storage changes only after the contract is qualified.

<a id="research"></a>

## Research and promotion decisions

<a id="r01"></a>

### R01 · Molecule-aware cleavage (research, no release commitment)

V21-13 may evaluate a periodic bond graph with site IDs and lattice shifts. Distinguish finite groups, extended networks and uncertain or disordered sites. Require a reviewed topology policy and an explicit user choice about moving or preserving groups before promotion. Test carbonate, molecular rings, periodic networks and ambiguous occupancy. Preserve diagnostic-only behavior and distinguish intentional cuts from artifacts without silently changing termination.

<a id="r02"></a>

### R02 · Registry seed policy (research / opt-in)

Use V23-03 to measure finite-trajectory effects and replay, keeping [PR #10](https://github.com/llnl/calm/pull/10) independent of dependency-floor decisions. Review sampling invariance before promotion. Require equivalent physical inputs to yield the same proposal stream on declared stacks, relevant physical changes to alter the declaration and historical policies to replay under their recorded environments. The symmetry and optimization experiments in V23-01–04 may use the baseline seed policy. No seed default changes without compatibility review.

<a id="r03"></a>

### R03 · Multi-surface campaigns (deferred)

The campaign scope of V24-01 is contingent on stable single-interface search, construction and storage plus a real study needing retry and aggregation. Require explicit promotion before committing a broader API. If deferred, demonstrate F09 on existing study objects and leave broader campaign claims open. If promoted, recover exact selections, failures, absent attempts and provenance after interruption. Equivalent submissions must not duplicate results. No general workflow manager or large catalog in the initial scope.

<a id="sources"></a>

## Scientific sources and scope of evidence

- Bartók, Kondor and Csányi, [On representing chemical environments](https://doi.org/10.1103/PhysRevB.87.184115) (2013), motivates the SOAP comparison and representation tests in F12b.
- Aarva et al., [Quantitative fitting of spectra in carbonaceous materials](https://doi.org/10.1021/acs.chemmater.9b02050) (2019), connects multispecies SOAP clustering with site-specific spectra. F12h tests transfer to interfaces independently.
- [Lightshow input generation](https://doi.org/10.21105/joss.05182) (2023) motivates evaluating existing writers. Gougoussis et al., [X-ray absorption with ultrasoft pseudopotentials](https://doi.org/10.1103/PhysRevB.80.075102) (2009), describes the electronic-structure route relevant to XSpectra.
- The [multicode Ti K-edge benchmark](https://doi.org/10.1103/PhysRevMaterials.8.013801) (2024) motivates separate convergence, alignment and cross-method comparisons. Its results do not qualify a CALM adapter or establish accuracy for another material.

## Release planning rules

- Use one scientific outcome, one accountable owner and independent review where needed. Agree capacity and a freeze date in the specific release checklist only. Unfinished features carry forward.
- After freeze, accept only fixes for incorrect results, data loss, broken supported behavior, misleading conventions or failed required qualification. Reuse applicable evidence and recheck affected gates on the exact candidate.
- Use patches for compatible fixes and minor releases for compatible capabilities. Require a justified transition for incompatible public or project contracts. No prototype, research branch or passing subset implies support.
