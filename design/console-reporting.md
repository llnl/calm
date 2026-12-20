# CALM console output and diagnostics

**Design proposal for review · no implementation or API approval implied**

**Option D, as a starting hypothesis.** CALM starts quietly. A single call sets the amount of feedback for later operations in the Python session. The user can temporarily change it for part of a workflow.

**Recommendation.** Keep D’s convenience for people watching a run. Limit the setting to `quiet` (default), `summary` (one outcome) and `progress` (milestones and outcomes). Give the host application control of technical diagnostics through Python logging. Keep scientific results available for explicit inspection in every mode.

This split lets a batch job write detailed diagnostics while keeping its terminal quiet. A notebook can show progress without creating a log or changing the next cell. Two verified issues warrant separate attention even if the new controls are deferred. Calculator suppression can silence another thread, and a research example can label a converged relaxation as failed when a later energy evaluation fails.

A scientist should be able to answer four questions from a short run log.

1. What is running, on which surfaces or selected candidate?
2. What has actually finished since the last update?
3. What was excluded, reused, skipped or unsuccessful, and why?
4. What is available now, and what is the next useful action?

## 1. The everyday experience

The examples below are **mock output**. The counts and scientific values identified as measured come from local runs. Timing and line layout illustrate the proposal. The two verbosity calls are new proposals. No calculator, project or plotting package is required to see progress on a geometry search.

### Terminal script · a successful LiF/Li₂O search

Choose the level once near the top of the script. This uses the inputs and bounds from [Lesson 1](../examples/with_project/01_first_interface.py).

```python
import calm

calm.set_verbosity("progress")

lif = calm.generate_surfaces(calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4)
oxide = calm.generate_surfaces(calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4)
a = lif.one(termination_top="LiF", termination_shift=0)
b = oxide.one(termination_bottom="O", termination_shift=1)

search = calm.search_interfaces(
    a, b, max_supercell_index=12, max_principal_strain=0.15,
    max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
)
if search.best is None:
    raise RuntimeError(search.summary())
interface = search.best.build(alpha=0.5, gap=1.5)
```

Proposed stderr for this short run, with measured counts. A surface row counts registered choices. The search names the two faces the caller actually chose.

```text
LiF (100)    1 termination  ·  4 layers
Li₂O (100)   2 terminations  ·  4 layers
Search       LiF (100) top LiF  /  Li₂O (100) bottom O  ·  index ≤ 12
Search       Complete  ·  60 of 60 matches retained  ·  2 on front  ·  1.4 s
Build        Rank 0  ·  88 atoms  ·  42.49 Å²  ·  initial gaps 1.50 / 1.50 Å
```

The first gap is inside the cell, the second crosses the periodic boundary. A built geometry alone cannot establish relaxation or stability. The script has not saved a project or written a POSCAR. Only a successful save or export may claim that.

| Proposed mode | What this script emits from CALM |
|---|---|
| `quiet` **(initial default)** | No routine lines. Explicit `print`, Python warnings, exceptions and the caller’s configured diagnostic log still work. |
| `summary` | The two surface outcomes, the final search line and the build line. One outcome per outer operation, even when an operation returns partial results. Include the pair in a standalone search summary. |
| `progress` | Summary plus a start for expensive work, meaningful phase changes, sparse progress and the first recoverable problem. Fast steps collapse to their outcomes. |
| Python `DEBUG` | An independent, application-controlled diagnostic record stream. No extra CALM console level. |

No separate `normal`, `verbose` and `debug` switches. A user wanting more detail about a *result* should be able to inspect it after the calculation without rerunning it.

### Jupyter · compare before choosing

A cell can opt in without changing later cells. The last expression is the user’s request for a result. With the same `a` and `b`, use the larger [Lesson 2](../examples/with_project/02_compare_candidates.py) limits.

```python
with calm.verbosity("summary"):
    larger = calm.search_interfaces(
        a, b, max_supercell_index=20, max_principal_strain=0.15,
        max_atoms=1500, max_candidates=1000, mismatch_weight=0.5,
    )
larger.pareto
```

Proposed stderr and separate **optional** notebook result view, using measured values. Plain text works first. A richer view could use the same columns later.

```text
Search  LiF / Li₂O (100)  ·  Complete  ·  429 of 429 retained  ·  4 on front
```

```text
Size–mismatch front  ·  4 retained matches  ·  original search ranks

Rank    kA   kB   Est. atoms   Max |strain|     d_cell     Score
   0     5    4           88       0.019156   0.054182   0.23544
   1    13   10          224       0.000454   0.001285   0.28130
   2    13   10          224       0.000454   0.001285   0.28130
  13     1    1           20       0.130728   0.369754   0.43576
```

The two 224-atom rows are distinct occurrences. Keep both. The indices `kA` and `kB` are supercell indices. The strain is the dimensionless maximum absolute principal Hencky strain. Score is a geometric ranking. Filtering at 0.08 leaves ranks 0, 1 and 2 on this front. Only report those three if the caller actually filters. Logging must never issue a second query or choose a row.

Until a table view is approved, use the existing `print(larger.summary())` and `larger.pareto.to_rows()`. Preserve `project.summary()` as structured data. Keep progress out of `repr`. Evaluating a live inventory in a notebook must not fetch its population.

### Batch job · a long search in progress

Use the terminal script with `progress` enabled on the reporting process. In a scheduler script, separate data and progress. Choose a fresh job-specific destination. A multi-process application chooses its reporting rank explicitly.

```bash
python -u search.py > "matches-${SLURM_JOB_ID}.txt" 2> "progress-${SLURM_JOB_ID}.log"
```

Here `search.py` is the user’s terminal script with the index-20 settings shown in the notebook example and an optional explicit `print(search.summary())` for the results file. The following is an illustrative slower execution of the index-20 workload, **not a timing measurement**. Its 101 scheduled index pairs and 299 area exclusions were verified.

```text
LiF (100)    1 termination  ·  4 layers
Li₂O (100)   2 terminations  ·  4 layers
Search       LiF (100) top LiF  /  Li₂O (100) bottom O  ·  index ≤ 20
00:03        Preparing surface supercells and symmetry
00:06        Matching 101 index pairs  ·  299 excluded by area bounds
00:36        Matching 28/101 index pairs finished  ·  working on (10, 10)
01:06        Matching 49/101 index pairs finished  ·  working on (14, 11)
```

This is a snapshot while the job is still running. The last line identifies work in flight. There is no fabricated completion line, throughput estimate or percentage of wall time. Pair costs differ. When the algorithm has no trustworthy denominator show stage, elapsed time and the last confirmed count. A blocked external calculator cannot provide a new checkpoint. A quiet interval alone establishes neither progress nor a hang.

### Partial run · a caller can continue with the next candidate

The search enumerates matches. It does **not** run or recover failed candidate calculations. The following proposed transcript combines CALM outcomes with a caller’s explicit two-candidate loop. The counts and failure split were reproduced with Cu/Ni ASE EMT and a controlled terminal energy failure. The caller owns the two ranks, exception policy and final tally.

```text
Cu (100)     1 termination  ·  2 layers
Ni (100)     1 termination  ·  2 layers
Search       Cu (100) / Ni (100)  ·  index ≤ 5
Search       Complete  ·  10 of 76 retained  ·  max_candidates=10
Selection    Caller chose ranks 0 and 1 from those 10

1/2 rank 0   Relaxation converged and saved
             Terminal energy failed  ·  CalculationError in calculator evaluation
             Comparison skipped  ·  missing terminal energy  ·  continuing
2/2 rank 1   Relaxation converged  ·  terminal energy available
Run          Partial  ·  2 attempted  ·  1 complete pair  ·  1 incomplete
Next         Check rank 0’s calculator error. Reuse its saved relaxation
             for a new energy evaluation after resolving the cause.
```

In a loop, the application can use `with calm.verbosity("quiet"):` for the nested calls it summarizes itself. Print one outcome per problem group and the final tally for large selections. Do not catch arbitrary exceptions to make this transcript possible. If a relaxation **does not converge**, report its stop reason and skip dependent energy evaluation. If refinement stops, propagate that failure according to the caller's existing policy. Never fabricate a success, fall back to a different candidate or silently change a limit.

### Distinguish outcomes that look alike

| Evidence | Example message and next action |
|---|---|
| Index 1 and strain limit 0.08, measured | `No matches. The area bound excluded the only index pair. Review the index limit.` |
| Index 12, retention cap 0, measured | `Search complete. 60 matches admitted, 0 retained. Increase max_candidates to inspect them.` |
| Domain exceeds the finite enumeration guard | `Search incomplete. Inspect the exception’s diagnostic bounds before changing settings.` Preserve `IncompleteSearchError` and its cause. |
| Ambiguous Li₂O slab | `2 terminations. Shift 0 has bottom Li₂, shift 1 has bottom O. Select the required face and shift.` Keep the selection error. |
| A recoverable midpoint energy error | `Strain scan partial. 2/3 valid. Energy failed at alpha=0.5. Inspect scan.points[1].failure.` If none succeed, explicitly say `0/3 valid, no best point`. |
| Verified reuse | `Energy reused from a compatible saved result. Calculation skipped.` Report the existing recorded reason on a reuse miss. |
| Calculation returned, project publication failed | `Calculation returned. Save failed. Check project history before retrying.` A returned result and a committed record have different owners. |

## 2. Ownership and defaults

### Two controls for progress

| Proposed Python call | Contract |
|---|---|
| `calm.set_verbosity(mode)` | Accept `quiet`, `summary` or `progress`. Set the current interpreter’s default for subsequent outer operations. Return `None`. Repeating the call is harmless. No handler is installed. |
| `with calm.verbosity("progress"): …` | Temporarily override that default. Same three modes. Innermost scope wins, including an explicit `quiet`. Restore on normal return, exception and cancellation. |

Reject unknown values before doing any work. No inference from the shell, notebook, scheduler or presence of a TTY. No per-function flags, project preference, environment variable or persistent user configuration. A script can set its preference once. Reusable libraries should use the scoped form.

Read the effective mode once at the outer boundary. Inner operations share that operation’s budget. Changing the session setting affects later calls. A scoped override belongs to the creating process, thread and async task. Guard copied contexts by owner and reset tokens in `finally`. Another thread or task gets the interpreter default. A child process begins quiet and opts in itself. A worker cannot inherit an active display or another rank’s operation. This parallels the ownership safeguards in [observation.py](../calm/operations/observation.py), **without occupying its single scientific observer**.

### Four independent destinations

| Information | Destination and owner |
|---|---|
| Transient progress | CALM writes bounded plain lines to the **current** Python stderr at emission, with a flush. A script may redirect that stream to a job log. |
| Technical diagnostics | Named standard-library logger `calm.diagnostics` at `DEBUG`. The host owns levels, formatting, handlers, destinations and retention. No CALM file by default. |
| Scientific results and provenance | Return objects, explicit tables, exports and the project’s existing transactions. The caller controls output to stdout. A log cannot establish that a result was saved or is reusable. |
| Warnings and exceptions | Keep Python warning categories, locations, filters and original exceptions. The caller owns its traceback and failure policy. |

The separation solves a concrete routing problem. A host can send Python logs to a central collector while someone watching a job still sees a short progress stream. Never mirror each progress line into a second log record. CALM must not call `basicConfig`, add a stream or file handler, change root or provider levels, toggle propagation, install warning capture, replace streams or redirect descriptors to control progress. Leave existing logging configuration alone. No dependency on Rich, tqdm, pandas or IPython.

An application already using logging can route `calm.diagnostics` through its existing handlers. An effective `DEBUG` level inherited from a host is an explicit host choice, even in `quiet`. Provide technical fields that explain a decision, such as the effective index limit, exclusion counts, current operation number, stage and safe reason code. Avoid multi-megabyte arrays, full paths and IDs, model options, raw exception strings and user input in automatic messages.

For example, a **standalone application** wanting a separate diagnostic log can own this setup. In a notebook, keep it scoped so a rerun cannot accumulate handlers. Embedded applications should configure routing in their existing logging setup instead.

```python
import logging

log = logging.getLogger("calm.diagnostics")
old_level, old_propagate = log.level, log.propagate
file = logging.FileHandler("diagnostics.log", mode="a", encoding="utf-8")
file.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
try:
    log.setLevel(logging.DEBUG)
    log.propagate = False
    log.addHandler(file)
    with calm.verbosity("progress"):
        search = calm.search_interfaces(
            a, b, max_supercell_index=12, max_principal_strain=0.15,
            max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
        )
finally:
    log.removeHandler(file)
    file.close()
    log.setLevel(old_level)
    log.propagate = old_propagate
```

An illustrative diagnostic for the explicitly configured Lesson 1 search records the size of the enumeration plan.

```text
2026-12-17 12:00:01,203 DEBUG op=7 stage=matching index_limit=12 area_rejected=104 scheduled=40
```

In a script use a unique filename for each run. The application owns that file, including any open error. It may use a queue handler for a slow destination. No automatic central file on a shared filesystem. A slow synchronous handler can still delay the calling process.

### Bound the detail

- Keep imports, accessors, `repr`, read-only queries and implicit validation silent. Summarize top-level generation, search, build, refinement, relaxation, evaluation and explicit saves/exports when enabled. No full tables, matrices, checkpoints or lists of paths by default.
- In `progress` start searches, optimizations and calculator work immediately. For short operations such as surface generation, emit only the final line unless a real checkpoint occurs after two seconds. Coalesce quick phases. Show each major phase once at most, up to four transitions per operation. Include elapsed time from a monotonic clock. Wall-clock timestamps belong to the host log.
- Limit recurring updates to one every 30 seconds per outer operation, at a real checkpoint. Do not replay missed intervals. Allow one immediate recoverable-problem line and one final outcome outside the rate limit. Summarize later repeats by stage and reason, retaining a first example and counts. Bound the number of displayed reason groups to three plus an omitted count. Never log per atom, lattice correspondence, optimizer force call or Monte Carlo proposal.
- For search, count completed iterations of [the scheduled index-pair loop](../calm/interface/matching/_orchestrator.py#L1419). The audit counter increments on **entry**, before atom-limit checks, so it cannot by itself show completed pairs. The denominator is the existing plan length. Keep enumeration, symmetry reduction, ranking/front membership and retention distinct. Only show a full front count if already known. Use the retained/front scope explicitly otherwise.
- For scans, show the finite sample index and alpha. For registry, distinguish the initial evaluation from proposals, failed evaluations from valid rejected moves, and the best sampled shift from the last one. For relaxation, show step, current residual and its threshold only when already available with comparable units. Do not request forces, stress or energy for display.
- Where the script calls CALM 10,000 times, CALM has 10,000 separate operations. It cannot infer a batch. The script should keep the inner scope quiet and aggregate the outcomes itself. A future explicit batch API could own that budget. No automatic rank discovery.
- Plain stderr lines work in terminals, captured streams, notebooks and SLURM logs. Use no cursor control, color, animated spinners or carriage-return overwrites. Fall back to ASCII units on restricted streams. In narrow views drop optional columns, wrap reason text or use labeled rows. Never cut through a number, sign, exponent or unit. Escape control characters in user labels. Rerunning notebook cells should leave no stale progress widget.
- Preserve the [CLI contract](../calm/project/cli.py#L175). Suppress CALM presentation and CALM diagnostic emission inside CLI dispatch, including embedded calls. Successful commands use JSON stdout, validation can return status 1, handled command errors use JSON stderr and status 2. Keep normal argparse usage/help and existing Python warnings. Never redirect host streams to enforce this. Third-party writes remain outside CALM’s guarantee.

### Failure rules

1. A rejection by a scientific bound is ordinary accounting. A zero-retention result, a genuine empty population and a domain error require different explanations. A scientific warning keeps its normal `warnings.warn` path and filter semantics. Progress never echoes it. Do not globally coalesce warnings from different structures. Aggregate repeated recoverable **outcomes** locally instead.
2. Record the actual failing step at the boundary that knows it. A built candidate can fail during energy or reference evaluation. After classification, include stage, stable rank or sample index within the identified search, a safe reason, availability of prior results and the next action. For unknown causes say which exception type occurred and where to inspect it. Do not invent a diagnosis.
3. A recoverable error stays in its existing result or caller-owned failure row. If debugging is enabled, retain a bounded diagnostic with the original exception type, cause type and innermost module/function/line while the exception is available. Never capture locals. Preserve full existing result evidence. Do not log the same error again in every enclosing stage.
4. On an escaping exception, at most one short outer stop line. Let the original exception propagate with its traceback, cause and type. Do not call `logger.exception` at each layer. The application can log the traceback **once** where it handles an error. Never convert `KeyboardInterrupt` or cancellation into a failed candidate or success.
5. Emit after scientific classification, outside scientific catch blocks, database write locks and publication transactions. An ordinary formatter, handler, write or flush exception disables that failing destination for the operation. Never retry a calculation, recursively log sink failures, mask an existing exception, change a returned status or roll back a valid save because reporting broke. An application handler that itself prints errors controls that behavior.
6. Distinguish execution, reuse and publication. A [recorded attempt](../calm/project/recording.py#L155) can finish while a scan is partial. A reused result bypasses calculation. Nested saves may still be pending. Only the owning operation may report confirmed commit or export. Suppress validation and reconstruction when loading stored objects.

## 3. Audit and comparison

Release `v1.0.0` at `682e09641b7085423a8186930d61368992214501` and `develop/v1.1` at `f623421fcfe50751ca1559dfb2754544985b4450`. Source paths in the release column refer to the tag. **Run** means observed locally. **Source** means directly traceable in the code, with any user impact still a prediction unless reproduced.

| Finding | v1.0.0 symptom and cause | Current status | Proposed behavior |
|---|---|---|---|
| Routine output **Run** | The first tutorial wrote 72 stdout lines, 68 before its four tutorial lines. Full UIDs and nested persistence stages came from the default stdout `ConsoleReporter` in `calm/public/presentation/reporting.py:55–189` and the workflow wrappers. | The current [Lesson 1](../examples/with_project/01_first_interface.py#L43) wrote two script-owned lines. Both versions had zero stderr lines for these runs. The old noise is gone. Current searches give no live indication of progress. | Preserve silence, add opt-in progress. Keep notebook and script result output under caller control. |
| Nested failures **Run** | A single injected matching error produced both `[error] section Search interfaces` and `[fail ] Search interfaces`, then reached the caller. The `_Section` and `_Stage` exits both printed it. | No old reporter. The [public search](../calm/interface/search.py#L85) keeps an enumeration error’s cause and diagnostic. | One stop notice and caller-owned traceback. |
| Reuse **Run + source** | An identical repeated named search returned 60 candidates and no output. `calm/public/workflows/interface_search.py:224–232` returned before entering the reporting stage. | Named search loading and [verified calculation reuse](../calm/project/reuse.py#L163) are different operations now. A caller must use history to see a calculation’s reuse reason. | Keep loads passive. Label a verified reuse, actual execution or reuse miss for `project.calculate`. |
| Table fidelity **Run** | The first three candidate rows at 80 columns showed `ma…` and `0.…` for strain. The renderer shortened wide columns. A renderer probe with ranks [5, 7, 1], ascending sort and limit 2 displayed 5 and 7. It sliced before sorting in `calm/project/presentation/notebook.py:105–154,303–307`. | The old renderer is absent. [Selections](../calm/interface/model.py#L1431) expose rows, ranking and CSV. Compact representations summarize collections instead of comparing rows. | Preserve source order and domain ranking. Explicitly sort before limiting when requested. Count omitted rows. Never merge ties. |
| Output routing **Run + source** | A titled table with `file=StringIO()` leaked two blank lines to stdout from bare `print()` calls. The rich path also returns before honoring `file` at `notebook.py:309–339` (source only). | The old display API is absent. CLI probes produced exactly one JSON document on the appropriate stream. | Explicit destinations always win. Never infer notebook rendering for an explicit text stream. |
| Provider suppression **Run, both** | `Potential(…, quiet=True)` changes process-level environment and logger levels and sends file descriptors 1 and 2 to the null device during construction. The helper docstring claims otherwise. | **Still present.** [quiet.py](../calm/calculators/quiet.py#L42) and [runtime.py](../calm/calculators/runtime.py#L246). Another thread lost all three test messages during normal and failing quiet construction. The root level rose from INFO to ERROR. The tested state was restored afterward. | Fix independently. Prefer provider-supported controls. Leave unsupported third-party output alone and document limitations. |
| False failure attribution **Run, current** | This probe concerns the current research loop. No equivalence to the release workflow was assumed. | [Follow-up loop](../examples/research/lif_li2o_low_index_refine_relax.py#L712) catches relaxation and terminal energy in one block. After a controlled energy failure, the saved relaxation reported `converged=True` and the failure row said `relaxation_converged=False`. The next candidate succeeded. | Preserve the verified relaxation and record the separate energy failure. Report a partial comparison, never a false relaxation failure. |
| Premature file guidance **Source** | No claim about the release. | [Lesson 2](../examples/with_project/02_compare_candidates.py#L57) and [Lesson 3](../examples/with_project/03_refine_relax_evaluate.py#L76) print an inspection path before their helper writes that file. A failed write could leave a misleading message. | Announce paths after the requested output exists. |
| Existing good behavior **Run + source** | Project opening was quiet by default. Explicit summaries, named table projections and custom reporters separated presentation from scientific kernels. See `calm/public/project.py:1551` and `calm/public/collections/base.py:130`. | [Search summary](../calm/interface/results.py#L998), [detached inventory pages](../calm/project/discovery.py#L138), exceptions and structured results support inspection. [Example 3](../examples/with_project/03_refine_relax_evaluate.py) checks convergence. | Keep passive inspection, explicit selection and timing. Retain these data contracts. No need to revive the whole reporter protocol. |

**Design risks, not observed failures.** Repeated notebook configuration could duplicate handlers. A new progress callback inside a broad scientific exception handler could turn a broken pipe into a failed sample. An unguarded context could leak into a fork or child task. Frequent writes could dominate cheap calculations on shared filesystems. The tests below are proposed safeguards. No new reporting system was run.

### How the reviewers changed the recommendation

Three independent reviewers examined the Python API, the user experience and operational correctness. Each reviewed the other proposals. I resolved the differences as follows.

- **Session control.** The UX proposal returned the previous setting. The API and operations reviewers pointed out that manual restoration can overwrite another caller’s change. Keep an explicit setting for application startup and a scoped override for temporary use. No process-wide save/restore dance in a notebook.
- **How much is normal?** The UX proposal initially put starts and occasional milestones in `summary`. The operational objection was repeated lines in loops. Reserve `summary` for a single outcome. Call the more active setting `progress` because it answers “is this still working?”.
- **Diagnostics.** The reviewers opposed mirroring the console to a logger. Some would defer technical logging entirely. Keep a small independent DEBUG vocabulary for technical causes that a progress line cannot convey. Standard logging handles files and routing. A separate plain stderr renderer is justified by host independence, notebook capture and the CLI’s strict stream contract.
- **What constitutes success?** The user-facing line follows the scientific outcome, the decision to reuse, and confirmed publication independently. Neither a returning function nor a completed database attempt proves convergence. The Cu/Ni probe confirmed this matters.

## 4. Implementation checklist for a later decision

All boxes are open. Each stage is independently reviewable. The first stage is a correctness recommendation for release review, independent of whether the presentation feature ships.

### A · Release-critical corrections

- [ ] **Isolate provider quiet mode.** In a child process, synchronize a second thread inside both a successful and a raising constructor. It writes one stdout marker, one stderr marker and one application INFO log. Require all three exactly once, unchanged root/handler/provider levels, environment and descriptors **during** and after construction. Assert one construction attempt, original failure, lazy loading and no fallback. Preserve the effect of supported provider controls separately.
- [ ] **Preserve calculation truth in the shipped research example.** Run two selected candidates. Inject `CalculationError` only in terminal energy for the first, after its converged relaxation is saved. Reload the saved record. Expect relaxation true, energy failed, one incomplete comparison, one complete comparison and no recomputed relaxation. Separately test nonconvergence with zero energy calls, genuine relaxation failure, and a failed write with no advertised output. A partial scan still obeys the caller’s stop rule.

### B · Minimum feature gates if approved

- [ ] **Configuration and routing.** Import twice, then repeat the same setting 20 times in one interpreter. With a preconfigured host handler, require identical handler lists, levels and propagation, one outcome in `summary` and zero routine output in `quiet`. Test nesting, exception restoration, child tasks, worker threads and fork where supported. A sibling running in quiet mode must never receive another scope’s progress.
- [ ] **Redirect and capture.** Redirect stdout and stderr *after* setting the level. Expect zero progress bytes on stdout, exactly one copy on the new stderr, none on the old stream. Exercise a pipe, ASCII-only stream and simulated notebook cell reruns. Check for no ANSI or carriage returns. CLI summary success, incomplete validation and missing project must retain exit codes 0/1/2 and one parseable JSON document on the correct stream under every session mode. Keep argparse help separate.
- [ ] **One operation, bounded output.** With a fake monotonic clock, feed 10,000 checkpoints in a single outer operation over 95 seconds. At most three timed updates, four major phase changes, one start, one immediate recoverable issue and one terminal line. A quiet run emits none. Repeat 1,000 identical recoverable failures and a second reason. Keep exact totals and first affected positions, without 1,001 lines. Compare true Python warnings under `default`, `always` and `error` to the uninstrumented path. Do not install filters.
- [ ] **Search semantics.** Repeat the index-12 case with retention caps 500, 1 and 0. Expect 1,392 accepted descriptions, 60 admitted matches and 60/1/0 retained, all complete. Distinguish 2/1/0 retained front members. The index-1, 0.08 case has zero admitted. The existing extreme finite-domain test raises with chained diagnostics. No successful termination line on that error.
- [ ] **Partial results and tracebacks.** Inject a midpoint calculator failure and then all failed samples. Assert `partial`, correct failing stage, total valid counts 2 and 0 and no best point in the second case. Compare initial registry failure with a failed later proposal. Raise through a nested search with a chained cause. Capture one outer stop, zero library tracebacks, one caller traceback and the same exception chain. Include interruption.
- [ ] **Sink and storage failures.** Make a stream write, flush, formatter and host handler each raise in separate runs. Require identical science and original failures. Force a transaction rollback, export collision and interrupted publication. No premature saved path. With verified reuse, require zero additional calculator requests, no scan stages and one reuse line. Do not hold a writer lock while rendering.
- [ ] **Scientific and operational cost.** On the same build compare quiet, summary, progress and captured DEBUG. Require identical ordered occurrence IDs, selected geometry, retention, audit digest, seeds, registry trace, calculator call counts and reuse decision. No extra SQL for display, no extra `to_rows()` on the entire population, no string formatting or timers in the disabled inner loop. Measure repeated index-12 and index-20 runs with elapsed time, peak memory and output bytes. Report variability. Do not relax [implementation fingerprints](../calm/operations/implementation.py#L11) to force cross-version reuse.

### C · Optional presentation enhancements

- [ ] **Readable inspection.** Improve compact `print` and notebook representations using existing objects. Test widths 40, 80 and 120, tied occurrences, repeated selections, Unicode labels, escaped content and a zero-row page. Keep units and scientific values intact. If optional sorting is ever introduced, [5, 7, 1] ascending with limit 2 must display 1 and 5. Explicit file output must leave both console streams and rich display untouched.
- [ ] **Interactive polish.** Consider a single updating notebook display or TTY progress line only after actual notebook, narrow terminal and redirected-output trials. Use the same bounded events and static fallback. No automatic display during object creation.

**Non-goals.** No new scientific methods, ranking, retry policy, candidate substitution, persisted settings, implicit projects, database migrations, external service, job runner, release decision, mandatory dependency or resurrection of the v1 reporter. No default diagnostic file or automatic printing of detailed scientific tables. A future rich report API needs a separate demonstrated use case.

## 5. Evidence and limits

Local Python 3.12.16 in `calm-science` with ASE 3.30.0, NumPy 2.5.5, SciPy 1.18.1, spglib 2.8.0, SQLAlchemy 2.1.10 and pytest 9.2.0. Both versions used the same environment with `SPGLIB_OLD_ERROR_HANDLING=False`. Used disposable directories, a `git archive` of the release and separate Python processes. No checkout switch, external calculator model or user project.

- **Old release · 23 passed, 0 failed, 0 skipped.** `tests/public/` modules `test_open_project_summary_output`, `test_open_project_workflow_warning_output`, `test_potential_quiet`, `test_candidate_table_views` and `test_collection_table_projection`. Two initial fixture errors in the partial archive were resolved by including the tag’s own conftest and fixture helpers. No tests or fixtures were changed.
- **Development · 53 passed, 0 failed, 0 skipped.** 44 CLI, recording, reuse, calculator interoperability and partial scan/registry checks plus 9 candidate-retention and enumeration checks. These existing tests verify baseline behavior. They cannot verify the proposed API.
- **Direct probes.** Ran both first-interface tutorials separately, redirected their streams, and re-ran the old named search. Injected one `RuntimeError` at `calm.interface.pipeline.find_prototypes` on a fresh index-11 request. Tested the old table at 80 columns and the renderer with a separate file destination. Four development searches produced zero routine bytes on both streams. CLI summary on present/missing disposable projects returned 0/2 with one JSON document each.
- **Provider probe.** Wrapped `make_calculator` only for synchronization and injected failure. Called public `Potential("ase", "EMT", quiet=…)` with a concurrent host writer. Normal mode and post-call controls each delivered all three markers. Quiet mode delivered none during constructor execution on either version.
- **Research-loop probe.** Used the current example’s `run_candidate_followups` in a disposable Cu/Ni EMT project with two (100) layers, index limit 5, identity-only symmetry, strain limit 0.15, 100 atoms maximum, cap 10 and ranks 0/1. Adapted the LiF-specific display metadata, used three alpha values, three registry proposals and a 0.5 eV/Å force limit. Disabled optional checkpoints. Injected just the first terminal-energy failure. Verified the saved relaxation’s output was exactly the input to that failed call. This tests reporting logic, not the published LiF potential or its predictions.

**Reproduction outline.** From the checkout root with `calm-science` active, these commands isolate the two sets of sources and never reuse an existing project.

```bash
d=$(mktemp -d)
mkdir "$d/old"
git archive v1.0.0 calm examples/tutorials examples/Structures tests pytest.ini pyproject.toml | tar -x -C "$d/old"
export SPGLIB_OLD_ERROR_HANDLING=False PYTHONDONTWRITEBYTECODE=1
(cd "$d/old" && PYTHONPATH="$PWD" python examples/tutorials/first_interface.py \
  --work-dir "$d/v1-run") >"$d/v1.out" 2>"$d/v1.err"
PYTHONPATH="$PWD" python examples/with_project/01_first_interface.py \
  --work-dir "$d/dev-run" >"$d/dev.out" 2>"$d/dev.err"
wc -l "$d"/*.out "$d"/*.err
```

The scripts differ in construction settings and how they save data. The comparison concerns console behavior only. IPython was unavailable, so the rich branch was reviewed in source. No live notebook, SLURM job, actual multi-rank run, external ML provider, user study or future logging performance result is claimed.

**Review boundary.** Decide first whether to accept quiet-by-default presentation with `summary` and `progress` plus independent standard logging. The proposed spellings and all implementation gates remain pending.
